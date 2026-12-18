CREATE TABLE IF NOT EXISTS data_quality_reports (
    id BIGSERIAL PRIMARY KEY,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    total_underlyings INTEGER NOT NULL DEFAULT 0,
    resolved_underlyings INTEGER NOT NULL DEFAULT 0,
    total_options INTEGER NOT NULL DEFAULT 0,
    active_options INTEGER NOT NULL DEFAULT 0,
    expired_options INTEGER NOT NULL DEFAULT 0,
    total_daily_rows BIGINT NOT NULL DEFAULT 0,
    trading_days_with_volume BIGINT NOT NULL DEFAULT 0,
    trading_days_with_ticks BIGINT NOT NULL DEFAULT 0,
    tick_coverage_pct DOUBLE PRECISION NOT NULL DEFAULT 0,
    reconciled_days BIGINT NOT NULL DEFAULT 0,
    reconciliation_pct DOUBLE PRECISION NOT NULL DEFAULT 0,
    total_ticks BIGINT NOT NULL DEFAULT 0,
    canceled_ticks BIGINT NOT NULL DEFAULT 0,
    invalid_price_or_volume_ticks BIGINT NOT NULL DEFAULT 0,
    total_candles BIGINT NOT NULL DEFAULT 0,
    total_stream_rows BIGINT NOT NULL DEFAULT 0,
    lookahead_violations BIGINT NOT NULL DEFAULT 0,
    details JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_data_quality_reports_generated_at ON data_quality_reports(generated_at DESC);
