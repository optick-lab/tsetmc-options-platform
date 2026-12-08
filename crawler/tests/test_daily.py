import json
from unittest.mock import MagicMock

from crawler.daily import parse_daily_list_payload


def test_parse_daily_list_payload():
    """Verify GetClosingPriceDailyList JSON parses into daily_prices upserts."""
    sample_body = json.dumps({
        "closingPriceDaily": [
            {
                "dEven": 20230524,
                "pClosing": 802,
                "pDrCotVal": 760,
                "priceFirst": 800,
                "priceMin": 755,
                "priceMax": 880,
                "priceYesterday": 899,
                "zTotTran": 104,
                "qTotTran5J": 29248,
                "qTotCap": 23450000000.0,
            },
            {
                "dEven": 20230523,
                "pClosing": 899,
                "pDrCotVal": 860,
                "priceFirst": 935,
                "priceMin": 855,
                "priceMax": 946,
                "priceYesterday": 908,
                "zTotTran": 0,
                "qTotTran5J": 0,
                "qTotCap": 0.0,
            },
        ]
    })

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_cur.fetchone.return_value = (1,)

    stats = parse_daily_list_payload(sample_body, "5118097706679", mock_conn)
    assert stats["total_rows"] == 2
    assert stats["upserted"] == 2
    assert stats["trading_days"] == 1
