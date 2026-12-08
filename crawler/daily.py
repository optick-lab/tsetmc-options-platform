import json
import logging
from typing import Any, Dict, List, Optional

from crawler.db import get_connection
from crawler.discovery import parse_date_string
from crawler.exceptions import BlockedException, QuietHoursException
from crawler.fetcher import PoliteFetcher

logger = logging.getLogger("crawler.daily")


def upsert_daily_price(conn, ins_code: str, row: Dict[str, Any]) -> bool:
    """Upserts a single daily price row into daily_prices table."""
    trade_date = parse_date_string(row.get("dEven"))
    if not trade_date:
        return False

    p_closing = row.get("pClosing")
    p_dr_cot_val = row.get("pDrCotVal")
    price_first = row.get("priceFirst")
    price_min = row.get("priceMin")
    price_max = row.get("priceMax")
    price_yesterday = row.get("priceYesterday")
    z_tot_tran = int(row.get("zTotTran") or 0)
    q_tot_tran_5j = int(row.get("qTotTran5J") or 0)
    q_tot_cap = float(row.get("qTotCap") or 0.0)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO daily_prices (
                ins_code, trade_date, p_closing, p_dr_cot_val,
                price_first, price_min, price_max, price_yesterday,
                z_tot_tran, q_tot_tran_5j, q_tot_cap, updated_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now()
            )
            ON CONFLICT (ins_code, trade_date) DO UPDATE SET
                p_closing = EXCLUDED.p_closing,
                p_dr_cot_val = EXCLUDED.p_dr_cot_val,
                price_first = EXCLUDED.price_first,
                price_min = EXCLUDED.price_min,
                price_max = EXCLUDED.price_max,
                price_yesterday = EXCLUDED.price_yesterday,
                z_tot_tran = EXCLUDED.z_tot_tran,
                q_tot_tran_5j = EXCLUDED.q_tot_tran_5j,
                q_tot_cap = EXCLUDED.q_tot_cap,
                updated_at = now()
            RETURNING id;
            """,
            (
                ins_code,
                trade_date,
                p_closing,
                p_dr_cot_val,
                price_first,
                price_min,
                price_max,
                price_yesterday,
                z_tot_tran,
                q_tot_tran_5j,
                q_tot_cap,
            ),
        )
        res = cur.fetchone()
    conn.commit()
    return res is not None


def parse_daily_list_payload(raw_body: str, ins_code: str, conn) -> Dict[str, int]:
    """
    Parses stored GetClosingPriceDailyList raw body and upserts rows into daily_prices.
    Returns stats dict: {"total_rows": int, "upserted": int, "trading_days": int}.
    """
    try:
        data = json.loads(raw_body)
    except Exception as exc:
        logger.error("Failed to parse daily list JSON for %s: %s", ins_code, exc)
        return {"total_rows": 0, "upserted": 0, "trading_days": 0}

    items = data.get("closingPriceDaily", [])
    if not items:
        return {"total_rows": 0, "upserted": 0, "trading_days": 0}

    upserted = 0
    trading_days = 0
    for row in items:
        if upsert_daily_price(conn, ins_code, row):
            upserted += 1
            if int(row.get("zTotTran") or 0) > 0:
                trading_days += 1

    return {
        "total_rows": len(items),
        "upserted": upserted,
        "trading_days": trading_days,
    }


def get_target_ins_codes(
    conn,
    ins_code: Optional[str] = None,
    all_underlyings: bool = False,
    all_options: bool = False,
) -> List[str]:
    """Resolves the list of ins_codes to fetch daily history for."""
    if ins_code:
        return [ins_code.strip()]

    codes: List[str] = []
    with conn.cursor() as cur:
        if all_underlyings:
            cur.execute(
                "SELECT ins_code FROM underlying_assets WHERE ins_code IS NOT NULL ORDER BY id;"
            )
            codes.extend([r[0] for r in cur.fetchall() if r[0]])
        if all_options:
            cur.execute(
                "SELECT ins_code FROM option_contracts WHERE ins_code IS NOT NULL ORDER BY end_date DESC, id;"
            )
            codes.extend([r[0] for r in cur.fetchall() if r[0]])

    # Deduplicate preserving order
    seen = set()
    unique_codes = []
    for c in codes:
        if c not in seen:
            seen.add(c)
            unique_codes.append(c)
    return unique_codes


def run_fetch_daily(
    fetcher: PoliteFetcher,
    ins_code: Optional[str] = None,
    all_underlyings: bool = False,
    all_options: bool = False,
    dry_run: bool = False,
    refetch: bool = False,
    force_light: bool = False,
    parse_only: bool = False,
) -> int:
    """
    Fetches /ClosingPrice/GetClosingPriceDailyList/{insCode}/0 for target instruments,
    stores raw in raw_responses, and parses into daily_prices.
    """
    conn = get_connection(fetcher.config)
    try:
        targets = get_target_ins_codes(
            conn,
            ins_code=ins_code,
            all_underlyings=all_underlyings,
            all_options=all_options,
        )

        if not targets:
            logger.warning("No target ins_codes found for fetch-daily.")
            return 0

        if dry_run:
            min_delay = fetcher.config.min_delay_seconds
            print("==================================================")
            print("DRY-RUN: Planned fetch-daily run")
            print("==================================================")
            print(f"Total target instruments: {len(targets)}")
            print(f"Minimum request delay:    {min_delay:.1f}s")
            print(f"Estimated max duration:   ~{len(targets) * min_delay:.1f}s (~{len(targets) * min_delay / 60:.1f} minutes)")
            print("Sample endpoints:")
            for c in targets[:5]:
                print(f"  - /ClosingPrice/GetClosingPriceDailyList/{c}/0")
            if len(targets) > 5:
                print(f"  ... and {len(targets) - 5} more")
            print("==================================================")
            return 0

        total_upserted = 0
        total_trading_days = 0
        fetched_count = 0
        skipped_count = 0
        error_count = 0

        for idx, code in enumerate(targets, start=1):
            endpoint = f"/ClosingPrice/GetClosingPriceDailyList/{code}/0"
            raw_body = None

            if parse_only:
                full_url = f"{fetcher.config.base_url}{endpoint}"
                rec = fetcher.storage.find_existing_successful(full_url)
                if rec:
                    raw_body = rec.body
                else:
                    logger.warning("[%d/%d] Parse-only: No raw response for %s", idx, len(targets), code)
                    continue
            else:
                try:
                    res = fetcher.fetch(
                        endpoint=endpoint,
                        ins_code=code,
                        refetch=refetch,
                        force_light=force_light,
                    )
                    if res.is_skipped:
                        skipped_count += 1
                    elif res.record and res.record.http_status == 200:
                        fetched_count += 1
                    else:
                        error_count += 1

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
                    logger.error("[%d/%d] Error fetching daily list for %s: %s", idx, len(targets), code, exc)
                    error_count += 1
                    continue

            if raw_body:
                stats = parse_daily_list_payload(raw_body, code, conn)
                total_upserted += stats["upserted"]
                total_trading_days += stats["trading_days"]
                logger.info(
                    "[%d/%d] %s: %d daily rows upserted (%d trading days with zTotTran > 0)",
                    idx,
                    len(targets),
                    code,
                    stats["upserted"],
                    stats["trading_days"],
                )

        print("==================================================")
        print("Fetch-Daily Summary:")
        print(f"  Target instruments:  {len(targets)}")
        print(f"  Fetched:             {fetched_count}")
        print(f"  Skipped (cached):    {skipped_count}")
        print(f"  Errors:              {error_count}")
        print(f"  Daily rows upserted: {total_upserted}")
        print(f"  Trading days (>0):   {total_trading_days}")
        print("==================================================")
        return 0
    finally:
        conn.close()
