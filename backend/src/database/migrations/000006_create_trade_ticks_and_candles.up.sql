CREATE TABLE IF NOT EXISTS trade_ticks (
    id BIGSERIAL PRIMARY KEY,
    ins_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    n_tran INTEGER NOT NULL,
    h_even INTEGER NOT NULL,
    ts_tehran TIMESTAMPTZ NOT NULL,
    ts_utc TIMESTAMPTZ NOT NULL,
    q_tit_tran BIGINT NOT NULL,
    p_tran NUMERIC NOT NULL,
    canceled BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_trade_ticks_ins_date_ntran UNIQUE (ins_code, trade_date, n_tran)
);

CREATE INDEX IF NOT EXISTS idx_trade_ticks_ins_code_ts_utc ON trade_ticks(ins_code, ts_utc);
CREATE INDEX IF NOT EXISTS idx_trade_ticks_ins_code_date ON trade_ticks(ins_code, trade_date);

CREATE TABLE IF NOT EXISTS candles (
    id BIGSERIAL PRIMARY KEY,
    ins_code TEXT NOT NULL,
    timeframe TEXT NOT NULL CHECK (timeframe IN ('1m', '5m', '15m', '1h')),
    bucket_start_utc TIMESTAMPTZ NOT NULL,
    open NUMERIC NOT NULL,
    high NUMERIC NOT NULL,
    low NUMERIC NOT NULL,
    close NUMERIC NOT NULL,
    volume BIGINT NOT NULL DEFAULT 0,
    trade_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_candles_ins_tf_bucket UNIQUE (ins_code, timeframe, bucket_start_utc)
);

CREATE INDEX IF NOT EXISTS idx_candles_ins_tf_bucket ON candles(ins_code, timeframe, bucket_start_utc);
