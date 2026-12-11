CREATE TABLE IF NOT EXISTS daily_prices (
    id BIGSERIAL PRIMARY KEY,
    ins_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    p_closing NUMERIC,
    p_dr_cot_val NUMERIC,
    price_first NUMERIC,
    price_min NUMERIC,
    price_max NUMERIC,
    price_yesterday NUMERIC,
    z_tot_tran INTEGER NOT NULL DEFAULT 0,
    q_tot_tran_5j BIGINT NOT NULL DEFAULT 0,
    q_tot_cap NUMERIC NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_daily_prices_ins_code_date UNIQUE (ins_code, trade_date)
);

CREATE INDEX IF NOT EXISTS idx_daily_prices_ins_code_date ON daily_prices(ins_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_daily_prices_z_tot_tran ON daily_prices(ins_code, z_tot_tran) WHERE z_tot_tran > 0;
