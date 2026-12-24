"""Phase 2 (Topic 6): Black-Scholes Implied Volatility Solver & Forward Realized Volatility Engine."""

from bisect import bisect_left, bisect_right
import json
import logging
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from psycopg2.extras import execute_values

from crawler.config import CrawlerConfig
from crawler.db import get_connection

logger = logging.getLogger("crawler.iv_engine")

SQRT_2 = math.sqrt(2.0)
DAY_HISTORY_DATE_RE = re.compile(r"/GetInstrmentsHistoryInDay/(\d{8})")


def backfill_underlying_daily_from_raw(conn) -> int:
    """
    Extracts daily prices for all resolved underlying_assets from stored
    GetInstrmentsHistoryInDay raw_responses into daily_prices (zero HTTP requests).
    """
    with conn.cursor() as cur:
        cur.execute("SELECT ins_code FROM underlying_assets WHERE ins_code IS NOT NULL;")
        ua_codes = {str(r[0]).strip() for r in cur.fetchall() if r[0]}

    if not ua_codes:
        return 0

    inserted = 0
    last_id = 0
    batch: List[Tuple[Any, ...]] = []

    while True:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, endpoint, body
                FROM raw_responses
                WHERE id > %s
                  AND endpoint LIKE '%%GetInstrmentsHistoryInDay%%'
                  AND http_status = 200
                  AND is_blocked = false
                  AND length(body) > 100
                ORDER BY id ASC
                LIMIT 100;
                """,
                (last_id,),
            )
            rows = cur.fetchall()
        if not rows:
            break

        for raw_id, endpoint, body in rows:
            last_id = raw_id
            m = DAY_HISTORY_DATE_RE.search(endpoint or "")
            if not m:
                continue
            d = m.group(1)
            trade_date = f"{d[0:4]}-{d[4:6]}-{d[6:8]}"
            try:
                items = json.loads(body).get("closingPriceDailyHistoryWithInstDetails") or []
            except Exception:
                continue

            for it in items:
                code = str(it.get("insCode") or "").strip()
                if code not in ua_codes:
                    continue
                batch.append((
                    code,
                    trade_date,
                    it.get("pClosing"),
                    it.get("pDrCotVal"),
                    it.get("priceFirst"),
                    it.get("priceMin"),
                    it.get("priceMax"),
                    it.get("priceYesterday"),
                    int(it.get("zTotTran") or 0),
                    int(it.get("qTotTran5J") or 0),
                    float(it.get("qTotCap") or 0.0),
                ))

        if len(batch) >= 1000:
            inserted += _upsert_daily_batch(conn, batch)
            batch.clear()

    if batch:
        inserted += _upsert_daily_batch(conn, batch)

    logger.info("Backfilled %d underlying daily_prices rows from raw_responses", inserted)
    return inserted


def _upsert_daily_batch(conn, rows: List[Tuple[Any, ...]]) -> int:
    if not rows:
        return 0
    with conn.cursor() as cur:
        execute_values(
            cur,
            """
            INSERT INTO daily_prices (
                ins_code, trade_date, p_closing, p_dr_cot_val,
                price_first, price_min, price_max, price_yesterday,
                z_tot_tran, q_tot_tran_5j, q_tot_cap, updated_at
            ) VALUES %s
            ON CONFLICT (ins_code, trade_date) DO UPDATE SET
                p_closing = EXCLUDED.p_closing,
                p_dr_cot_val = EXCLUDED.p_dr_cot_val,
                price_first = EXCLUDED.price_first,
                price_min = EXCLUDED.price_min,
                price_max = EXCLUDED.price_max,
                price_yesterday = EXCLUDED.price_yesterday,
                z_tot_tran = EXCLUDED.z_tot_tran,
                q_tot_tran_5j = EXCLUDED.q_tot_tran_5j,
                q_tot_cap = EXCLUDED.q_tot_cap,
                updated_at = now();
            """,
            rows,
            template="(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())",
            page_size=1000,
        )
    conn.commit()
    return len(rows)


def norm_cdf(x: float) -> float:
    """Standard normal cumulative distribution function."""
    return 0.5 * (1.0 + math.erf(x / SQRT_2))


def bs_price(
    S: float,
    K: float,
    T: float,
    r: float,
    sigma: float,
    option_type: str,
    q: float = 0.0,
) -> float:
    """European Black-Scholes option price for call or put."""
    if T <= 0.0 or sigma <= 0.0 or S <= 0.0 or K <= 0.0:
        intrinsic = max(0.0, S - K) if option_type == "call" else max(0.0, K - S)
        return intrinsic

    sqrt_t = math.sqrt(T)
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / (sigma * sqrt_t)
    d2 = d1 - sigma * sqrt_t

    disc_q = math.exp(-q * T)
    disc_r = math.exp(-r * T)

    if option_type == "call":
        return S * disc_q * norm_cdf(d1) - K * disc_r * norm_cdf(d2)
    elif option_type == "put":
        return K * disc_r * norm_cdf(-d2) - S * disc_q * norm_cdf(-d1)
    else:
        raise ValueError(f"Unsupported option_type: {option_type}")


def implied_volatility(
    market_price: float,
    S: float,
    K: float,
    T: float,
    r: float,
    option_type: str,
    q: float = 0.0,
    tol: float = 1e-6,
    max_iter: int = 80,
) -> Optional[float]:
    """
    Computes annualized Implied Volatility via bisection on [0.005, 5.0].
    Returns None if market_price violates no-arbitrage bounds or fails to converge.
    """
    if market_price <= 0.0 or S <= 0.0 or K <= 0.0 or T <= 0.0:
        return None

    disc_q = math.exp(-q * T)
    disc_r = math.exp(-r * T)

    # No-arbitrage lower & upper bounds
    if option_type == "call":
        lower_bound = max(0.0, S * disc_q - K * disc_r)
        upper_bound = S * disc_q
    elif option_type == "put":
        lower_bound = max(0.0, K * disc_r - S * disc_q)
        upper_bound = K * disc_r
    else:
        return None

    if market_price <= lower_bound or market_price >= upper_bound:
        return None

    lo = 0.005
    hi = 5.0
    f_lo = bs_price(S, K, T, r, lo, option_type, q) - market_price
    f_hi = bs_price(S, K, T, r, hi, option_type, q) - market_price

    if f_lo * f_hi > 0:
        return None

    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        f_mid = bs_price(S, K, T, r, mid, option_type, q) - market_price
        if abs(f_mid) < tol or (hi - lo) < tol:
            return mid
        if f_lo * f_mid <= 0:
            hi = mid
            f_hi = f_mid
        else:
            lo = mid
            f_lo = f_mid

    return 0.5 * (lo + hi)


def realized_volatility_annual(
    prices: Sequence[float],
    trading_days_per_year: float = 240.0,
) -> Optional[float]:
    """
    Computes annualized realized volatility from a chronologically ordered sequence of closing prices
    using sample standard deviation of log returns * sqrt(trading_days_per_year).
    Requires at least 3 prices (>= 2 log returns).
    """
    clean = [float(p) for p in prices if p is not None and float(p) > 0]
    if len(clean) < 3:
        return None

    log_returns = [math.log(clean[i] / clean[i - 1]) for i in range(1, len(clean))]
    n = len(log_returns)
    mean_r = sum(log_returns) / n
    var = sum((x - mean_r) ** 2 for x in log_returns) / (n - 1)
    if var < 0:
        return None
    return math.sqrt(var * trading_days_per_year)


def run_compute_iv(
    config: Optional[CrawlerConfig] = None,
    risk_free_rate: float = 0.30,
    dividend_yield: float = 0.0,
) -> int:
    """
    Computes Black-Scholes IV and horizon-matched forward Realized Volatility (RV)
    across all option contracts and trading days in PostgreSQL, upserting into iv_snapshots.
    """
    cfg = config or CrawlerConfig.from_env()
    conn = get_connection(cfg)
    try:
        # 1. Load underlying daily price series into memory for fast forward RV lookup
        with conn.cursor() as cur:
            cur.execute("""
                SELECT ua.id, dp.trade_date, COALESCE(dp.p_closing, dp.p_dr_cot_val)::float
                FROM underlying_assets ua
                JOIN daily_prices dp ON dp.ins_code = ua.ins_code
                WHERE ua.ins_code IS NOT NULL
                  AND COALESCE(dp.p_closing, dp.p_dr_cot_val) > 0
                ORDER BY ua.id ASC, dp.trade_date ASC;
            """)
            ua_series: Dict[int, Tuple[List[Any], List[float]]] = {}
            ua_price_map: Dict[Tuple[int, Any], float] = {}
            for ua_id, tdate, price in cur.fetchall():
                if ua_id not in ua_series:
                    ua_series[ua_id] = ([], [])
                ua_series[ua_id][0].append(tdate)
                ua_series[ua_id][1].append(price)
                ua_price_map[(ua_id, tdate)] = price

        logger.info("Loaded daily price series for %d underlyings", len(ua_series))
        if not ua_series:
            backfill_underlying_daily_from_raw(conn)
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT ua.id, dp.trade_date, COALESCE(dp.p_closing, dp.p_dr_cot_val)::float
                    FROM underlying_assets ua
                    JOIN daily_prices dp ON dp.ins_code = ua.ins_code
                    WHERE ua.ins_code IS NOT NULL
                      AND COALESCE(dp.p_closing, dp.p_dr_cot_val) > 0
                    ORDER BY ua.id ASC, dp.trade_date ASC;
                """)
                for ua_id, tdate, price in cur.fetchall():
                    if ua_id not in ua_series:
                        ua_series[ua_id] = ([], [])
                    ua_series[ua_id][0].append(tdate)
                    ua_series[ua_id][1].append(price)
                    ua_price_map[(ua_id, tdate)] = price
            logger.info("Reloaded daily price series for %d underlyings after backfill", len(ua_series))

        # 2. Fetch fresh option trading days (z_tot_tran > 0, days_to_expiry >= 3)
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    oc.underlying_id,
                    oc.ins_code,
                    oc.symbol,
                    oc.option_type,
                    dp.trade_date,
                    oc.end_date,
                    (oc.end_date - dp.trade_date) AS days_to_expiry,
                    oc.strike_price::float,
                    COALESCE(dp.p_dr_cot_val, dp.p_closing)::float AS opt_price
                FROM option_contracts oc
                JOIN daily_prices dp ON dp.ins_code = oc.ins_code
                WHERE dp.z_tot_tran > 0
                  AND COALESCE(dp.p_dr_cot_val, dp.p_closing) > 0
                  AND oc.strike_price > 0
                  AND (oc.end_date - dp.trade_date) >= 3
                ORDER BY dp.trade_date DESC;
            """)
            option_rows = cur.fetchall()

        logger.info("Scanning %d traded option-day records for IV calculation...", len(option_rows))

        batch: List[Tuple[Any, ...]] = []
        solved_count = 0
        with_rv_count = 0

        for (
            ua_id,
            opt_ins,
            opt_sym,
            opt_type,
            tdate,
            expiry,
            dte,
            strike,
            opt_price,
        ) in option_rows:
            spot = ua_price_map.get((ua_id, tdate))
            if not spot or spot <= 0:
                continue

            T = dte / 365.0
            iv = implied_volatility(
                market_price=opt_price,
                S=spot,
                K=strike,
                T=T,
                r=risk_free_rate,
                option_type=opt_type,
                q=dividend_yield,
            )
            if iv is None:
                continue

            # Forward Realized Volatility over [trade_date .. expiry_date]
            rv_fwd: Optional[float] = None
            if ua_id in ua_series:
                dates_list, prices_list = ua_series[ua_id]
                i_start = bisect_left(dates_list, tdate)
                i_end = bisect_right(dates_list, expiry)
                window_prices = prices_list[i_start:i_end]
                if len(window_prices) >= 5:
                    rv_fwd = realized_volatility_annual(window_prices)
                    if rv_fwd is not None:
                        with_rv_count += 1

            moneyness = strike / spot
            batch.append((
                ua_id,
                opt_ins,
                opt_sym,
                opt_type,
                tdate,
                expiry,
                int(dte),
                spot,
                strike,
                opt_price,
                round(moneyness, 6),
                risk_free_rate,
                round(iv, 6),
                round(rv_fwd, 6) if rv_fwd is not None else None,
            ))
            solved_count += 1

            if len(batch) >= 2000:
                _upsert_iv_batch(conn, batch)
                batch.clear()

        if batch:
            _upsert_iv_batch(conn, batch)

        print("==================================================")
        print("Compute-IV Summary:")
        print(f"  Option-days scanned: {len(option_rows)}")
        print(f"  Valid IV solved:     {solved_count}")
        print(f"  With forward RV:     {with_rv_count}")
        print(f"  Risk-free rate (r):  {risk_free_rate * 100:.1f}%")
        print("==================================================")
        return 0
    finally:
        conn.close()


def _upsert_iv_batch(conn, rows: List[Tuple[Any, ...]]) -> None:
    with conn.cursor() as cur:
        execute_values(
            cur,
            """
            INSERT INTO iv_snapshots (
                underlying_id, option_ins_code, option_symbol, option_type,
                trade_date, expiry_date, days_to_expiry,
                spot_price, strike_price, option_price, moneyness,
                risk_free_rate, iv_annual, rv_forward_annual
            ) VALUES %s
            ON CONFLICT (option_ins_code, trade_date) DO UPDATE SET
                spot_price = EXCLUDED.spot_price,
                option_price = EXCLUDED.option_price,
                moneyness = EXCLUDED.moneyness,
                risk_free_rate = EXCLUDED.risk_free_rate,
                iv_annual = EXCLUDED.iv_annual,
                rv_forward_annual = EXCLUDED.rv_forward_annual;
            """,
            rows,
            page_size=1000,
        )
    conn.commit()
