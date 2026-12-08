from datetime import datetime, date
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
import urllib.parse

from crawler.config import CrawlerConfig
from crawler.db import get_connection
from crawler.exceptions import BlockedException, QuietHoursException
from crawler.fetcher import PoliteFetcher
from crawler.models import RawResponseRecord

logger = logging.getLogger("crawler.discovery")

ARABIC_TO_PERSIAN_TRANS = str.maketrans({
    "ي": "ی",
    "ك": "ک",
    "\u200c": "",  # ZWNJ
    " ": "",      # Space
})


def normalize_symbol(symbol: Optional[str]) -> str:
    """Normalizes Persian/Arabic symbols for robust comparison."""
    if not symbol:
        return ""
    return symbol.translate(ARABIC_TO_PERSIAN_TRANS).strip().lower()


def parse_date_string(date_val: Any) -> Optional[str]:
    """Parses TSETMC date integer or string (YYYYMMDD) into standard ISO YYYY-MM-DD."""
    if not date_val:
        return None
    s = str(date_val).strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[0:4]}-{s[4:6]}-{s[6:8]}"
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        return s
    return None


def get_underlying_assets(conn) -> List[Dict[str, Any]]:
    """Loads all underlying assets from PostgreSQL."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, symbol, name, ins_code, asset_type
            FROM underlying_assets
            ORDER BY id;
            """
        )
        rows = cur.fetchall()
        return [
            {
                "id": r[0],
                "symbol": r[1],
                "name": r[2],
                "ins_code": r[3],
                "asset_type": r[4],
            }
            for r in rows
        ]


def update_underlying_ins_code(conn, underlying_id: int, ins_code: str, name: Optional[str] = None):
    """Updates underlying_assets.ins_code (and name if provided) by id."""
    with conn.cursor() as cur:
        if name:
            cur.execute(
                """
                UPDATE underlying_assets
                SET ins_code = %s,
                    name = COALESCE(NULLIF(name, ''), %s),
                    updated_at = now()
                WHERE id = %s;
                """,
                (ins_code, name, underlying_id),
            )
        else:
            cur.execute(
                """
                UPDATE underlying_assets
                SET ins_code = %s,
                    updated_at = now()
                WHERE id = %s;
                """,
                (ins_code, underlying_id),
            )
    conn.commit()


def upsert_option_contract(
    conn,
    ins_code: str,
    symbol: str,
    name: Optional[str],
    underlying_id: int,
    option_type: str,
    strike_price: float,
    begin_date: Optional[str],
    end_date: str,
    contract_size: int = 1000,
) -> bool:
    """Upserts an option contract into option_contracts table."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO option_contracts (
                ins_code, symbol, name, underlying_id, option_type, strike_price,
                begin_date, end_date, contract_size, is_active, first_seen_at, last_seen_at, updated_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, true, now(), now(), now()
            )
            ON CONFLICT (ins_code) DO UPDATE SET
                symbol = EXCLUDED.symbol,
                name = EXCLUDED.name,
                underlying_id = EXCLUDED.underlying_id,
                option_type = EXCLUDED.option_type,
                strike_price = EXCLUDED.strike_price,
                begin_date = EXCLUDED.begin_date,
                end_date = EXCLUDED.end_date,
                contract_size = EXCLUDED.contract_size,
                is_active = true,
                last_seen_at = now(),
                updated_at = now()
            RETURNING id;
            """,
            (
                ins_code,
                symbol,
                name,
                underlying_id,
                option_type,
                strike_price,
                begin_date,
                end_date,
                contract_size,
            ),
        )
        res = cur.fetchone()
    conn.commit()
    return res is not None


def parse_market_watch_payload(raw_body: str, conn) -> Dict[str, Any]:
    """
    Parses stored GetInstrumentOptionMarketWatch raw body.
    - Resolves underlying_assets.ins_code from uaInsCode where lval30_UA matches our symbols.
    - Inserts option contracts (Call from *_C, Put from *_P) into option_contracts.
    Returns stats dict.
    """
    try:
        data = json.loads(raw_body)
    except Exception as exc:
        logger.error("Failed to parse market watch JSON: %s", exc)
        return {"options_upserted": 0, "underlyings_resolved": 0, "resolved_symbols": []}

    items = data.get("instrumentOptMarketWatch", [])
    if not items:
        return {"options_upserted": 0, "underlyings_resolved": 0, "resolved_symbols": []}

    # Fetch current underlying assets from DB
    underlyings = get_underlying_assets(conn)
    norm_to_underlying = {normalize_symbol(u["symbol"]): u for u in underlyings}
    inscode_to_underlying = {u["ins_code"]: u for u in underlyings if u["ins_code"]}

    resolved_symbols = set()
    options_upserted = 0

    # 1. First pass: Resolve underlying insCodes from uaInsCode and lval30_UA
    for row in items:
        ua_inscode = str(row.get("uaInsCode") or "").strip()
        ua_raw_symbol = str(row.get("lval30_UA") or "").strip()
        ua_norm = normalize_symbol(ua_raw_symbol)

        # Match against our 25 underlying symbols
        matched_ua = norm_to_underlying.get(ua_norm)
        if matched_ua and ua_inscode:
            if not matched_ua["ins_code"] or matched_ua["ins_code"] != ua_inscode:
                logger.info(
                    "Resolving ins_code for underlying '%s': %s (from Option Market Watch)",
                    matched_ua["symbol"],
                    ua_inscode,
                )
                update_underlying_ins_code(conn, matched_ua["id"], ua_inscode, name=ua_raw_symbol)
                matched_ua["ins_code"] = ua_inscode
                inscode_to_underlying[ua_inscode] = matched_ua
                resolved_symbols.add(matched_ua["symbol"])

    # 2. Second pass: Upsert option contracts (Call and Put)
    for row in items:
        ua_inscode = str(row.get("uaInsCode") or "").strip()
        matched_ua = inscode_to_underlying.get(ua_inscode)

        # Also fallback check if symbol matches directly
        if not matched_ua:
            ua_raw_symbol = str(row.get("lval30_UA") or "").strip()
            matched_ua = norm_to_underlying.get(normalize_symbol(ua_raw_symbol))

        if not matched_ua:
            # Not one of our 25 tracked underlyings; skip to maintain DB integrity
            continue

        strike_price = float(row.get("strikePrice") or 0.0)
        contract_size = int(row.get("contractSize") or 1000)
        begin_date = parse_date_string(row.get("beginDate"))
        end_date = parse_date_string(row.get("endDate"))

        if not end_date:
            continue

        # A) Call Option (*_C)
        call_inscode = str(row.get("insCode_C") or "").strip()
        call_symbol = str(row.get("lVal18AFC_C") or "").strip()
        call_name = str(row.get("lVal30_C") or "").strip() or None
        if call_inscode and call_symbol:
            upsert_option_contract(
                conn=conn,
                ins_code=call_inscode,
                symbol=call_symbol,
                name=call_name,
                underlying_id=matched_ua["id"],
                option_type="call",
                strike_price=strike_price,
                begin_date=begin_date,
                end_date=end_date,
                contract_size=contract_size,
            )
            options_upserted += 1

        # B) Put Option (*_P)
        put_inscode = str(row.get("insCode_P") or "").strip()
        put_symbol = str(row.get("lVal18AFC_P") or "").strip()
        put_name = str(row.get("lVal30_P") or "").strip() or None
        if put_inscode and put_symbol:
            upsert_option_contract(
                conn=conn,
                ins_code=put_inscode,
                symbol=put_symbol,
                name=put_name,
                underlying_id=matched_ua["id"],
                option_type="put",
                strike_price=strike_price,
                begin_date=begin_date,
                end_date=end_date,
                contract_size=contract_size,
            )
            options_upserted += 1

    return {
        "options_upserted": options_upserted,
        "underlyings_resolved": len(resolved_symbols),
        "resolved_symbols": sorted(list(resolved_symbols)),
    }


def parse_search_payload(raw_body: str, target_symbol: str) -> Tuple[Optional[str], Optional[str], str]:
    """
    Parses GetInstrumentSearch raw body for target_symbol.
    Returns:
        (ins_code, name, status) where status is "matched", "ambiguous", or "not_found".
    """
    try:
        data = json.loads(raw_body)
    except Exception as exc:
        logger.error("Failed to parse search JSON: %s", exc)
        return None, None, "error"

    items = data.get("instrumentSearch", [])
    if not items:
        return None, None, "not_found"

    target_norm = normalize_symbol(target_symbol)
    candidates = []
    for it in items:
        symbol_val = it.get("lVal18AFC") or ""
        flow = it.get("flow")
        # Underlying assets are on Bourse (flow=1) or FaraBourse (flow=2)
        if normalize_symbol(symbol_val) == target_norm and flow in (1, 2):
            candidates.append(it)

    if len(candidates) == 1:
        cand = candidates[0]
        return cand.get("insCode"), cand.get("lVal30"), "matched"
    elif len(candidates) > 1:
        return None, None, "ambiguous"
    else:
        return None, None, "not_found"


def run_discover_options(
    fetcher: PoliteFetcher,
    dry_run: bool = False,
    refetch: bool = False,
    force_light: bool = False,
    parse_only: bool = False,
) -> int:
    """
    Orchestrates discovery of option contracts and underlying insCodes:
    1. Fetches flow 1 & flow 2 market watch (raw-first, polite).
    2. Parses raw_responses to resolve underlying insCodes and upsert option contracts.
    3. Fetches GetInstrumentSearch only for underlyings remaining unresolved.
    """
    conn = get_connection(fetcher.config)
    try:
        underlyings = get_underlying_assets(conn)
        total_underlyings = len(underlyings)
        already_resolved = [u for u in underlyings if u["ins_code"]]
        unresolved = [u for u in underlyings if not u["ins_code"]]

        logger.info(
            "Starting discover-options: %d total underlyings (%d resolved, %d unresolved)",
            total_underlyings,
            len(already_resolved),
            len(unresolved),
        )

        planned_requests = []
        # Market Watch endpoints
        planned_requests.append({
            "name": "Option Market Watch (Bourse)",
            "endpoint": "/Instrument/GetInstrumentOptionMarketWatch/1",
        })
        planned_requests.append({
            "name": "Option Market Watch (FaraBourse)",
            "endpoint": "/Instrument/GetInstrumentOptionMarketWatch/2",
        })

        if dry_run:
            min_delay = fetcher.config.min_delay_seconds
            print("==================================================")
            print("DRY-RUN: Planned discover-options run")
            print("==================================================")
            print(f"Total tracked underlyings: {total_underlyings}")
            print(f"Currently resolved:        {len(already_resolved)}")
            print(f"Currently unresolved:      {len(unresolved)}")
            print(f"Minimum request delay:     {min_delay:.1f}s")
            print("--------------------------------------------------")
            print("Step 1: Batch Option Market Watch:")
            for req in planned_requests:
                print(f"  - {req['name']}: {req['endpoint']}")
            print("  Estimated time for Step 1: ~" f"{len(planned_requests) * min_delay:.1f}s ({len(planned_requests) * min_delay / 60:.1f} minutes)")
            print("--------------------------------------------------")
            print("Step 2: Fallback Search (only for underlyings unresolved after Step 1):")
            print(f"  Up to {len(unresolved)} requests to /Instrument/GetInstrumentSearch/{{symbol}}")
            print(f"  Max additional time: ~{len(unresolved) * min_delay:.1f}s ({len(unresolved) * min_delay / 60:.1f} minutes)")
            print("--------------------------------------------------")
            max_total_requests = len(planned_requests) + len(unresolved)
            print(f"Max planned HTTP requests: {max_total_requests}")
            print(f"Max estimated duration:     ~{max_total_requests * min_delay:.1f}s (~{max_total_requests * min_delay / 60:.1f} minutes)")
            print("==================================================")
            return 0

        # Real Execution (or parse_only)
        total_options_upserted = 0
        resolved_symbols_count = 0

        # Step 1: Market Watch Flows 1 and 2
        for flow_num in [1, 2]:
            endpoint = f"/Instrument/GetInstrumentOptionMarketWatch/{flow_num}"
            raw_body = None

            if parse_only:
                full_url = f"{fetcher.config.base_url}{endpoint}"
                rec = fetcher.storage.find_existing_successful(full_url)
                if rec:
                    raw_body = rec.body
                else:
                    logger.warning("Parse-only: No existing raw response found for %s", endpoint)
            else:
                try:
                    logger.info("Fetching Market Watch flow %d: %s", flow_num, endpoint)
                    res = fetcher.fetch(endpoint=endpoint, refetch=refetch, force_light=force_light)
                    if res.record and res.record.http_status == 200:
                        raw_body = res.record.body
                    else:
                        st = res.record.http_status if res.record else "unknown"
                        logger.warning(
                            "Market Watch flow %d did not return 200 (status=%s, err=%s). Stored raw; continuing.",
                            flow_num,
                            st,
                            res.error,
                        )
                except BlockedException:
                    print("BLOCKED — stop and notify mentor")
                    logger.critical("BLOCKED — stop and notify mentor")
                    return 1
                except Exception as exc:
                    logger.warning("Market Watch flow %d error: %s. Continuing.", flow_num, exc)

            if raw_body:
                stats = parse_market_watch_payload(raw_body, conn)
                total_options_upserted += stats["options_upserted"]
                resolved_symbols_count += stats["underlyings_resolved"]
                logger.info(
                    "Flow %d parsed: %d options upserted, %d underlyings resolved",
                    flow_num,
                    stats["options_upserted"],
                    stats["underlyings_resolved"],
                )

        # Refresh underlyings state
        underlyings = get_underlying_assets(conn)
        still_unresolved = [u for u in underlyings if not u["ins_code"]]
        logger.info(
            "After Market Watch: %d underlyings resolved, %d still unresolved",
            len(underlyings) - len(still_unresolved),
            len(still_unresolved),
        )

        # Step 2: Search for any remaining unresolved underlyings
        ambiguous_symbols = []
        not_found_symbols = []

        if still_unresolved and not parse_only:
            logger.info("Resolving %d remaining underlyings via GetInstrumentSearch...", len(still_unresolved))
            for u in still_unresolved:
                symbol = u["symbol"]
                encoded = urllib.parse.quote(symbol)
                search_endpoint = f"/Instrument/GetInstrumentSearch/{encoded}"

                try:
                    res = fetcher.fetch(endpoint=search_endpoint, refetch=refetch, force_light=force_light)
                    if res.record and res.record.http_status == 200:
                        inscode, company_name, status = parse_search_payload(res.record.body, symbol)
                        if status == "matched" and inscode:
                            update_underlying_ins_code(conn, u["id"], inscode, name=company_name)
                            resolved_symbols_count += 1
                            logger.info("Resolved symbol '%s' -> ins_code=%s (%s)", symbol, inscode, company_name)
                        elif status == "ambiguous":
                            ambiguous_symbols.append(symbol)
                            logger.warning("Underlying '%s' is ambiguous in search results; skipped.", symbol)
                        else:
                            not_found_symbols.append(symbol)
                            logger.warning("Underlying '%s' not found in search results.", symbol)
                except BlockedException:
                    print("BLOCKED — stop and notify mentor")
                    logger.critical("BLOCKED — stop and notify mentor")
                    return 1
                except Exception as exc:
                    logger.warning("Search request for '%s' failed: %s", symbol, exc)
                    not_found_symbols.append(symbol)

        # Final Summary
        underlyings_final = get_underlying_assets(conn)
        final_resolved = [u for u in underlyings_final if u["ins_code"]]
        final_unresolved = [u for u in underlyings_final if not u["ins_code"]]

        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM option_contracts WHERE is_active = true;")
            total_active_options = cur.fetchone()[0]

        print("==================================================")
        print("Discover-Options Summary:")
        print(f"  Total underlyings tracked:     {total_underlyings}")
        print(f"  Successfully resolved insCode: {len(final_resolved)} / {total_underlyings}")
        print(f"  Still unresolved:              {len(final_unresolved)}")
        if final_unresolved:
            print(f"  Unresolved symbols:            {', '.join([u['symbol'] for u in final_unresolved])}")
        if ambiguous_symbols:
            print(f"  Ambiguous symbols:             {', '.join(ambiguous_symbols)}")
        print(f"  Active option contracts in DB: {total_active_options}")
        print("==================================================")
        return 0

    finally:
        conn.close()


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> str:
    """Pure-Python Jalali to Gregorian converter returning ISO YYYY-MM-DD."""
    jy += 1595
    days = -355668 + (365 * jy) + ((jy // 33) * 8) + (((jy % 33) + 3) // 4) + jd
    if jm < 7:
        days += (jm - 1) * 31
    else:
        days += ((jm - 7) * 30) + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    sal_a = [0, 31, 29 if ((gy % 4 == 0 and gy % 100 != 0) or (gy % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 13 and gd > sal_a[gm]:
        gd -= sal_a[gm]
        gm += 1
    return f"{gy:04d}-{gm:02d}-{gd:02d}"


OPTION_LVAL30_RE = re.compile(
    r"(اختيارخ|اختيارف|اختیارخ|اختیارف)\s+(.+?)-(\d+(?:\.\d+)?)-(\d{4})/(\d{2})/(\d{2})"
)


def parse_option_lval30(lval30: str) -> Optional[Dict[str, Any]]:
    """
    Parses option contract lVal30 string, e.g.:
    'اختيارخ خودرو-2800-1402/03/03' -> option_type='call', strike=2800.0, end_date='2023-05-24'.
    """
    if not lval30:
        return None
    m = OPTION_LVAL30_RE.search(lval30.strip())
    if not m:
        return None
    kind_str, ua_part, strike_str, jy_s, jm_s, jd_s = m.groups()
    option_type = "call" if kind_str.endswith("خ") else "put"
    strike_price = float(strike_str)
    end_date = jalali_to_gregorian(int(jy_s), int(jm_s), int(jd_s))
    return {
        "option_type": option_type,
        "underlying_hint": ua_part.strip(),
        "strike_price": strike_price,
        "end_date": end_date,
    }


def parse_expired_search_payload(raw_body: str, underlying_id: int, min_end_date: str = "2023-03-21") -> int:
    """
    Parses GetInstrumentSearch raw body for expired/active option contracts of an underlying.
    Filters contracts with flow=3 and end_date >= min_end_date (1402/01/01 = 2023-03-21).
    Returns number of contracts upserted.
    """
    try:
        data = json.loads(raw_body)
    except Exception as exc:
        logger.error("Failed to parse search JSON for expired options: %s", exc)
        return 0

    items = data.get("instrumentSearch", [])
    if not items:
        return 0

    conn = None
    return 0


def parse_expired_search_with_conn(
    raw_body: str,
    underlying_id: int,
    conn,
    min_end_date: str = "2023-03-21",
) -> int:
    """
    Parses GetInstrumentSearch raw body for option contracts (flow=3) and upserts into option_contracts.
    """
    try:
        data = json.loads(raw_body)
    except Exception as exc:
        logger.error("Failed to parse search JSON for expired options: %s", exc)
        return 0

    items = data.get("instrumentSearch", [])
    upserted = 0
    today_str = date.today().isoformat()

    for it in items:
        if it.get("flow") != 3:
            continue
        ins_code = str(it.get("insCode") or "").strip()
        symbol = str(it.get("lVal18AFC") or "").strip()
        lval30 = str(it.get("lVal30") or "").strip()
        if not ins_code or not symbol or not lval30:
            continue

        parsed = parse_option_lval30(lval30)
        if not parsed:
            continue
        if parsed["end_date"] < min_end_date:
            continue

        is_active = parsed["end_date"] >= today_str and it.get("lastDate") == 1
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO option_contracts (
                    ins_code, symbol, name, underlying_id, option_type, strike_price,
                    end_date, contract_size, is_active, first_seen_at, last_seen_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, 1000, %s, now(), now(), now()
                )
                ON CONFLICT (ins_code) DO UPDATE SET
                    symbol = EXCLUDED.symbol,
                    name = EXCLUDED.name,
                    option_type = EXCLUDED.option_type,
                    strike_price = EXCLUDED.strike_price,
                    end_date = EXCLUDED.end_date,
                    is_active = EXCLUDED.is_active,
                    last_seen_at = now(),
                    updated_at = now()
                RETURNING id;
                """,
                (
                    ins_code,
                    symbol,
                    lval30,
                    underlying_id,
                    parsed["option_type"],
                    parsed["strike_price"],
                    parsed["end_date"],
                    is_active,
                ),
            )
            if cur.fetchone():
                upserted += 1
        conn.commit()

    return upserted


def run_discover_expired(
    fetcher: PoliteFetcher,
    dry_run: bool = False,
    refetch: bool = False,
    force_light: bool = False,
    parse_only: bool = False,
) -> int:
    """
    Discovers expired (and active) option contracts from 1402/01/01 (2023-03-21)
    by searching each underlying symbol via GetInstrumentSearch.
    """
    conn = get_connection(fetcher.config)
    try:
        underlyings = get_underlying_assets(conn)
        if dry_run:
            min_delay = fetcher.config.min_delay_seconds
            print("==================================================")
            print("DRY-RUN: Planned discover-expired run")
            print("==================================================")
            print(f"Total tracked underlyings: {len(underlyings)}")
            print(f"Minimum request delay:     {min_delay:.1f}s")
            print(f"Max planned HTTP requests: {len(underlyings)}")
            print(f"Estimated duration:        ~{len(underlyings) * min_delay:.1f}s (~{len(underlyings) * min_delay / 60:.1f} minutes)")
            print("==================================================")
            return 0

        total_upserted = 0
        for idx, u in enumerate(underlyings, start=1):
            symbol = u["symbol"]
            encoded = urllib.parse.quote(symbol)
            endpoint = f"/Instrument/GetInstrumentSearch/{encoded}"
            raw_body = None

            if parse_only:
                full_url = f"{fetcher.config.base_url}{endpoint}"
                rec = fetcher.storage.find_existing_successful(full_url)
                if rec:
                    raw_body = rec.body
            else:
                try:
                    res = fetcher.fetch(endpoint=endpoint, refetch=refetch, force_light=force_light)
                    if res.record and res.record.http_status == 200:
                        raw_body = res.record.body
                except BlockedException:
                    print("BLOCKED — stop and notify mentor")
                    logger.critical("BLOCKED — stop and notify mentor")
                    return 1
                except QuietHoursException as exc:
                    logger.error("Quiet hours restriction: %s", exc)
                    return 1
                except Exception as exc:
                    logger.warning("[%d/%d] Search failed for '%s': %s", idx, len(underlyings), symbol, exc)
                    continue

            if raw_body:
                count = parse_expired_search_with_conn(raw_body, u["id"], conn)
                total_upserted += count
                logger.info("[%d/%d] %s: upserted %d option contracts from search", idx, len(underlyings), symbol, count)

        print("==================================================")
        print("Discover-Expired Summary:")
        print(f"  Underlyings processed: {len(underlyings)}")
        print(f"  Contracts upserted:    {total_upserted}")
        print("==================================================")
        return 0
    finally:
        conn.close()
