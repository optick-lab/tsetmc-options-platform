package dto

// UnderlyingItemDto represents a single underlying asset item in the response.
type UnderlyingItemDto struct {
	ID                  int64    `json:"id"`
	Symbol              string   `json:"symbol"`
	Name                *string  `json:"name,omitempty"`
	InsCode             *string  `json:"ins_code"`
	AssetType           string   `json:"asset_type"`
	ActiveOptionsCount  int64    `json:"active_options_count"`
	ExpiredOptionsCount int64    `json:"expired_options_count"`
	CallsCount          int64    `json:"calls_count"`
	PutsCount           int64    `json:"puts_count"`
	ExpiriesCount       int64    `json:"expiries_count"`
	NearestExpiry       *string  `json:"nearest_expiry"`
	ActiveExpiryDates   []string `json:"active_expiry_dates"`
}

// PaginatedUnderlyingsDto represents the paginated result of underlying assets.
type PaginatedUnderlyingsDto struct {
	Items    []UnderlyingItemDto `json:"items"`
	Page     int                 `json:"page"`
	PageSize int                 `json:"page_size"`
	Total    int64               `json:"total"`
}

// OptionContractDto represents an option contract item in the API response.
type OptionContractDto struct {
	ID           int64   `json:"id"`
	InsCode      string  `json:"ins_code"`
	Symbol       string  `json:"symbol"`
	Name         *string `json:"name,omitempty"`
	UnderlyingID int64   `json:"underlying_id"`
	OptionType   string  `json:"option_type"`
	StrikePrice  float64 `json:"strike_price"`
	BeginDate    *string `json:"begin_date,omitempty"`
	EndDate      string  `json:"end_date"`
	ContractSize int     `json:"contract_size"`
	IsActive     bool    `json:"is_active"`
}

// PaginatedOptionsDto represents the paginated result of options for an underlying.
type PaginatedOptionsDto struct {
	Underlying UnderlyingItemDto   `json:"underlying"`
	Items      []OptionContractDto `json:"items"`
	Page       int                 `json:"page"`
	PageSize   int                 `json:"page_size"`
	Total      int64               `json:"total"`
}
