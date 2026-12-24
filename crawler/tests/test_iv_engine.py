import math
import pytest

from crawler.iv_engine import bs_price, implied_volatility, realized_volatility_annual


def test_put_call_parity():
    """Verify Black-Scholes satisfies put-call parity: C - P = S*e^(-qT) - K*e^(-rT)."""
    S, K, T, r, q, sigma = 10000.0, 9500.0, 0.25, 0.30, 0.0, 0.45
    c = bs_price(S, K, T, r, sigma, "call", q)
    p = bs_price(S, K, T, r, sigma, "put", q)
    lhs = c - p
    rhs = S * math.exp(-q * T) - K * math.exp(-r * T)
    assert pytest.approx(lhs, rel=1e-6) == rhs


def test_implied_volatility_round_trip():
    """Verify IV solver accurately recovers sigma for call and put across ITM/ATM/OTM."""
    S, T, r = 10000.0, 60 / 365.0, 0.30
    for opt_type in ("call", "put"):
        for K in (8500.0, 10000.0, 11500.0):
            for true_sigma in (0.20, 0.45, 0.85):
                price = bs_price(S, K, T, r, true_sigma, opt_type)
                recovered = implied_volatility(price, S, K, T, r, opt_type)
                assert recovered is not None
                assert pytest.approx(recovered, abs=1e-4) == true_sigma


def test_implied_volatility_rejects_arbitrage_violation():
    """Verify option price below intrinsic bound returns None."""
    # Deep ITM call with price below S - K*e^(-rT)
    assert implied_volatility(100.0, 10000.0, 8000.0, 0.25, 0.30, "call") is None
    assert implied_volatility(0.0, 10000.0, 10000.0, 0.25, 0.30, "call") is None


def test_realized_volatility_annual():
    """Verify annualized realized volatility on a constant-return vs alternating series."""
    # Constant +1% daily log return -> zero variance -> RV = 0
    prices_const = [100.0 * math.exp(0.01 * i) for i in range(10)]
    rv_const = realized_volatility_annual(prices_const)
    assert rv_const is not None
    assert rv_const < 1e-9

    # Alternating +2% / -2% log returns -> non-zero positive RV
    prices_alt = [100.0]
    for i in range(1, 20):
        step = 0.02 if i % 2 == 1 else -0.02
        prices_alt.append(prices_alt[-1] * math.exp(step))
    rv_alt = realized_volatility_annual(prices_alt)
    assert rv_alt is not None
    assert 0.25 < rv_alt < 0.40
