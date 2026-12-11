from unittest.mock import MagicMock, patch

from crawler.cli import run_cli
from crawler.tick_crawler import get_pending_tick_jobs


def test_get_pending_tick_jobs():
    """Verify get_pending_tick_jobs queries daily_prices with z_tot_tran > 0."""
    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_cur.fetchall.return_value = [
        ("5118097706679", "20230524", 104),
        ("5118097706679", "20230523", 34),
    ]

    jobs = get_pending_tick_jobs(mock_conn, ins_code="5118097706679")
    assert len(jobs) == 2
    assert jobs[0]["date_str"] == "20230524"
    assert jobs[0]["z_tot_tran"] == 104


def test_crawl_ticks_dry_run(capsys):
    """Verify crawl-ticks --dry-run prints planned jobs without HTTP calls."""
    with patch("crawler.tick_crawler.get_connection") as mock_get_conn:
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cur
        mock_cur.fetchall.return_value = [
            ("5118097706679", "20230524", 104),
        ]
        mock_get_conn.return_value = mock_conn

        mock_fetcher = MagicMock()
        mock_fetcher.config.min_delay_seconds = 300.0

        exit_code = run_cli(["crawl-ticks", "--dry-run"], fetcher_instance=mock_fetcher)
        assert exit_code == 0
        assert mock_fetcher.fetch.call_count == 0
        out = capsys.readouterr().out
        assert "DRY-RUN: Planned crawl-ticks run" in out
        assert "5118097706679/20230524/false" in out
