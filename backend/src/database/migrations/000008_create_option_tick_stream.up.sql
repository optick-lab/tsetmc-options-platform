CREATE TABLE IF NOT EXISTS option_tick_stream (
    id BIGSERIAL PRIMARY KEY,
    option_ins_code TEXT NOT NULL,
    underlying_ins_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    n_tran INTEGER NOT NULL,
    ts_utc TIMESTAMPTZ NOT NULL,
    option_price NUMERIC NOT NULL,
    option_volume BIGINT NOT NULL,
    underlying_price NUMERIC,
    underlying_ts_utc TIMESTAMPTZ,
    lag_seconds DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_option_tick_stream_ins_date_ntran UNIQUE (option_ins_code, trade_date, n_tran),
    CONSTRAINT chk_option_tick_stream_no_lookahead CHECK (underlying_ts_utc IS NULL OR underlying_ts_utc <= ts_utc)
);

CREATE INDEX IF NOT EXISTS idx_option_tick_stream_opt_ts ON option_tick_stream(option_ins_code, ts_utc);
CREATE INDEX IF NOT EXISTS idx_option_tick_stream_ua_ts ON option_tick_stream(underlying_ins_code, ts_utc);
