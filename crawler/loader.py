from datetime import datetime, timezone
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from psycopg2.extras import execute_values

from crawler.config import CrawlerConfig
from crawler.db import get_connection

logger = logging.getLogger("crawler.loader")

TEHRAN_TZ = ZoneInfo("Asia/Tehran")
TRADE_HISTORY_URL_RE = re.compile(r"/Trade/GetTradeHistory/([^/]+)/(\d{8})/")


def parse_heven_to_timestamps(trade_date_str: str, h_even: int) -> Tuple[datetime, datetime]:
    """
    Converts trade_date (YYYYMMDD or YYYY-MM-DD) and hEven (HHMMSS integer, e.g. 90005 or 122949)
    into (ts_tehran, ts_utc).
    """
    clean_date = trade_date_str.replace("-", "")
    year = int(clean_date[0:4])
    month = int(clean_date[4:6])
    day = int(clean_date[6:8])

    h_str = f"{int(h_even):06d}"
    hour = int(h_str[0:2])
    minute = int(h_str[2:4])
    second = int(h_str[4:6])

    ts_tehran = datetime(year, month, day, hour, minute, second, tzinfo=TEHRAN_TZ)
    ts_utc = ts_tehran.astimezone(timezone.utc)
    return ts_tehran, ts_utc


def extract_ins_code_and_date(endpoint: str, ins_code_col: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """Extracts (ins_code, YYYY-MM-DD) from GetTradeHistory endpoint."""
    m = TRADE_HISTORY_URL_RE.search(endpoint or "")
    if not m:
        return ins_code_col, None
    code = ins_code_col or m.group(1)
    d = m.group(2)
    return code, f"{d[0:4]}-{d[4:6]}-{d[6:8]}"


def parse_trade_ticks_rows(
    raw_body: str,
    ins_code: str,
    trade_date_iso: str,
) -> List[Tuple[Any, ...]]:
    """Parses GetTradeHistory JSON into a list of tuples ready for bulk insert."""
    try:
        data = json.loads(raw_body)
    except Exception as exc:
        logger.error("Failed to parse tradeHistory JSON for %s %s: %s", ins_code, trade_date_iso, exc)
        return []

    trades = data.get("tradeHistory") or []
    rows: List[Tuple[Any, ...]] = []
    for t in trades:
        n_tran = t.get("nTran")
        h_even = t.get("hEven")
        if n_tran is None or h_even is None:
            continue
        ts_tehran, ts_utc = parse_heven_to_timestamps(trade_date_iso, int(h_even))
        q_tit_tran = int(t.get("qTitTran") or 0)
        p_tran = float(t.get("pTran") or 0.0)
        canceled = bool(int(t.get("canceled") or 0) != 0)
        rows.append((
            ins_code,
            trade_date_iso,
            int(n_tran),
            int(h_even),
            ts_tehran,
            ts_utc,
            q_tit_tran,
            p_tran,
            canceled,
        ))
    return rows


def bulk_insert_trade_ticks(conn, rows: List[Tuple[Any, ...]]) -> int:
    """Bulk inserts trade_ticks rows with ON CONFLICT DO NOTHING. Returns inserted count."""
    if not rows:
        return 0
    with conn.cursor() as cur:
        execute_values(
            cur,
            """
            INSERT INTO trade_ticks (
                ins_code, trade_date, n_tran, h_even, ts_tehran, ts_utc, q_tit_tran, p_tran, canceled
            ) VALUES %s
            ON CONFLICT (ins_code, trade_date, n_tran) DO NOTHING;
            """,
            rows,
            page_size=1000,
        )
        inserted = cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else 0
    conn.commit()
    return inserted


def run_load_ticks(config: Optional[CrawlerConfig] = None, ins_code: Optional[str] = None, batch_size: int = 1000) -> int:
    """
    Loads all stored HTTP 200 GetTradeHistory responses from raw_responses into trade_ticks
    in memory-safe keyset-paginated batches.
    """
    cfg = config or CrawlerConfig.from_env()
    conn = get_connection(cfg)
    try:
        total_responses = 0
        total_rows_parsed = 0
        total_inserted = 0
        last_id = 0

        while True:
            with conn.cursor() as cur:
                if ins_code:
                    cur.execute(
                        """
                        SELECT id, endpoint, ins_code, body
                        FROM raw_responses
                        WHERE id > %s
                          AND endpoint LIKE '/Trade/GetTradeHistory/%%'
                          AND http_status = 200
                          AND is_blocked = false
                          AND ins_code = %s
                        ORDER BY id ASC
                        LIMIT %s;
                        """,
                        (last_id, ins_code.strip(), batch_size),
                    )
                else:
                    cur.execute(
                        """
                        SELECT id, endpoint, ins_code, body
                        FROM raw_responses
                        WHERE id > %s
                          AND endpoint LIKE '/Trade/GetTradeHistory/%%'
                          AND http_status = 200
                          AND is_blocked = false
                        ORDER BY id ASC
                        LIMIT %s;
                        """,
                        (last_id, batch_size),
                    )
                responses = cur.fetchall()

            if not responses:
                break

            batch_rows: List[Tuple[Any, ...]] = []
            for raw_id, endpoint, col_ins_code, body in responses:
                last_id = raw_id
                total_responses += 1
                code, trade_date_iso = extract_ins_code_and_date(endpoint, col_ins_code)
                if not code or not trade_date_iso:
                    continue
                rows = parse_trade_ticks_rows(body, code, trade_date_iso)
                total_rows_parsed += len(rows)
                batch_rows.extend(rows)

            if batch_rows:
                total_inserted += bulk_insert_trade_ticks(conn, batch_rows)

            if total_responses % 5000 == 0:
                logger.info(
                    "load-ticks progress: %d responses scanned, %d ticks parsed, %d inserted (last_id=%d)",
                    total_responses,
                    total_rows_parsed,
                    total_inserted,
                    last_id,
                )

        print("==================================================")
        print("Load-Ticks Summary:")
        print(f"  Raw responses scanned: {total_responses}")
        print(f"  Total ticks parsed:    {total_rows_parsed}")
        print(f"  New ticks inserted:    {total_inserted}")
        print("==================================================")
        return 0
    finally:
        conn.close()
