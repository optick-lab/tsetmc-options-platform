"""Durable tick queue: plan GetTradeHistory jobs, then run them one at a time."""

import json
import logging
import os
import time
from typing import Any, Callable, Dict, Optional, Tuple

from crawler.exceptions import BlockedException, QuietHoursException
from crawler.fetcher import PoliteFetcher
from crawler.telegram_log import TelegramLog

logger = logging.getLogger("crawler.tick_queue")

MAX_ATTEMPTS = 3


def plan_ticks(conn, base_url: str) -> Dict[str, int]:
    """Insert one tick job per option trading day. Existing raw responses are marked skipped."""
    base = base_url.rstrip("/")
    insert_sql = """
        INSERT INTO crawl_jobs (kind, ins_code, trade_date, url, status, updated_at)
        SELECT
            'tick',
            dp.ins_code,
            dp.trade_date,
            %s || '/Trade/GetTradeHistory/' || dp.ins_code || '/' || to_char(dp.trade_date, 'YYYYMMDD') || '/false',
            CASE WHEN EXISTS (
                SELECT 1 FROM raw_responses rr
                WHERE rr.http_status = 200
                  AND rr.is_blocked = false
                  AND rr.endpoint = '/Trade/GetTradeHistory/' || dp.ins_code || '/'
                      || to_char(dp.trade_date, 'YYYYMMDD') || '/false'
            ) THEN 'skipped' ELSE 'pending' END,
            now()
        FROM daily_prices dp
        WHERE dp.z_tot_tran > 0
          AND dp.ins_code IN (SELECT ins_code FROM option_contracts WHERE ins_code IS NOT NULL)
        ON CONFLICT (kind, ins_code, trade_date) DO NOTHING
    """
    with conn.cursor() as cur:
        cur.execute(insert_sql, (base,))
        inserted = cur.rowcount
        cur.execute(
            "SELECT status, count(*) FROM crawl_jobs WHERE kind = 'tick' GROUP BY status ORDER BY status"
        )
        counts = {row[0]: row[1] for row in cur.fetchall()}
    conn.commit()
    counts["inserted"] = inserted
    return counts


def run_queue(
    conn,
    fetcher: PoliteFetcher,
    limit: Optional[int] = None,
    refetch: bool = False,
    force_light: bool = False,
    block_wait: Optional[float] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    notify: Optional[TelegramLog] = None,
) -> int:
    """Run pending tick jobs with one worker. A block waits and retries the same job."""
    timeout = getattr(getattr(fetcher, "config", None), "request_timeout", None)
    if isinstance(timeout, (int, float)) and timeout < 45:
        fetcher.config.request_timeout = 45.0
    pace = Pace(fetcher)
    if block_wait is None:
        block_wait = float(os.getenv("TICK_BLOCK_WAIT_SECONDS", "900"))
    if notify is None:
        notify = TelegramLog()
    fetcher.on_retry = notify.push
    notify.push(f"صف تیک شروع شد\nفاصله اضافه: {pace.gap:.0f}s\nاگر بلاک شود {block_wait:.0f}s صبر می‌کند")

    jobs = _pending_jobs(conn, limit)
    if not jobs:
        print("tick queue: nothing pending")
        notify.push("صف تیک خالی است")
        return 0

    fetched = skipped = empty = errors = 0
    total = len(jobs)
    for idx, job in enumerate(jobs, start=1):
        job_id, ins_code, date_str, attempts = job
        endpoint = f"/Trade/GetTradeHistory/{ins_code}/{date_str}/false"
        while True:
            try:
                result = fetcher.fetch(
                    endpoint=endpoint,
                    ins_code=ins_code,
                    refetch=refetch,
                    force_light=force_light,
                )
                break
            except BlockedException:
                _mark(conn, job_id, "pending", "blocked", bump_attempt=False)
                pace.block()
                print(f"BLOCKED {ins_code} {date_str} — wait {block_wait:.0f}s")
                notify.push(f"بلاک شد\n{date_str} {ins_code}\n{block_wait:.0f}s صبر، بعد همان درخواست")
                sleep_fn(block_wait)
            except QuietHoursException as exc:
                logger.error("Quiet hours restriction: %s", exc)
                _print_summary(total, fetched, skipped, empty, errors, stopped=True)
                return 1
            except Exception as exc:
                errors += 1
                status = _attempt_status(attempts)
                attempts += 1
                _mark(conn, job_id, status, str(exc), bump_attempt=True)
                pace.slow_down()
                notify.push(f"{date_str} {ins_code}\nخطا\nفاصله اضافه: {pace.gap:.0f}s")
                logger.error("[%d/%d] %s %s -> error: %s", idx, total, ins_code, date_str, exc)
                result = None
                break
        if result is None:
            continue

        status, detail = classify_result(result)
        if status == "skipped":
            skipped += 1
            _mark(conn, job_id, "skipped", None, bump_attempt=False)
        elif status == "empty":
            empty += 1
            pace.success()
            _mark(conn, job_id, "empty", None, bump_attempt=True)
        elif status == "done":
            fetched += 1
            pace.success()
            _mark(conn, job_id, "done", None, bump_attempt=True)
        else:
            errors += 1
            stored = _attempt_status(attempts)
            pace.slow_down()
            _mark(conn, job_id, stored, detail, bump_attempt=True)
        label = {"done": "معامله", "empty": "خالی", "skipped": "قبلاً ذخیره شده", "error": "خطا"}.get(status, status)
        notify.push(f"{date_str} {ins_code}\n{label}\nفاصله اضافه: {pace.gap:.0f}s")
        logger.info("[%d/%d] %s %s -> %s gap=%.0fs", idx, total, ins_code, date_str, status, pace.gap)

    _print_summary(total, fetched, skipped, empty, errors, stopped=False)
    notify.push(f"این دسته تمام شد\nگرفته: {fetched}\nخالی: {empty}\nخطا: {errors}")
    return 0


class Pace:
    """Extra pause between tick requests. Starts at the measured floor and widens after trouble."""

    def __init__(self, fetcher: PoliteFetcher) -> None:
        raw = os.getenv("TICK_MIN_DELAY_SECONDS", "0")
        try:
            self.gap = max(0.0, float(raw))
        except ValueError:
            self.gap = 0.0
        self._ok = 0
        self._fetcher = fetcher
        self._apply(fetcher)

    def _apply(self, fetcher: PoliteFetcher) -> None:
        config = getattr(fetcher, "config", None)
        if config is not None and isinstance(getattr(config, "min_delay_seconds", None), (int, float)):
            # Retry backoff follows the live gap, not the old 300s default.
            config.min_delay_seconds = max(self.gap, 2.0)
        limiter = getattr(fetcher, "rate_limiter", None)
        if limiter is None:
            return
        interval = self.gap if self.gap > 0 else 0.001
        limiter.interval_seconds = interval
        limiter.fill_rate = 1.0 / interval
        limiter.tokens = getattr(limiter, "capacity", 1.0)

    def success(self) -> None:
        self._ok += 1
        if self.gap > 0 and self._ok >= 20:
            self.gap = max(0.0, self.gap * 0.8)
            self._ok = 0
            self._apply(self._fetcher)

    def slow_down(self) -> None:
        self._ok = 0
        self.gap = min(60.0, max(5.0, self.gap * 2 if self.gap else 5.0))
        self._apply(self._fetcher)

    def block(self) -> None:
        self._ok = 0
        self.gap = min(120.0, max(30.0, self.gap * 4 if self.gap else 30.0))
        self._apply(self._fetcher)


def classify_result(result) -> Tuple[str, Optional[str]]:
    if result.is_skipped:
        return "skipped", None
    record = result.record
    if record is None or record.http_status != 200 or record.is_blocked:
        status = record.http_status if record is not None else "error"
        return "error", result.error or f"http {status}"
    if trade_history_is_empty(record.body):
        return "empty", None
    return "done", None


def trade_history_is_empty(body: str) -> bool:
    try:
        payload = json.loads(body)
    except (TypeError, json.JSONDecodeError):
        return False
    history = payload.get("tradeHistory")
    return isinstance(history, list) and len(history) == 0


def _attempt_status(attempts_before: int) -> str:
    if attempts_before + 1 >= MAX_ATTEMPTS:
        return "error"
    return "pending"


def _pending_jobs(conn, limit: Optional[int]):
    sql = """
        SELECT id, ins_code, to_char(trade_date, 'YYYYMMDD'), attempts
        FROM crawl_jobs
        WHERE kind = 'tick' AND status = 'pending'
        ORDER BY trade_date DESC, id
    """
    params: Tuple[Any, ...] = ()
    if limit is not None and limit > 0:
        sql += " LIMIT %s"
        params = (int(limit),)
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def _mark(conn, job_id: int, status: str, error: Optional[str], bump_attempt: bool) -> None:
    if bump_attempt:
        sql = """
            UPDATE crawl_jobs
            SET status = %s, last_error = %s, attempts = attempts + 1, updated_at = now()
            WHERE id = %s
        """
    else:
        sql = """
            UPDATE crawl_jobs
            SET status = %s, last_error = %s, updated_at = now()
            WHERE id = %s
        """
    with conn.cursor() as cur:
        cur.execute(sql, (status, error, job_id))
    conn.commit()


def _print_summary(total, fetched, skipped, empty, errors, stopped: bool) -> None:
    print("==================================================")
    print("Tick queue" + (" stopped" if stopped else " summary"))
    print(f"  Considered: {total}")
    print(f"  Fetched:    {fetched}")
    print(f"  Skipped:    {skipped}")
    print(f"  Empty:      {empty}")
    print(f"  Errors:     {errors}")
    print("==================================================")
