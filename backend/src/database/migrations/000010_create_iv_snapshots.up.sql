CREATE TABLE IF NOT EXISTS iv_snapshots (
    id BIGSERIAL PRIMARY KEY,
    underlying_id BIGINT NOT NULL REFERENCES underlying_assets(id) ON DELETE CASCADE,
    option_ins_code TEXT NOT NULL,
    option_symbol TEXT NOT NULL,
    option_type TEXT NOT NULL CHECK (option_type IN ('call', 'put')),
    trade_date DATE NOT NULL,
    expiry_date DATE NOT NULL,
    days_to_expiry INTEGER NOT NULL,
    spot_price NUMERIC NOT NULL,
    strike_price NUMERIC NOT NULL,
    option_price NUMERIC NOT NULL,
    moneyness DOUBLE PRECISION NOT NULL,
    risk_free_rate DOUBLE PRECISION NOT NULL DEFAULT 0.30,
    iv_annual DOUBLE PRECISION NOT NULL,
    rv_forward_annual DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_iv_snapshots_opt_date UNIQUE (option_ins_code, trade_date)
);

CREATE INDEX IF NOT EXISTS idx_iv_snapshots_ua_date_exp ON iv_snapshots(underlying_id, trade_date DESC, expiry_date, strike_price);
CREATE INDEX IF NOT EXISTS idx_iv_snapshots_ua_rv ON iv_snapshots(underlying_id, trade_date DESC) WHERE rv_forward_annual IS NOT NULL;
