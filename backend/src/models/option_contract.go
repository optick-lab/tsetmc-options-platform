package models

import "time"

// OptionContract represents an option contract traded on the exchange.
type OptionContract struct {
	ID           int64      `gorm:"primaryKey;autoIncrement" json:"id"`
	InsCode      string     `gorm:"type:text;unique;not null" json:"ins_code"`
	Symbol       string     `gorm:"type:text;not null" json:"symbol"`
	Name         *string    `gorm:"type:text" json:"name,omitempty"`
	UnderlyingID int64      `gorm:"not null;index" json:"underlying_id"`
	OptionType   string     `gorm:"type:text;not null" json:"option_type"`
	StrikePrice  float64    `gorm:"type:numeric;not null" json:"strike_price"`
	BeginDate    *time.Time `gorm:"type:date" json:"begin_date,omitempty"`
	EndDate      time.Time  `gorm:"type:date;not null;index" json:"end_date"`
	ContractSize int        `gorm:"not null;default:1000" json:"contract_size"`
	Isin         *string    `gorm:"type:text" json:"isin,omitempty"`
	IsActive     bool       `gorm:"not null;default:true" json:"is_active"`
	FirstSeenAt  time.Time  `gorm:"not null;default:now()" json:"first_seen_at"`
	LastSeenAt   time.Time  `gorm:"not null;default:now()" json:"last_seen_at"`
	CreatedAt    time.Time  `json:"created_at"`
	UpdatedAt    time.Time  `json:"updated_at"`
}

// TableName overrides the table name for GORM.
func (OptionContract) TableName() string {
	return "option_contracts"
}
