package dto

import (
	"encoding/json"
	"time"
)

// DataQualityReportDto represents a persisted Phase 1 data quality report.
type DataQualityReportDto struct {
	ID                         int64           `json:"id"`
	GeneratedAt                time.Time       `json:"generated_at"`
	TotalUnderlyings           int             `json:"total_underlyings"`
	ResolvedUnderlyings        int             `json:"resolved_underlyings"`
	TotalOptions               int             `json:"total_options"`
	ActiveOptions              int             `json:"active_options"`
	ExpiredOptions             int             `json:"expired_options"`
	TotalDailyRows             int64           `json:"total_daily_rows"`
	TradingDaysWithVolume      int64           `json:"trading_days_with_volume"`
	TradingDaysWithTicks       int64           `json:"trading_days_with_ticks"`
	TickCoveragePct            float64         `json:"tick_coverage_pct"`
	ReconciledDays             int64           `json:"reconciled_days"`
	ReconciliationPct          float64         `json:"reconciliation_pct"`
	TotalTicks                 int64           `json:"total_ticks"`
	CanceledTicks              int64           `json:"canceled_ticks"`
	InvalidPriceOrVolumeTicks  int64           `json:"invalid_price_or_volume_ticks"`
	TotalCandles               int64           `json:"total_candles"`
	TotalStreamRows            int64           `json:"total_stream_rows"`
	LookaheadViolations        int64           `json:"lookahead_violations"`
	Details                    json.RawMessage `json:"details"`
}

// DailyPriceDto represents a single daily OHLCV row from daily_prices.
type DailyPriceDto struct {
	InsCode        string   `json:"ins_code"`
	TradeDate      string   `json:"trade_date"`
	PClosing       *float64 `json:"p_closing"`
	PDrCotVal      *float64 `json:"p_dr_cot_val"`
	PriceFirst     *float64 `json:"price_first"`
	PriceMin       *float64 `json:"price_min"`
	PriceMax       *float64 `json:"price_max"`
	PriceYesterday *float64 `json:"price_yesterday"`
	ZTotTran       int      `json:"z_tot_tran"`
	QTotTran5J     int64    `json:"q_tot_tran_5j"`
	QTotCap        float64  `json:"q_tot_cap"`
}

// CandleDto represents a single OHLCV candle from candles.
type CandleDto struct {
	InsCode        string    `json:"ins_code"`
	Timeframe      string    `json:"timeframe"`
	BucketStartUTC time.Time `json:"bucket_start_utc"`
	Open           float64   `json:"open"`
	High           float64   `json:"high"`
	Low            float64   `json:"low"`
	Close          float64   `json:"close"`
	Volume         int64     `json:"volume"`
	TradeCount     int       `json:"trade_count"`
}

// TickDto represents a single trade tick from trade_ticks.
type TickDto struct {
	InsCode   string    `json:"ins_code"`
	TradeDate string    `json:"trade_date"`
	NTran     int       `json:"n_tran"`
	HEven     int       `json:"h_even"`
	TsUTC     time.Time `json:"ts_utc"`
	Volume    int64     `json:"volume"`
	Price     float64   `json:"price"`
	Canceled  bool      `json:"canceled"`
}
