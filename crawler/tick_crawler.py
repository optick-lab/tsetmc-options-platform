import logging
from typing import Any, Dict, List, Optional

from crawler.db import get_connection
from crawler.exceptions import BlockedException, QuietHoursException
from crawler.fetcher import PoliteFetcher

logger = logging.getLogger("crawler.ticks")


def get_pending_tick_jobs(
    conn,
    ins_code: Optional[str] = None,
    all_underlyings: bool = False,
    all_options: bool = False,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Returns trading days (z_tot_tran > 0) from daily_prices ordered newest-first (trade_date DESC).
    """
    conditions = ["dp.z_tot_tran > 0"]
    params: List[Any] = []

    if ins_code:
        conditions.append("dp.ins_code = %s")
        params.append(ins_code.strip())
    elif all_underlyings and not all_options:
        conditions.append("dp.ins_code IN (SELECT ins_code FROM underlying_assets WHERE ins_code IS NOT NULL)")
    elif all_options and not all_underlyings:
        conditions.append("dp.ins_code IN (SELECT ins_code FROM option_contracts WHERE ins_code IS NOT NULL)")
    elif all_underlyings and all_options:
        conditions.append(
            "(dp.ins_code IN (SELECT ins_code FROM underlying_assets WHERE ins_code IS NOT NULL) "
            "OR dp.ins_code IN (SELECT ins_code FROM option_contracts WHERE ins_code IS NOT NULL))"
        )

    if from_date:
        conditions.append("dp.trade_date >= %s")
        params.append(f"{from_date[0:4]}-{from_date[4:6]}-{from_date[6:8]}" if len(from_date) == 8 else from_date)
    if to_date:
        conditions.append("dp.trade_date <= %s")
        params.append(f"{to_date[0:4]}-{to_date[4:6]}-{to_date[6:8]}" if len(to_date) == 8 else to_date)

    where_sql = " AND ".join(conditions)
    limit_sql = f"LIMIT {int(limit)}" if limit and limit > 0 else ""

    query = f"""
        SELECT dp.ins_code, to_char(dp.trade_date, 'YYYYMMDD') AS date_str, dp.z_tot_tran
        FROM daily_prices dp
        WHERE {where_sql}
        ORDER BY dp.trade_date DESC, dp.ins_code ASC
        {limit_sql};
    """

    with conn.cursor() as cur:
        cur.execute(query, tuple(params))
        rows = cur.fetchall()
        return [
            {"ins_code": r[0], "date_str": r[1], "z_tot_tran": r[2]}
            for r in rows
        ]


def run_crawl_ticks(
    fetcher: PoliteFetcher,
    ins_code: Optional[str] = None,
    all_underlyings: bool = False,
    all_options: bool = False,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    limit: Optional[int] = None,
    dry_run: bool = False,
    refetch: bool = False,
    force_light: bool = False,
) -> int:
    """
    Production tick crawler: iterates trading days from daily_prices (newest first),
    fetches GetTradeHistory/{insCode}/{date}/false politely, and logs progress %.
    """
    conn = get_connection(fetcher.config)
    try:
        jobs = get_pending_tick_jobs(
            conn,
            ins_code=ins_code,
            all_underlyings=all_underlyings,
            all_options=all_options,
            from_date=from_date,
            to_date=to_date,
            limit=limit,
        )

        if not jobs:
            logger.warning("No trading days with z_tot_tran > 0 found in daily_prices.")
            return 0

        if dry_run:
            min_delay = fetcher.config.min_delay_seconds
            print("==================================================")
            print("DRY-RUN: Planned crawl-ticks run")
            print("==================================================")
            print(f"Total trading-day jobs: {len(jobs)}")
            print(f"Minimum request delay:  {min_delay:.1f}s")
            print(f"Estimated max duration: ~{len(jobs) * min_delay:.1f}s (~{len(jobs) * min_delay / 3600:.1f} hours)")
            print("First 5 jobs (newest first):")
            for j in jobs[:5]:
                print(f"  - /Trade/GetTradeHistory/{j['ins_code']}/{j['date_str']}/false (expected trades={j['z_tot_tran']})")
            print("==================================================")
            return 0

        fetched = 0
        skipped = 0
        errors = 0
        total = len(jobs)

        for idx, job in enumerate(jobs, start=1):
            code = job["ins_code"]
            d_str = job["date_str"]
            endpoint = f"/Trade/GetTradeHistory/{code}/{d_str}/false"
            pct = (idx / total) * 100.0

            try:
                res = fetcher.fetch(
                    endpoint=endpoint,
                    ins_code=code,
                    refetch=refetch,
                    force_light=force_light,
                )
                if res.is_skipped:
                    skipped += 1
                    logger.info("[%d/%d | %.1f%%] %s %s -> skipped (cached)", idx, total, pct, code, d_str)
                elif res.record and res.record.http_status == 200:
                    fetched += 1
                    logger.info("[%d/%d | %.1f%%] %s %s -> fetched 200", idx, total, pct, code, d_str)
                else:
                    errors += 1
                    st = res.record.http_status if res.record else "error"
                    logger.warning("[%d/%d | %.1f%%] %s %s -> status %s", idx, total, pct, code, d_str, st)
            except BlockedException:
                print("BLOCKED — stop and notify mentor")
                logger.critical("BLOCKED — stop and notify mentor")
                return 1
            except QuietHoursException as exc:
                logger.error("Quiet hours restriction: %s", exc)
                return 1
            except Exception as exc:
                errors += 1
                logger.error("[%d/%d | %.1f%%] %s %s -> error: %s", idx, total, pct, code, d_str, exc)

        print("==================================================")
        print("Crawl-Ticks Summary:")
        print(f"  Total jobs: {total}")
        print(f"  Fetched:    {fetched}")
        print(f"  Skipped:    {skipped}")
        print(f"  Errors:     {errors}")
        print("==================================================")
        return 0
    finally:
        conn.close()
