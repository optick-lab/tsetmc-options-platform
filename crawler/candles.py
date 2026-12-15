"""Candle aggregation from clean trade_ticks (1m, 5m, 15m, 1h)."""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from crawler.config import CrawlerConfig
from crawler.db import get_connection

logger = logging.getLogger("crawler.candles")

TIMEFRAME_SECONDS: Dict[str, int] = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
}

TIMEFRAME_PG_INTERVAL: Dict[str, str] = {
    "1m": "1 minute",
    "5m": "5 minutes",
    "15m": "15 minutes",
    "1h": "1 hour",
}


def floor_timestamp_utc(ts_utc: datetime, timeframe: str) -> datetime:
    """Floors a UTC datetime to the start of its timeframe bucket."""
    if timeframe not in TIMEFRAME_SECONDS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")
    step = TIMEFRAME_SECONDS[timeframe]
    dt = ts_utc.astimezone(timezone.utc) if ts_utc.tzinfo else ts_utc.replace(tzinfo=timezone.utc)
    epoch = int(dt.timestamp())
    floored = (epoch // step) * step
    return datetime.fromtimestamp(floored, tz=timezone.utc)


def aggregate_ticks_to_candles(
    ticks: Iterable[Dict[str, Any]],
    timeframe: str,
) -> List[Dict[str, Any]]:
    """
    Pure-Python OHLCV aggregator for clean trade ticks.
    Excludes canceled trades and non-positive prices/volumes.
    Expects each tick dict to have: ins_code, ts_utc (datetime), n_tran (int),
    p_tran (float), q_tit_tran (int), canceled (bool).
    """
    if timeframe not in TIMEFRAME_SECONDS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    clean = [
        t for t in ticks
        if not t.get("canceled", False)
        and float(t.get("p_tran") or 0) > 0
        and int(t.get("q_tit_tran") or 0) > 0
    ]
    # Sort chronologically by (ts_utc, n_tran)
    clean.sort(key=lambda t: (t["ts_utc"], int(t["n_tran"])))

    buckets: Dict[Tuple[str, datetime], Dict[str, Any]] = {}
    for t in clean:
        code = str(t["ins_code"])
        bucket_start = floor_timestamp_utc(t["ts_utc"], timeframe)
        key = (code, bucket_start)
        price = float(t["p_tran"])
        vol = int(t["q_tit_tran"])

        if key not in buckets:
            buckets[key] = {
                "ins_code": code,
                "timeframe": timeframe,
                "bucket_start_utc": bucket_start,
                "open": price,
                "high": price,
                "low": price,
                "close": price,
                "volume": vol,
                "trade_count": 1,
            }
        else:
            c = buckets[key]
            if price > c["high"]:
                c["high"] = price
            if price < c["low"]:
                c["low"] = price
            c["close"] = price
            c["volume"] += vol
            c["trade_count"] += 1

    return sorted(buckets.values(), key=lambda c: (c["ins_code"], c["bucket_start_utc"]))


def build_candles_sql(
    conn,
    ins_code: Optional[str] = None,
    timeframes: Sequence[str] = ("1m", "5m", "15m", "1h"),
) -> Dict[str, int]:
    """
    Aggregates clean trade_ticks directly in PostgreSQL using date_bin() and upserts into candles.
    Excludes canceled trades and non-positive prices/volumes.
    """
    counts: Dict[str, int] = {}

    for tf in timeframes:
        if tf not in TIMEFRAME_PG_INTERVAL:
            raise ValueError(f"Unsupported timeframe: {tf}")
        pg_interval = TIMEFRAME_PG_INTERVAL[tf]

        where_extra = "AND ins_code = %s" if ins_code else ""
        params: List[Any] = [pg_interval]
        if ins_code:
            params.append(ins_code.strip())
        params.append(tf)

        sql = f"""
            WITH binned AS (
                SELECT
                    ins_code,
                    date_bin(%s::interval, ts_utc, TIMESTAMPTZ '2020-01-01 00:00:00+00') AS bucket_start_utc,
                    p_tran,
                    q_tit_tran,
                    ts_utc,
                    n_tran
                FROM trade_ticks
                WHERE canceled = false
                  AND p_tran > 0
                  AND q_tit_tran > 0
                  {where_extra}
            ),
            agg AS (
                SELECT
                    ins_code,
                    %s::text AS timeframe,
                    bucket_start_utc,
                    (ARRAY_AGG(p_tran ORDER BY ts_utc ASC, n_tran ASC))[1] AS open,
                    MAX(p_tran) AS high,
                    MIN(p_tran) AS low,
                    (ARRAY_AGG(p_tran ORDER BY ts_utc DESC, n_tran DESC))[1] AS close,
                    SUM(q_tit_tran) AS volume,
                    COUNT(*)::int AS trade_count
                FROM binned
                GROUP BY ins_code, bucket_start_utc
            )
            INSERT INTO candles (
                ins_code, timeframe, bucket_start_utc, open, high, low, close, volume, trade_count
            )
            SELECT ins_code, timeframe, bucket_start_utc, open, high, low, close, volume, trade_count
            FROM agg
            ON CONFLICT (ins_code, timeframe, bucket_start_utc) DO UPDATE SET
                open = EXCLUDED.open,
                high = EXCLUDED.high,
                low = EXCLUDED.low,
                close = EXCLUDED.close,
                volume = EXCLUDED.volume,
                trade_count = EXCLUDED.trade_count;
        """

        with conn.cursor() as cur:
            cur.execute(sql, tuple(params))
            upserted = cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else 0
        conn.commit()
        counts[tf] = upserted
        logger.info("Built %s candles: %d rows upserted", tf, upserted)

    return counts


def run_build_candles(
    config: Optional[CrawlerConfig] = None,
    ins_code: Optional[str] = None,
    timeframe: Optional[str] = None,
) -> int:
    """CLI entrypoint for build-candles."""
    cfg = config or CrawlerConfig.from_env()
    tfs = (timeframe,) if timeframe else ("1m", "5m", "15m", "1h")
    conn = get_connection(cfg)
    try:
        counts = build_candles_sql(conn, ins_code=ins_code, timeframes=tfs)
        print("==================================================")
        print("Build-Candles Summary:")
        for tf, cnt in counts.items():
            print(f"  {tf:>4s}: {cnt} candles upserted")
        print("==================================================")
        return 0
    finally:
        conn.close()
