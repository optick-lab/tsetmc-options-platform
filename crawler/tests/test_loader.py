from datetime import timezone
import json

from crawler.loader import (
    extract_ins_code_and_date,
    parse_heven_to_timestamps,
    parse_trade_ticks_rows,
)


def test_parse_heven_to_timestamps():
    """Verify dEven + hEven (e.g. 90005) converts to Tehran and UTC timestamps."""
    ts_tehran, ts_utc = parse_heven_to_timestamps("20230524", 90005)
    assert ts_tehran.hour == 9
    assert ts_tehran.minute == 0
    assert ts_tehran.second == 5
    # 2023-05-24 in Tehran is UTC+03:30 -> 05:30:05Z
    assert ts_utc.tzinfo == timezone.utc
    assert ts_utc.hour == 5
    assert ts_utc.minute == 30
    assert ts_utc.second == 5


def test_extract_ins_code_and_date():
    code, d = extract_ins_code_and_date("/Trade/GetTradeHistory/5118097706679/20230524/false", None)
    assert code == "5118097706679"
    assert d == "2023-05-24"


def test_parse_trade_ticks_rows():
    body = json.dumps({
        "tradeHistory": [
            {"nTran": 104, "hEven": 122949, "qTitTran": 900, "pTran": 760.0, "canceled": 0},
            {"nTran": 103, "hEven": 122939, "qTitTran": 10, "pTran": 760.0, "canceled": 1},
        ]
    })
    rows = parse_trade_ticks_rows(body, "5118097706679", "2023-05-24")
    assert len(rows) == 2
    assert rows[0][2] == 104
    assert rows[0][8] is False
    assert rows[1][8] is True
