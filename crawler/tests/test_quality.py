from unittest.mock import MagicMock

from crawler.quality import compute_quality_metrics, save_quality_report


def test_compute_and_save_quality_metrics():
    """Verify quality metrics calculation and persistence with mocked DB cursor."""
    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    mock_cur.fetchone.side_effect = [
        (25, 25),                # underlyings
        (1500, 1000, 500),       # options
        (300000, 200000),        # daily_prices
        (86000000, 1200, 0, 198000, 197000),  # tick_daily + reconciled
        (13600000,),             # candles
        (85000000, 0, 84000000), # option_tick_stream
    ]
    mock_cur.fetchall.return_value = [("done", 193596), ("empty", 8690)]

    metrics = compute_quality_metrics(mock_conn)
    assert metrics["total_underlyings"] == 25
    assert metrics["tick_coverage_pct"] == 99.0
    assert metrics["reconciliation_pct"] == 98.5
    assert metrics["lookahead_violations"] == 0
    assert metrics["details"]["crawl_jobs"]["done"] == 193596

    mock_cur.fetchone.side_effect = [(42,)]
    report_id = save_quality_report(mock_conn, metrics)
    assert report_id == 42
