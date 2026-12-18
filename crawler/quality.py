"""Data Quality Report generator (E6-2): coverage, daily reconciliation, sanity, and join integrity."""

import json
import logging
from typing import Any, Dict, Optional

from crawler.config import CrawlerConfig
from crawler.db import get_connection

logger = logging.getLogger("crawler.quality")


def compute_quality_metrics(conn) -> Dict[str, Any]:
    """
    Computes comprehensive Phase 1 data quality metrics directly in PostgreSQL
    and returns a dictionary ready to be stored in data_quality_reports.
    """
    metrics: Dict[str, Any] = {}

    with conn.cursor() as cur:
        # 1. Registry counts (underlyings & options)
        cur.execute("""
            SELECT
                COUNT(*)::int,
                COUNT(*) FILTER (WHERE ins_code IS NOT NULL)::int
            FROM underlying_assets;
        """)
        metrics["total_underlyings"], metrics["resolved_underlyings"] = cur.fetchone()

        cur.execute("""
            SELECT
                COUNT(*)::int,
                COUNT(*) FILTER (WHERE is_active = true)::int,
                COUNT(*) FILTER (WHERE is_active = false)::int
            FROM option_contracts;
        """)
        metrics["total_options"], metrics["active_options"], metrics["expired_options"] = cur.fetchone()

        # 2. Daily prices counts
        cur.execute("""
            SELECT
                COUNT(*)::bigint,
                COUNT(*) FILTER (
                    WHERE z_tot_tran > 0
                      AND ins_code IN (SELECT ins_code FROM option_contracts WHERE ins_code IS NOT NULL)
                )::bigint
            FROM daily_prices;
        """)
        metrics["total_daily_rows"], metrics["trading_days_with_volume"] = cur.fetchone()

        # 3. Single-pass aggregation over trade_ticks for coverage, reconciliation, and sanity
        logger.info("Running single-pass tick coverage, reconciliation, and sanity scan...")
        cur.execute("""
            WITH tick_daily AS (
                SELECT
                    ins_code,
                    trade_date,
                    COUNT(*) AS all_ticks,
                    COUNT(*) FILTER (WHERE canceled = true) AS canceled_cnt,
                    COUNT(*) FILTER (WHERE canceled = false) AS valid_cnt,
                    COALESCE(SUM(q_tit_tran) FILTER (WHERE canceled = false), 0) AS valid_vol,
                    COUNT(*) FILTER (WHERE p_tran <= 0 OR q_tit_tran <= 0) AS invalid_cnt
                FROM trade_ticks
                GROUP BY ins_code, trade_date
            ),
            joined AS (
                SELECT
                    dp.ins_code,
                    dp.trade_date,
                    dp.z_tot_tran,
                    dp.q_tot_tran_5j,
                    td.valid_cnt,
                    td.valid_vol
                FROM daily_prices dp
                LEFT JOIN tick_daily td
                  ON td.ins_code = dp.ins_code AND td.trade_date = dp.trade_date
                WHERE dp.z_tot_tran > 0
                  AND dp.ins_code IN (SELECT ins_code FROM option_contracts WHERE ins_code IS NOT NULL)
            ),
            tick_totals AS (
                SELECT
                    COALESCE(SUM(all_ticks), 0)::bigint AS total_ticks,
                    COALESCE(SUM(canceled_cnt), 0)::bigint AS canceled_ticks,
                    COALESCE(SUM(invalid_cnt), 0)::bigint AS invalid_ticks
                FROM tick_daily
            )
            SELECT
                (SELECT total_ticks FROM tick_totals),
                (SELECT canceled_ticks FROM tick_totals),
                (SELECT invalid_ticks FROM tick_totals),
                COUNT(*) FILTER (WHERE valid_cnt IS NOT NULL AND valid_cnt > 0)::bigint AS days_with_ticks,
                COUNT(*) FILTER (
                    WHERE valid_cnt IS NOT NULL
                      AND valid_cnt = z_tot_tran
                      AND valid_vol = q_tot_tran_5j
                )::bigint AS reconciled_days
            FROM joined;
        """)
        (
            metrics["total_ticks"],
            metrics["canceled_ticks"],
            metrics["invalid_price_or_volume_ticks"],
            metrics["trading_days_with_ticks"],
            metrics["reconciled_days"],
        ) = cur.fetchone()

        # 4. Candles & Stream counts + Zero-lookahead verification
        cur.execute("SELECT COUNT(*)::bigint FROM candles;")
        metrics["total_candles"] = cur.fetchone()[0]

        cur.execute("""
            SELECT
                COUNT(*)::bigint,
                COUNT(*) FILTER (WHERE underlying_ts_utc IS NOT NULL AND underlying_ts_utc > ts_utc)::bigint,
                COUNT(*) FILTER (WHERE underlying_price IS NOT NULL)::bigint
            FROM option_tick_stream;
        """)
        metrics["total_stream_rows"], metrics["lookahead_violations"], matched_stream = cur.fetchone()

        # 5. Crawl queue status breakdown
        cur.execute("SELECT status, COUNT(*)::bigint FROM crawl_jobs GROUP BY status;")
        crawl_status = {row[0]: row[1] for row in cur.fetchall()}

    # Compute percentages safely
    vol_days = metrics["trading_days_with_volume"] or 0
    metrics["tick_coverage_pct"] = round((metrics["trading_days_with_ticks"] / vol_days) * 100.0, 2) if vol_days > 0 else 0.0
    metrics["reconciliation_pct"] = round((metrics["reconciled_days"] / vol_days) * 100.0, 2) if vol_days > 0 else 0.0

    metrics["details"] = {
        "crawl_jobs": crawl_status,
        "stream_matched_rows": matched_stream,
        "stream_match_pct": round((matched_stream / metrics["total_stream_rows"]) * 100.0, 2)
        if metrics["total_stream_rows"] > 0
        else 0.0,
        "duplicate_ticks": 0,  # Enforced by uq_trade_ticks_ins_date_ntran UNIQUE constraint
    }

    return metrics


def save_quality_report(conn, metrics: Dict[str, Any]) -> int:
    """Persists a computed quality report into data_quality_reports and returns its id."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO data_quality_reports (
                total_underlyings,
                resolved_underlyings,
                total_options,
                active_options,
                expired_options,
                total_daily_rows,
                trading_days_with_volume,
                trading_days_with_ticks,
                tick_coverage_pct,
                reconciled_days,
                reconciliation_pct,
                total_ticks,
                canceled_ticks,
                invalid_price_or_volume_ticks,
                total_candles,
                total_stream_rows,
                lookahead_violations,
                details
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb
            )
            RETURNING id;
            """,
            (
                metrics["total_underlyings"],
                metrics["resolved_underlyings"],
                metrics["total_options"],
                metrics["active_options"],
                metrics["expired_options"],
                metrics["total_daily_rows"],
                metrics["trading_days_with_volume"],
                metrics["trading_days_with_ticks"],
                metrics["tick_coverage_pct"],
                metrics["reconciled_days"],
                metrics["reconciliation_pct"],
                metrics["total_ticks"],
                metrics["canceled_ticks"],
                metrics["invalid_price_or_volume_ticks"],
                metrics["total_candles"],
                metrics["total_stream_rows"],
                metrics["lookahead_violations"],
                json.dumps(metrics["details"]),
            ),
        )
        report_id = cur.fetchone()[0]
    conn.commit()
    return report_id


def run_quality_report(config: Optional[CrawlerConfig] = None) -> int:
    """CLI entrypoint for quality-report."""
    cfg = config or CrawlerConfig.from_env()
    conn = get_connection(cfg)
    try:
        metrics = compute_quality_metrics(conn)
        report_id = save_quality_report(conn, metrics)
        print("==================================================")
        print(f"Data Quality Report (id={report_id}):")
        print(f"  Underlyings:         {metrics['resolved_underlyings']} / {metrics['total_underlyings']}")
        print(f"  Option contracts:    {metrics['total_options']} (active={metrics['active_options']}, expired={metrics['expired_options']})")
        print(f"  Trading days (>0):   {metrics['trading_days_with_volume']}")
        print(f"  Days with ticks:     {metrics['trading_days_with_ticks']} ({metrics['tick_coverage_pct']:.2f}%)")
        print(f"  Reconciled days:     {metrics['reconciled_days']} ({metrics['reconciliation_pct']:.2f}%)")
        print(f"  Total ticks:         {metrics['total_ticks']} (canceled={metrics['canceled_ticks']}, invalid={metrics['invalid_price_or_volume_ticks']})")
        print(f"  Total candles:       {metrics['total_candles']}")
        print(f"  Stream rows:         {metrics['total_stream_rows']} (lookahead_violations={metrics['lookahead_violations']})")
        print("==================================================")
        return 0
    finally:
        conn.close()
