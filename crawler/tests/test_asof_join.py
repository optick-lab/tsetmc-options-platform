from datetime import datetime, timezone

from crawler.asof_join import asof_join_ticks


def test_asof_join_strictly_no_lookahead():
    """Verify option ticks match only prior or simultaneous underlying ticks, never future ones."""
    underlying_ticks = [
        {
            "ins_code": "UA1",
            "trade_date": "2024-05-24",
            "n_tran": 1,
            "ts_utc": datetime(2024, 5, 24, 6, 10, 0, tzinfo=timezone.utc),
            "p_tran": 5000.0,
            "q_tit_tran": 100,
            "canceled": False,
        },
        # Canceled underlying tick at 06:12 must be ignored
        {
            "ins_code": "UA1",
            "trade_date": "2024-05-24",
            "n_tran": 2,
            "ts_utc": datetime(2024, 5, 24, 6, 12, 0, tzinfo=timezone.utc),
            "p_tran": 9999.0,
            "q_tit_tran": 100,
            "canceled": True,
        },
        {
            "ins_code": "UA1",
            "trade_date": "2024-05-24",
            "n_tran": 3,
            "ts_utc": datetime(2024, 5, 24, 6, 15, 0, tzinfo=timezone.utc),
            "p_tran": 5100.0,
            "q_tit_tran": 200,
            "canceled": False,
        },
    ]

    option_ticks = [
        # 06:05 -> BEFORE any underlying tick: MUST be None (no look-ahead!)
        {
            "ins_code": "OPT1",
            "trade_date": "2024-05-24",
            "n_tran": 1,
            "ts_utc": datetime(2024, 5, 24, 6, 5, 0, tzinfo=timezone.utc),
            "p_tran": 250.0,
            "q_tit_tran": 10,
            "canceled": False,
        },
        # 06:10 -> exact match with UA1=5000.0 (lag=0s)
        {
            "ins_code": "OPT1",
            "trade_date": "2024-05-24",
            "n_tran": 2,
            "ts_utc": datetime(2024, 5, 24, 6, 10, 0, tzinfo=timezone.utc),
            "p_tran": 255.0,
            "q_tit_tran": 5,
            "canceled": False,
        },
        # 06:14 -> after canceled 06:12, before 06:15: MUST match 06:10 (5000.0, lag=240s)
        {
            "ins_code": "OPT1",
            "trade_date": "2024-05-24",
            "n_tran": 3,
            "ts_utc": datetime(2024, 5, 24, 6, 14, 0, tzinfo=timezone.utc),
            "p_tran": 260.0,
            "q_tit_tran": 20,
            "canceled": False,
        },
        # 06:16 -> after 06:15: MUST match 06:15 (5100.0, lag=60s)
        {
            "ins_code": "OPT1",
            "trade_date": "2024-05-24",
            "n_tran": 4,
            "ts_utc": datetime(2024, 5, 24, 6, 16, 0, tzinfo=timezone.utc),
            "p_tran": 270.0,
            "q_tit_tran": 15,
            "canceled": False,
        },
    ]

    result = asof_join_ticks(option_ticks, underlying_ticks)
    assert len(result) == 4

    assert result[0]["underlying_price"] is None
    assert result[0]["lag_seconds"] is None

    assert result[1]["underlying_price"] == 5000.0
    assert result[1]["lag_seconds"] == 0.0

    assert result[2]["underlying_price"] == 5000.0
    assert result[2]["lag_seconds"] == 240.0

    assert result[3]["underlying_price"] == 5100.0
    assert result[3]["lag_seconds"] == 60.0
