import argparse
from datetime import datetime, timedelta
import json
import logging
import sys

from crawler.config import CrawlerConfig
from crawler.exceptions import BlockedException, QuietHoursException
from crawler.fetcher import PoliteFetcher

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("crawler")


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="crawler",
        description="TSETMC Options Platform - Polite Data Crawler",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. Single Fetch
    fetch_parser = subparsers.add_parser("fetch", help="Fetch a single endpoint politely")
    fetch_parser.add_argument(
        "--url-path",
        required=True,
        help="URL path template (e.g. '/Trade/GetTradeHistory/{insCode}/{date}/false')",
    )
    fetch_parser.add_argument(
        "--ins-code",
        default=None,
        help="TSETMC instrument code (e.g. '46348559193224090')",
    )
    fetch_parser.add_argument(
        "--date",
        default=None,
        help="Date parameter in YYYYMMDD format",
    )
    fetch_parser.add_argument(
        "--refetch",
        action="store_true",
        default=False,
        help="Re-fetch even if a successful response already exists in raw_responses",
    )
    fetch_parser.add_argument(
        "--force-light",
        action="store_true",
        default=False,
        help="Permit single small request during market quiet hours (09:00-12:30 Asia/Tehran)",
    )

    # 2. Fetch Range
    range_parser = subparsers.add_parser("fetch-range", help="Fetch a date range for one instrument politely")
    range_parser.add_argument(
        "--ins-code",
        required=True,
        help="TSETMC instrument code (e.g. '31459957843277944')",
    )
    range_parser.add_argument(
        "--from",
        dest="from_date",
        required=True,
        help="Start date in YYYYMMDD format (e.g. '20261101')",
    )
    range_parser.add_argument(
        "--to",
        dest="to_date",
        required=True,
        help="End date in YYYYMMDD format (e.g. '20261123')",
    )
    range_parser.add_argument(
        "--refetch",
        action="store_true",
        default=False,
        help="Re-fetch even if a successful response already exists in raw_responses",
    )
    range_parser.add_argument(
        "--force-light",
        action="store_true",
        default=False,
        help="Permit execution during market quiet hours (09:00-12:30 Asia/Tehran)",
    )

    # 3. Discover Options
    discover_parser = subparsers.add_parser(
        "discover-options",
        help="Discover active option contracts and resolve underlying insCodes",
    )
    discover_parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Only print planned requests and estimated duration without making network requests",
    )
    discover_parser.add_argument(
        "--refetch",
        action="store_true",
        default=False,
        help="Re-fetch even if raw_responses has a 200 response already",
    )
    discover_parser.add_argument(
        "--force-light",
        action="store_true",
        default=False,
        help="Permit execution during market quiet hours (09:00-12:30 Asia/Tehran)",
    )
    discover_parser.add_argument(
        "--parse-only",
        action="store_true",
        default=False,
        help="Re-parse existing stored raw responses without making any HTTP network requests",
    )

    # 4. Discover Expired Options
    expired_parser = subparsers.add_parser(
        "discover-expired",
        help="Discover expired option contracts (from 1402) via GetInstrumentSearch",
    )
    expired_parser.add_argument("--dry-run", action="store_true", default=False)
    expired_parser.add_argument("--refetch", action="store_true", default=False)
    expired_parser.add_argument("--force-light", action="store_true", default=False)
    expired_parser.add_argument("--parse-only", action="store_true", default=False)

    # 5. Fetch Daily Prices
    daily_parser = subparsers.add_parser(
        "fetch-daily",
        help="Fetch daily price history (GetClosingPriceDailyList) into daily_prices",
    )
    daily_parser.add_argument("--ins-code", default=None, help="Single insCode to fetch")
    daily_parser.add_argument("--all-underlyings", action="store_true", default=False)
    daily_parser.add_argument("--all-options", action="store_true", default=False)
    daily_parser.add_argument("--dry-run", action="store_true", default=False)
    daily_parser.add_argument("--refetch", action="store_true", default=False)
    daily_parser.add_argument("--force-light", action="store_true", default=False)
    daily_parser.add_argument("--parse-only", action="store_true", default=False)

    # 6. Production Tick Crawler
    ticks_parser = subparsers.add_parser(
        "crawl-ticks",
        help="Crawl tick data for trading days (zTotTran > 0) from daily_prices, newest first",
    )
    ticks_parser.add_argument("--ins-code", default=None)
    ticks_parser.add_argument("--all-underlyings", action="store_true", default=False)
    ticks_parser.add_argument("--all-options", action="store_true", default=False)
    ticks_parser.add_argument("--from", dest="from_date", default=None)
    ticks_parser.add_argument("--to", dest="to_date", default=None)
    ticks_parser.add_argument("--limit", type=int, default=None)
    ticks_parser.add_argument("--dry-run", action="store_true", default=False)
    ticks_parser.add_argument("--refetch", action="store_true", default=False)
    ticks_parser.add_argument("--force-light", action="store_true", default=False)

    # 7. Tick queue
    plan_parser = subparsers.add_parser(
        "plan-ticks",
        help="Queue GetTradeHistory jobs for option days with z_tot_tran > 0",
    )
    plan_parser.add_argument("--dry-run", action="store_true", default=False)

    run_parser = subparsers.add_parser(
        "run-queue",
        help="Run pending tick jobs one at a time; skip responses already stored",
    )
    run_parser.add_argument("--limit", type=int, default=None, help="Maximum pending jobs to attempt")
    run_parser.add_argument("--refetch", action="store_true", default=False)
    run_parser.add_argument("--force-light", action="store_true", default=False)

    # 8. Bulk Load Ticks
    load_parser = subparsers.add_parser(
        "load-ticks",
        help="Bulk load stored GetTradeHistory raw responses into trade_ticks",
    )
    load_parser.add_argument("--ins-code", default=None)

    # 9. Build Candles (1m, 5m, 15m, 1h)
    candles_parser = subparsers.add_parser(
        "build-candles",
        help="Aggregate clean trade_ticks into OHLCV candles (1m, 5m, 15m, 1h)",
    )
    candles_parser.add_argument("--ins-code", default=None)
    candles_parser.add_argument(
        "--timeframe",
        choices=["1m", "5m", "15m", "1h"],
        default=None,
        help="Build only a single timeframe (default: all 4)",
    )

    # 10. Build Option Tick Stream (As-Of Join)
    stream_parser = subparsers.add_parser(
        "build-stream",
        help="Build unified option_tick_stream with zero-lookahead as-of join to underlying ticks",
    )
    stream_parser.add_argument("--ins-code", default=None)

    # 11. Data Quality Report
    subparsers.add_parser(
        "quality-report",
        help="Compute Phase 1 data quality metrics and persist into data_quality_reports",
    )

    # 12. Demo Seeder
    subparsers.add_parser(
        "seed-demo",
        help="Load verified sample fixtures from docs/samples/ into PostgreSQL for quick demo",
    )

    # 13. Phase 2: Implied Volatility & Realized Volatility Engine
    iv_parser = subparsers.add_parser(
        "compute-iv",
        help="Compute Black-Scholes IV and forward Realized Volatility into iv_snapshots",
    )
    iv_parser.add_argument(
        "--risk-free-rate",
        type=float,
        default=0.30,
        help="Annual risk-free interest rate (default: 0.30 = 30%%)",
    )
    iv_parser.add_argument(
        "--dividend-yield",
        type=float,
        default=0.0,
        help="Annual continuous dividend yield (default: 0.0)",
    )

    return parser


def run_cli(args=None, fetcher_instance: PoliteFetcher = None) -> int:
    parser = create_parser()
    parsed_args = parser.parse_args(args)

    if parsed_args.command == "fetch":
        endpoint = parsed_args.url_path
        if "{insCode}" in endpoint:
            if not parsed_args.ins_code:
                logger.error("--ins-code is required when --url-path contains {insCode}")
                return 2
            endpoint = endpoint.replace("{insCode}", parsed_args.ins_code)

        if "{date}" in endpoint:
            if not parsed_args.date:
                logger.error("--date is required when --url-path contains {date}")
                return 2
            endpoint = endpoint.replace("{date}", parsed_args.date)

        config = CrawlerConfig.from_env()
        fetcher = fetcher_instance or PoliteFetcher(config=config)

        try:
            result = fetcher.fetch(
                endpoint=endpoint,
                ins_code=parsed_args.ins_code,
                refetch=parsed_args.refetch,
                force_light=parsed_args.force_light,
            )

            if result.is_skipped:
                logger.info(
                    "Skipped: URL %s already exists in raw_responses (status=%d, sha256=%s...)",
                    result.record.url if result.record else endpoint,
                    result.record.http_status if result.record else 200,
                    result.record.body_sha256[:8] if result.record else "",
                )
                return 0

            rec = result.record
            if rec:
                logger.info(
                    "Fetched %s: HTTP %d (bytes=%d, sha256=%s, saved_id=%s)",
                    rec.url,
                    rec.http_status,
                    len(rec.body),
                    rec.body_sha256[:8],
                    rec.id,
                )
            return 0

        except BlockedException:
            print("BLOCKED — stop and notify mentor")
            logger.critical("BLOCKED — stop and notify mentor")
            return 1
        except QuietHoursException as exc:
            logger.error("Quiet hours restriction: %s", exc)
            return 1
        except Exception as exc:
            logger.error("Failed to execute fetch: %s", exc)
            return 1

    elif parsed_args.command == "fetch-range":
        ins_code = parsed_args.ins_code
        try:
            start_date = datetime.strptime(parsed_args.from_date, "%Y%m%d").date()
            end_date = datetime.strptime(parsed_args.to_date, "%Y%m%d").date()
        except ValueError as err:
            logger.error("Invalid date format. Use YYYYMMDD: %s", err)
            return 2

        if start_date > end_date:
            logger.error("--from date (%s) must be <= --to date (%s)", parsed_args.from_date, parsed_args.to_date)
            return 2

        # Filter out Thursday (weekday=3) and Friday (weekday=4) (Tehran weekend)
        cur = start_date
        trading_dates = []
        while cur <= end_date:
            if cur.weekday() not in (3, 4):
                trading_dates.append(cur)
            cur += timedelta(days=1)

        config = CrawlerConfig.from_env()
        fetcher = fetcher_instance or PoliteFetcher(config=config)

        count_fetched = 0
        count_skipped = 0
        count_empty = 0
        count_errors = 0

        for d in trading_dates:
            date_str = d.strftime("%Y%m%d")
            endpoint = f"/Trade/GetTradeHistory/{ins_code}/{date_str}/false"

            try:
                result = fetcher.fetch(
                    endpoint=endpoint,
                    ins_code=ins_code,
                    refetch=parsed_args.refetch,
                    force_light=parsed_args.force_light,
                )

                if result.is_skipped:
                    count_skipped += 1
                    print(f"[{date_str}] status: skipped (already stored)")
                else:
                    rec = result.record
                    if not rec or rec.http_status != 200 or result.error:
                        count_errors += 1
                        st = rec.http_status if rec else "error"
                        print(f"[{date_str}] status: error ({st}), waiting {config.min_delay_seconds:.1f}s")
                    else:
                        # Check if tradeHistory is empty
                        body_str = (rec.body or "").strip()
                        is_empty = False
                        trade_count = 0
                        if not body_str:
                            is_empty = True
                        else:
                            try:
                                payload = json.loads(body_str)
                                trades = payload.get("tradeHistory", [])
                                if not trades:
                                    is_empty = True
                                else:
                                    trade_count = len(trades)
                            except Exception:
                                if '"tradeHistory":[]' in body_str.replace(" ", ""):
                                    is_empty = True

                        if is_empty:
                            count_empty += 1
                            print(f"[{date_str}] status: empty (0 trades), waiting {config.min_delay_seconds:.1f}s")
                        else:
                            count_fetched += 1
                            print(f"[{date_str}] status: 200 ({trade_count} trades), waiting {config.min_delay_seconds:.1f}s")

            except BlockedException:
                print("BLOCKED — stop and notify mentor")
                logger.critical("BLOCKED — stop and notify mentor")
                return 1
            except QuietHoursException as exc:
                logger.error("Quiet hours restriction: %s", exc)
                return 1
            except Exception as exc:
                logger.error("Failed on date %s: %s", date_str, exc)
                count_errors += 1

        print("==================================================")
        print("Fetch Range Summary:")
        print(f"  Instrument:         {ins_code}")
        print(f"  Date range:         {parsed_args.from_date} to {parsed_args.to_date}")
        print(f"  Total trading days: {len(trading_dates)}")
        print(f"  Fetched:            {count_fetched}")
        print(f"  Skipped:            {count_skipped}")
        print(f"  Empty:              {count_empty}")
        print(f"  Errors:             {count_errors}")
        print("==================================================")
        return 0

    elif parsed_args.command == "discover-options":
        from crawler.discovery import run_discover_options

        config = CrawlerConfig.from_env()
        fetcher = fetcher_instance or PoliteFetcher(config=config)
        return run_discover_options(
            fetcher=fetcher,
            dry_run=parsed_args.dry_run,
            refetch=parsed_args.refetch,
            force_light=parsed_args.force_light,
            parse_only=parsed_args.parse_only,
        )

    elif parsed_args.command == "discover-expired":
        from crawler.discovery import run_discover_expired

        config = CrawlerConfig.from_env()
        fetcher = fetcher_instance or PoliteFetcher(config=config)
        return run_discover_expired(
            fetcher=fetcher,
            dry_run=parsed_args.dry_run,
            refetch=parsed_args.refetch,
            force_light=parsed_args.force_light,
            parse_only=parsed_args.parse_only,
        )

    elif parsed_args.command == "fetch-daily":
        from crawler.daily import run_fetch_daily

        config = CrawlerConfig.from_env()
        fetcher = fetcher_instance or PoliteFetcher(config=config)
        return run_fetch_daily(
            fetcher=fetcher,
            ins_code=parsed_args.ins_code,
            all_underlyings=parsed_args.all_underlyings,
            all_options=parsed_args.all_options,
            dry_run=parsed_args.dry_run,
            refetch=parsed_args.refetch,
            force_light=parsed_args.force_light,
            parse_only=parsed_args.parse_only,
        )

    elif parsed_args.command == "crawl-ticks":
        from crawler.tick_crawler import run_crawl_ticks

        config = CrawlerConfig.from_env()
        fetcher = fetcher_instance or PoliteFetcher(config=config)
        return run_crawl_ticks(
            fetcher=fetcher,
            ins_code=parsed_args.ins_code,
            all_underlyings=parsed_args.all_underlyings,
            all_options=parsed_args.all_options,
            from_date=parsed_args.from_date,
            to_date=parsed_args.to_date,
            limit=parsed_args.limit,
            dry_run=parsed_args.dry_run,
            refetch=parsed_args.refetch,
            force_light=parsed_args.force_light,
        )

    elif parsed_args.command == "plan-ticks":
        from crawler.db import get_connection
        from crawler.tick_queue import plan_ticks

        config = CrawlerConfig.from_env()
        if parsed_args.dry_run:
            print("DRY-RUN: plan-ticks would insert tick jobs from daily_prices where z_tot_tran > 0")
            return 0
        conn = get_connection(config)
        try:
            counts = plan_ticks(conn, config.base_url)
        finally:
            conn.close()
        print("==================================================")
        print("Tick plan")
        print(f"  Inserted this run: {counts.get('inserted', 0)}")
        for status in ("pending", "skipped", "done", "empty", "error"):
            if status in counts:
                print(f"  {status}: {counts[status]}")
        print("==================================================")
        return 0

    elif parsed_args.command == "run-queue":
        from crawler.db import get_connection
        from crawler.tick_queue import run_queue

        config = CrawlerConfig.from_env()
        fetcher = fetcher_instance or PoliteFetcher(config=config)
        conn = get_connection(config)
        try:
            return run_queue(
                conn,
                fetcher,
                limit=parsed_args.limit,
                refetch=parsed_args.refetch,
                force_light=parsed_args.force_light,
            )
        finally:
            conn.close()

    elif parsed_args.command == "load-ticks":
        from crawler.loader import run_load_ticks

        config = CrawlerConfig.from_env()
        return run_load_ticks(config=config, ins_code=parsed_args.ins_code)

    elif parsed_args.command == "build-candles":
        from crawler.candles import run_build_candles

        config = CrawlerConfig.from_env()
        return run_build_candles(
            config=config,
            ins_code=parsed_args.ins_code,
            timeframe=parsed_args.timeframe,
        )

    elif parsed_args.command == "build-stream":
        from crawler.asof_join import run_build_stream

        config = CrawlerConfig.from_env()
        return run_build_stream(config=config, ins_code=parsed_args.ins_code)

    elif parsed_args.command == "quality-report":
        from crawler.quality import run_quality_report

        config = CrawlerConfig.from_env()
        return run_quality_report(config=config)

    elif parsed_args.command == "seed-demo":
        from crawler.seed_demo import run_seed_demo

        config = CrawlerConfig.from_env()
        return run_seed_demo(config=config)

    elif parsed_args.command == "compute-iv":
        from crawler.iv_engine import run_compute_iv

        config = CrawlerConfig.from_env()
        return run_compute_iv(
            config=config,
            risk_free_rate=parsed_args.risk_free_rate,
            dividend_yield=parsed_args.dividend_yield,
        )

    return 0


def main():
    sys.exit(run_cli())
