"""As-of join between option trade ticks and underlying asset ticks (strictly zero look-ahead)."""

import logging
from typing import Any, Dict, Iterable, List, Optional

from crawler.config import CrawlerConfig
from crawler.db import get_connection

logger = logging.getLogger("crawler.asof_join")


def asof_join_ticks(
    option_ticks: Iterable[Dict[str, Any]],
    underlying_ticks: Iterable[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Pure-Python two-pointer as-of join.
    For each clean option tick, attaches the latest clean underlying tick with
    underlying.ts_utc <= option.ts_utc (strictly NO look-ahead).
    """
    opt_clean = sorted(
        (
            t for t in option_ticks
            if not t.get("canceled", False) and float(t.get("p_tran") or 0) > 0
        ),
        key=lambda t: (t["ts_utc"], int(t["n_tran"])),
    )
    ua_clean = sorted(
        (
            t for t in underlying_ticks
            if not t.get("canceled", False) and float(t.get("p_tran") or 0) > 0
        ),
        key=lambda t: (t["ts_utc"], int(t["n_tran"])),
    )

    joined: List[Dict[str, Any]] = []
    ua_idx = 0
    last_ua: Optional[Dict[str, Any]] = None
    ua_len = len(ua_clean)

    for ot in opt_clean:
        ot_ts = ot["ts_utc"]
        while ua_idx < ua_len and ua_clean[ua_idx]["ts_utc"] <= ot_ts:
            last_ua = ua_clean[ua_idx]
            ua_idx += 1

        if last_ua is not None:
            lag_sec = (ot_ts - last_ua["ts_utc"]).total_seconds()
            ua_price = float(last_ua["p_tran"])
            ua_ts = last_ua["ts_utc"]
        else:
            lag_sec = None
            ua_price = None
            ua_ts = None

        joined.append({
            "option_ins_code": str(ot["ins_code"]),
            "trade_date": ot["trade_date"],
            "n_tran": int(ot["n_tran"]),
            "ts_utc": ot_ts,
            "option_price": float(ot["p_tran"]),
            "option_volume": int(ot["q_tit_tran"]),
            "underlying_price": ua_price,
            "underlying_ts_utc": ua_ts,
            "lag_seconds": lag_sec,
        })

    return joined


def build_option_tick_stream_sql(
    conn,
    option_ins_code: Optional[str] = None,
) -> int:
    """
    Populates option_tick_stream in PostgreSQL using LATERAL as-of join
    (strictly ut.ts_utc <= ot.ts_utc within a 7-day lookback window).
    """
    where_extra = "AND ot.ins_code = %s" if option_ins_code else ""
    params = (option_ins_code.strip(),) if option_ins_code else ()

    sql = f"""
        INSERT INTO option_tick_stream (
            option_ins_code,
            underlying_ins_code,
            trade_date,
            n_tran,
            ts_utc,
            option_price,
            option_volume,
            underlying_price,
            underlying_ts_utc,
            lag_seconds
        )
        SELECT
            ot.ins_code AS option_ins_code,
            ua.ins_code AS underlying_ins_code,
            ot.trade_date,
            ot.n_tran,
            ot.ts_utc,
            ot.p_tran AS option_price,
            ot.q_tit_tran AS option_volume,
            u.p_tran AS underlying_price,
            u.ts_utc AS underlying_ts_utc,
            CASE
                WHEN u.ts_utc IS NOT NULL THEN EXTRACT(EPOCH FROM (ot.ts_utc - u.ts_utc))
                ELSE NULL
            END AS lag_seconds
        FROM trade_ticks ot
        JOIN option_contracts oc ON oc.ins_code = ot.ins_code
        JOIN underlying_assets ua ON ua.id = oc.underlying_id
        LEFT JOIN LATERAL (
            SELECT ut.p_tran, ut.ts_utc
            FROM trade_ticks ut
            WHERE ut.ins_code = ua.ins_code
              AND ut.canceled = false
              AND ut.p_tran > 0
              AND ut.ts_utc <= ot.ts_utc
              AND ut.ts_utc >= ot.ts_utc - INTERVAL '7 days'
            ORDER BY ut.ts_utc DESC, ut.n_tran DESC
            LIMIT 1
        ) u ON true
        WHERE ot.canceled = false
          AND ot.p_tran > 0
          AND ot.q_tit_tran > 0
          AND ua.ins_code IS NOT NULL
          {where_extra}
        ON CONFLICT (option_ins_code, trade_date, n_tran) DO UPDATE SET
            underlying_price = EXCLUDED.underlying_price,
            underlying_ts_utc = EXCLUDED.underlying_ts_utc,
            lag_seconds = EXCLUDED.lag_seconds;
    """

    with conn.cursor() as cur:
        cur.execute(sql, params)
        upserted = cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else 0
    conn.commit()
    logger.info("Built option_tick_stream: %d rows upserted", upserted)
    return upserted


def run_build_stream(
    config: Optional[CrawlerConfig] = None,
    ins_code: Optional[str] = None,
) -> int:
    """CLI entrypoint for build-stream (as-of join)."""
    cfg = config or CrawlerConfig.from_env()
    conn = get_connection(cfg)
    try:
        upserted = build_option_tick_stream_sql(conn, option_ins_code=ins_code)
        print("==================================================")
        print("Build-Stream (As-Of Join) Summary:")
        print(f"  Stream rows upserted: {upserted}")
        print("==================================================")
        return 0
    finally:
        conn.close()
