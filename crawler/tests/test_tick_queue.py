from types import SimpleNamespace
from unittest.mock import MagicMock

from crawler.cli import run_cli
from crawler.exceptions import BlockedException
from crawler.tick_queue import classify_result, run_queue, trade_history_is_empty


class ScriptCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql, params=None):
        self.conn.executed.append((sql, params))

    def fetchall(self):
        if not self.conn.pending_batches:
            return []
        return self.conn.pending_batches.pop(0)


class ScriptConn:
    def __init__(self, jobs):
        self.pending_batches = [jobs]
        self.executed = []
        self.commits = 0

    def cursor(self):
        return ScriptCursor(self)

    def commit(self):
        self.commits += 1


def _result(status=200, body='{"tradeHistory":[{"nTran":1}]}', skipped=False, blocked=False):
    record = SimpleNamespace(http_status=status, is_blocked=blocked, body=body)
    return SimpleNamespace(record=record, is_skipped=skipped, error=None)


def test_trade_history_is_empty():
    assert trade_history_is_empty('{"tradeHistory":[]}')
    assert not trade_history_is_empty('{"tradeHistory":[{"nTran":1}]}')


def test_classify_skipped_and_empty():
    assert classify_result(SimpleNamespace(is_skipped=True, record=None, error=None))[0] == "skipped"
    assert classify_result(_result(body='{"tradeHistory":[]}'))[0] == "empty"
    assert classify_result(_result())[0] == "done"


def test_plan_ticks_dry_run_does_not_open_db(capsys):
    code = run_cli(["plan-ticks", "--dry-run"])
    assert code == 0
    assert "DRY-RUN: plan-ticks" in capsys.readouterr().out


def test_run_queue_waits_and_retries_after_block(capsys):
    conn = ScriptConn([
        (1, "111", "20240605", 0),
        (2, "222", "20240604", 0),
    ])
    fetcher = MagicMock()
    fetcher.config.request_timeout = 45
    fetcher.config.min_delay_seconds = 300
    fetcher.fetch.side_effect = [
        _result(),
        BlockedException("blocked"),
        _result(),
    ]
    waits = []

    code = run_queue(conn, fetcher, limit=2, block_wait=900, sleep_fn=waits.append, notify=MagicMock())
    assert code == 0
    assert waits == [900]
    updates = [params for sql, params in conn.executed if sql and "UPDATE crawl_jobs" in sql]
    assert updates[0][0] == "done"
    assert updates[1][0] == "pending"
    assert updates[1][1] == "blocked"
    assert updates[2][0] == "done"
    assert "BLOCKED" in capsys.readouterr().out
