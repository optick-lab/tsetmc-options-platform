import json
from unittest.mock import MagicMock

import pytest

from crawler.discovery import (
    normalize_symbol,
    parse_date_string,
    parse_market_watch_payload,
    parse_search_payload,
)


def test_normalize_symbol():
    """Verify Arabic to Persian character mapping and whitespace/ZWNJ trimming."""
    assert normalize_symbol("تاصيكو") == "تاصیکو"
    assert normalize_symbol("فملي") == "فملی"
    assert normalize_symbol("هم تراز") == "همتراز"
    assert normalize_symbol("جوانه\u200cکوچک") == "جوانهکوچک"
    assert normalize_symbol("  خودرو  ") == "خودرو"


def test_parse_date_string():
    """Verify parsing YYYYMMDD and ISO date formats."""
    assert parse_date_string(20261216) == "2026-12-16"
    assert parse_date_string("20261216") == "2026-12-16"
    assert parse_date_string("2026-12-16") == "2026-12-16"
    assert parse_date_string(None) is None
    assert parse_date_string("") is None
    assert parse_date_string("invalid") is None


def test_parse_market_watch_payload():
    """Verify market watch payload parses call & put options and maps underlying ins_code."""
    sample_body = json.dumps({
        "instrumentOptMarketWatch": [
            {
                "uaInsCode": "65883838195688438",
                "lval30_UA": "خودرو",
                "insCode_C": "4526677786911636",
                "lVal18AFC_C": "ضخود1169",
                "lVal30_C": "اختيارخ خودرو-900-1405/11/07",
                "insCode_P": "2221988549184901",
                "lVal18AFC_P": "طخود1169",
                "lVal30_P": "اختيارف خودرو-900-1405/11/07",
                "strikePrice": 900.0,
                "contractSize": 1000,
                "beginDate": "20261031",
                "endDate": "20270127",
            }
        ]
    })

    # Mock DB connection and cursor
    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    # Mock get_underlying_assets query
    mock_cur.fetchall.return_value = [
        (11, "خودرو", "ایران خودرو", None, "stock")
    ]
    mock_cur.fetchone.return_value = (1,)

    stats = parse_market_watch_payload(sample_body, mock_conn)

    assert stats["options_upserted"] == 2  # 1 Call + 1 Put
    assert stats["underlyings_resolved"] == 1
    assert stats["resolved_symbols"] == ["خودرو"]


def test_parse_search_payload_disambiguation():
    """Verify search payload parsing handles single match, ambiguous matches, and not found."""
    # 1. Single match on Bourse (flow=1)
    body_single = json.dumps({
        "instrumentSearch": [
            {"insCode": "65883838195688438", "lVal18AFC": "خودرو", "lVal30": "ايران خودرو", "flow": 1},
            {"insCode": "99999999999999999", "lVal18AFC": "ضخود1169", "lVal30": "اختيارخ خودرو", "flow": 3},
        ]
    })
    inscode, name, status = parse_search_payload(body_single, "خودرو")
    assert status == "matched"
    assert inscode == "65883838195688438"
    assert name == "ايران خودرو"

    # 2. Ambiguous match (two candidates on flow=1 or flow=2)
    body_ambiguous = json.dumps({
        "instrumentSearch": [
            {"insCode": "11111", "lVal18AFC": "خودرو", "lVal30": "خودرو ۱", "flow": 1},
            {"insCode": "22222", "lVal18AFC": "خودرو", "lVal30": "خودرو ۲", "flow": 2},
        ]
    })
    inscode, name, status = parse_search_payload(body_ambiguous, "خودرو")
    assert status == "ambiguous"
    assert inscode is None

    # 3. Not found
    body_not_found = json.dumps({
        "instrumentSearch": [
            {"insCode": "33333", "lVal18AFC": "دیگر", "lVal30": "نماد دیگر", "flow": 1},
        ]
    })
    inscode, name, status = parse_search_payload(body_not_found, "خودرو")
    assert status == "not_found"
    assert inscode is None
