from datetime import datetime, timezone

import pytest

from crawler.candles import aggregate_ticks_to_candles, floor_timestamp_utc


def test_floor_timestamp_utc():
    ts = datetime(2024, 5, 24, 6, 17, 45, tzinfo=timezone.utc)
    assert floor_timestamp_utc(ts, "1m") == datetime(2024, 5, 24, 6, 17, 0, tzinfo=timezone.utc)
    assert floor_timestamp_utc(ts, "5m") == datetime(2024, 5, 24, 6, 15, 0, tzinfo=timezone.utc)
    assert floor_timestamp_utc(ts, "15m") == datetime(2024, 5, 24, 6, 15, 0, tzinfo=timezone.utc)
    assert floor_timestamp_utc(ts, "1h") == datetime(2024, 5, 24, 6, 0, 0, tzinfo=timezone.utc)

    with pytest.raises(ValueError):
        floor_timestamp_utc(ts, "2m")


def test_aggregate_ticks_to_candles_excludes_canceled_and_orders_ohlc():
    """Verify OHLCV aggregation excludes canceled trades and preserves chronological open/close."""
    ticks = [
        # Out-of-order ticks in the same 5m bucket (06:00-06:05)
        {
            "ins_code": "111",
            "ts_utc": datetime(2024, 5, 24, 6, 3, 10, tzinfo=timezone.utc),
            "n_tran": 3,
            "p_tran": 120.0,
            "q_tit_tran": 50,
            "canceled": False,
        },
        {
            "ins_code": "111",
            "ts_utc": datetime(2024, 5, 24, 6, 1, 5, tzinfo=timezone.utc),
            "n_tran": 1,
            "p_tran": 100.0,
            "q_tit_tran": 10,
            "canceled": False,
        },
        {
            "ins_code": "111",
            "ts_utc": datetime(2024, 5, 24, 6, 2, 0, tzinfo=timezone.utc),
            "n_tran": 2,
            "p_tran": 150.0,
            "q_tit_tran": 20,
            "canceled": False,
        },
        # Canceled trade with extreme price — must be ignored!
        {
            "ins_code": "111",
            "ts_utc": datetime(2024, 5, 24, 6, 4, 0, tzinfo=timezone.utc),
            "n_tran": 4,
            "p_tran": 9999.0,
            "q_tit_tran": 1000,
            "canceled": True,
        },
        # Second 5m bucket (06:05-06:10)
        {
            "ins_code": "111",
            "ts_utc": datetime(2024, 5, 24, 6, 6, 0, tzinfo=timezone.utc),
            "n_tran": 5,
            "p_tran": 90.0,
            "q_tit_tran": 30,
            "canceled": False,
        },
    ]

    candles = aggregate_ticks_to_candles(ticks, "5m")
    assert len(candles) == 2

    c1 = candles[0]
    assert c1["bucket_start_utc"] == datetime(2024, 5, 24, 6, 0, 0, tzinfo=timezone.utc)
    assert c1["open"] == 100.0
    assert c1["high"] == 150.0
    assert c1["low"] == 100.0
    assert c1["close"] == 120.0
    assert c1["volume"] == 80
    assert c1["trade_count"] == 3

    c2 = candles[1]
    assert c2["bucket_start_utc"] == datetime(2024, 5, 24, 6, 5, 0, tzinfo=timezone.utc)
    assert c2["open"] == 90.0
    assert c2["close"] == 90.0
    assert c2["volume"] == 30
    assert c2["trade_count"] == 1
