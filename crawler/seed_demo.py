"""Lightweight idempotent demo seeder (E6-3) using verified TSETMC sample fixtures in docs/samples/."""

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Optional

from crawler.asof_join import build_option_tick_stream_sql
from crawler.candles import build_candles_sql
from crawler.config import CrawlerConfig
from crawler.daily import parse_daily_list_payload
from crawler.db import get_connection
from crawler.discovery import parse_market_watch_payload
from crawler.loader import bulk_insert_trade_ticks, parse_trade_ticks_rows
from crawler.quality import compute_quality_metrics, save_quality_report
from crawler.storage import RawStorage

logger = logging.getLogger("crawler.seed_demo")


def run_seed_demo(config: Optional[CrawlerConfig] = None) -> int:
    """
    Loads real TSETMC sample fixtures from docs/samples/ into PostgreSQL so a fresh
    Docker environment can be explored end-to-end without crawling TSETMC.
    """
    cfg = config or CrawlerConfig.from_env()
    repo_root = Path(__file__).resolve().parent.parent
    samples_dir = repo_root / "docs" / "samples"
    if not samples_dir.exists():
        logger.error("Samples directory not found: %s", samples_dir)
        return 1

    storage = RawStorage(cfg)
    conn = get_connection(cfg)
    try:
        # 1. Option Market Watch sample -> resolves underlying ins_codes & seeds sample option_contracts
        watch_file = samples_dir / "instrument_option_market_watch_sample.json"
        if watch_file.exists():
            body = watch_file.read_text(encoding="utf-8")
            storage.save_response(
                endpoint="/Instrument/GetInstrumentOptionMarketWatch/1",
                url=f"{cfg.base_url}/Instrument/GetInstrumentOptionMarketWatch/1",
                http_status=200,
                body=body,
                content_type="application/json",
                fetched_at=datetime.now(timezone.utc),
            )
            stats = parse_market_watch_payload(body, conn)
            logger.info("Seeded market watch sample: %s", stats)

        # 2. Daily list sample -> seeds daily_prices for 56490941862491615
        daily_file = samples_dir / "daily_list_56490941862491615_0.json"
        if daily_file.exists():
            body = daily_file.read_text(encoding="utf-8")
            storage.save_response(
                endpoint="/ClosingPrice/GetClosingPriceDailyList/56490941862491615/0",
                url=f"{cfg.base_url}/ClosingPrice/GetClosingPriceDailyList/56490941862491615/0",
                http_status=200,
                body=body,
                content_type="application/json",
                ins_code="56490941862491615",
                fetched_at=datetime.now(timezone.utc),
            )
            d_stats = parse_daily_list_payload(body, "56490941862491615", conn)
            logger.info("Seeded daily prices sample: %s", d_stats)

        # 3. Trade history sample -> seeds raw_responses + trade_ticks for 56490941862491615 on 2026-11-11
        trades_file = samples_dir / "trade_history_56490941862491615_20261111_false.json"
        if trades_file.exists():
            body = trades_file.read_text(encoding="utf-8")
            storage.save_response(
                endpoint="/Trade/GetTradeHistory/56490941862491615/20261111/false",
                url=f"{cfg.base_url}/Trade/GetTradeHistory/56490941862491615/20261111/false",
                http_status=200,
                body=body,
                content_type="application/json",
                ins_code="56490941862491615",
                fetched_at=datetime.now(timezone.utc),
            )
            rows = parse_trade_ticks_rows(body, "56490941862491615", "2026-11-11")
            inserted = bulk_insert_trade_ticks(conn, rows)
            logger.info("Seeded trade_ticks sample: %d rows inserted", inserted)

        # 4. Build candles, stream, and quality report for the seeded data
        build_candles_sql(conn, ins_code="56490941862491615")
        build_option_tick_stream_sql(conn, option_ins_code="56490941862491615")
        metrics = compute_quality_metrics(conn)
        report_id = save_quality_report(conn, metrics)

        print("==================================================")
        print("Demo Seed Complete:")
        print(f"  Quality Report ID: {report_id}")
        print(f"  Total ticks in DB: {metrics['total_ticks']}")
        print(f"  Total candles:     {metrics['total_candles']}")
        print("==================================================")
        return 0
    finally:
        conn.close()
