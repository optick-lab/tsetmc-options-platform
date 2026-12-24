package dto

// IVSmilePointDto represents a single option contract point on the IV smile curve.
type IVSmilePointDto struct {
	OptionInsCode string  `json:"option_ins_code"`
	OptionSymbol  string  `json:"option_symbol"`
	OptionType    string  `json:"option_type"`
	ExpiryDate    string  `json:"expiry_date"`
	DaysToExpiry  int     `json:"days_to_expiry"`
	SpotPrice     float64 `json:"spot_price"`
	StrikePrice   float64 `json:"strike_price"`
	OptionPrice   float64 `json:"option_price"`
	Moneyness     float64 `json:"moneyness"`
	IVAnnual      float64 `json:"iv_annual"`
}

// IVSmileResponseDto wraps the IV smile points across multiple expiries for a date.
type IVSmileResponseDto struct {
	UnderlyingID int64             `json:"underlying_id"`
	Symbol       string            `json:"symbol"`
	TradeDate    string            `json:"trade_date"`
	SpotPrice    float64           `json:"spot_price"`
	Expiries     []string          `json:"expiries"`
	Points       []IVSmilePointDto `json:"points"`
}

// IVvsRVPointDto represents one trading day comparing mean market IV vs realized forward RV.
type IVvsRVPointDto struct {
	TradeDate   string  `json:"trade_date"`
	MeanIV      float64 `json:"mean_iv"`
	MeanRV      float64 `json:"mean_rv"`
	SampleCount int     `json:"sample_count"`
}

// IVvsRVSummaryDto holds aggregate forecast accuracy metrics (IV vs forward RV).
type IVvsRVSummaryDto struct {
	SampleDays  int     `json:"sample_days"`
	MeanIV      float64 `json:"mean_iv"`
	MeanRV      float64 `json:"mean_rv"`
	Bias        float64 `json:"bias"`
	MAE         float64 `json:"mae"`
	RMSE        float64 `json:"rmse"`
	Correlation float64 `json:"correlation"`
}

// IVvsRVResponseDto wraps the time series and accuracy summary for IV vs RV.
type IVvsRVResponseDto struct {
	UnderlyingID int64            `json:"underlying_id"`
	Symbol       string           `json:"symbol"`
	Summary      IVvsRVSummaryDto `json:"summary"`
	Series       []IVvsRVPointDto `json:"series"`
}
