package repositories

import (
	"context"
	"errors"
	"time"

	"backend/src/models"

	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

const liveContractFilter = `oc.is_active = true AND oc.end_date >= CURRENT_DATE`

// UnderlyingAssetWithCount embeds UnderlyingAsset with option counts.
type UnderlyingAssetWithCount struct {
	models.UnderlyingAsset
	ActiveOptionsCount   int64      `gorm:"column:active_options_count"`
	ExpiredOptionsCount  int64      `gorm:"column:expired_options_count"`
	CallsCount           int64      `gorm:"column:calls_count"`
	PutsCount            int64      `gorm:"column:puts_count"`
	ExpiriesCount        int64      `gorm:"column:expiries_count"`
	NearestExpiry        *time.Time `gorm:"column:nearest_expiry"`
	ActiveExpiryDatesCSV string     `gorm:"column:active_expiry_dates"`
}

// UnderlyingRepository defines database operations for underlying assets and option contracts.
type UnderlyingRepository interface {
	GetPaginated(ctx context.Context, offset int, limit int) ([]UnderlyingAssetWithCount, int64, error)
	GetByID(ctx context.Context, id int64) (*UnderlyingAssetWithCount, error)
	GetOptionsByUnderlyingID(ctx context.Context, underlyingID int64, optionType string, status string, offset int, limit int) ([]models.OptionContract, int64, error)
	ListOptionPrefixes(ctx context.Context, underlyingID int64) ([]string, error)
	UpsertOption(ctx context.Context, contract *models.OptionContract) error
}

type underlyingRepository struct {
	db *gorm.DB
}

// NewUnderlyingRepository creates a new UnderlyingRepository instance.
func NewUnderlyingRepository(db *gorm.DB) UnderlyingRepository {
	return &underlyingRepository{db: db}
}

// GetPaginated retrieves underlying assets ordered by symbol ASC with active option count and total count.
func (r *underlyingRepository) GetPaginated(ctx context.Context, offset int, limit int) ([]UnderlyingAssetWithCount, int64, error) {
	if r.db == nil {
		return nil, 0, errors.New("database connection is not initialized")
	}

	var items []UnderlyingAssetWithCount
	var total int64

	countQuery := r.db.WithContext(ctx).Model(&models.UnderlyingAsset{})
	if err := countQuery.Count(&total).Error; err != nil {
		return nil, 0, err
	}

	query := r.db.WithContext(ctx).Table("underlying_assets ua").
		Select(underlyingSelectColumns()).
		Order("ua.symbol ASC").
		Offset(offset).
		Limit(limit)

	if err := query.Scan(&items).Error; err != nil {
		return nil, 0, err
	}

	return items, total, nil
}

// GetByID retrieves a single underlying asset with active options count by ID.
func (r *underlyingRepository) GetByID(ctx context.Context, id int64) (*UnderlyingAssetWithCount, error) {
	if r.db == nil {
		return nil, errors.New("database connection is not initialized")
	}

	var item UnderlyingAssetWithCount
	err := r.db.WithContext(ctx).Table("underlying_assets ua").
		Select(underlyingSelectColumns()).
		Where("ua.id = ?", id).
		First(&item).Error

	if err != nil {
		return nil, err
	}
	return &item, nil
}

// GetOptionsByUnderlyingID retrieves paginated option contracts for an underlying asset, optionally filtered by type.
func (r *underlyingRepository) GetOptionsByUnderlyingID(ctx context.Context, underlyingID int64, optionType string, status string, offset int, limit int) ([]models.OptionContract, int64, error) {
	if r.db == nil {
		return nil, 0, errors.New("database connection is not initialized")
	}

	var items []models.OptionContract
	var total int64

	db := r.db.WithContext(ctx).Model(&models.OptionContract{}).Where("underlying_id = ?", underlyingID)
	if optionType != "" {
		db = db.Where("option_type = ?", optionType)
	}
	switch status {
	case "active":
		db = db.Where("is_active = ?", true)
	case "expired":
		db = db.Where("is_active = ?", false)
	}

	if err := db.Count(&total).Error; err != nil {
		return nil, 0, err
	}

	if err := db.Order("is_active DESC, end_date DESC, strike_price ASC, symbol ASC").Offset(offset).Limit(limit).Find(&items).Error; err != nil {
		return nil, 0, err
	}

	return items, total, nil
}

func (r *underlyingRepository) ListOptionPrefixes(ctx context.Context, underlyingID int64) ([]string, error) {
	if r.db == nil {
		return nil, errors.New("database connection is not initialized")
	}
	var prefixes []string
	err := r.db.WithContext(ctx).
		Raw(`SELECT DISTINCT regexp_replace(symbol, '[0-9]+$', '')
			FROM option_contracts
			WHERE underlying_id = ? AND symbol ~ '^[ضط]'`, underlyingID).
		Scan(&prefixes).Error
	return prefixes, err
}

func (r *underlyingRepository) UpsertOption(ctx context.Context, contract *models.OptionContract) error {
	if r.db == nil {
		return errors.New("database connection is not initialized")
	}
	return r.db.WithContext(ctx).
		Select(
			"ins_code", "symbol", "name", "underlying_id", "option_type",
			"strike_price", "end_date", "contract_size", "is_active",
			"first_seen_at", "last_seen_at", "updated_at",
		).
		Clauses(clause.OnConflict{
			Columns: []clause.Column{{Name: "ins_code"}},
			DoUpdates: clause.AssignmentColumns([]string{
				"symbol", "name", "option_type", "strike_price", "end_date", "is_active", "last_seen_at", "updated_at",
			}),
		}).
		Create(contract).Error
}

func underlyingSelectColumns() string {
	return `ua.id, ua.symbol, ua.name, ua.ins_code, ua.asset_type, ua.created_at, ua.updated_at,
		(SELECT COUNT(*) FROM option_contracts oc WHERE oc.underlying_id = ua.id AND oc.is_active = true) AS active_options_count,
		(SELECT COUNT(*) FROM option_contracts oc WHERE oc.underlying_id = ua.id AND oc.is_active = false) AS expired_options_count,
		(SELECT COUNT(*) FROM option_contracts oc WHERE oc.underlying_id = ua.id AND ` + liveContractFilter + ` AND oc.option_type = 'call') AS calls_count,
		(SELECT COUNT(*) FROM option_contracts oc WHERE oc.underlying_id = ua.id AND ` + liveContractFilter + ` AND oc.option_type = 'put') AS puts_count,
		(SELECT COUNT(DISTINCT oc.end_date) FROM option_contracts oc WHERE oc.underlying_id = ua.id AND ` + liveContractFilter + `) AS expiries_count,
		(SELECT MIN(oc.end_date) FROM option_contracts oc WHERE oc.underlying_id = ua.id AND ` + liveContractFilter + `) AS nearest_expiry,
		(SELECT COALESCE(string_agg(DISTINCT oc.end_date::text, ','), '') FROM option_contracts oc WHERE oc.underlying_id = ua.id AND ` + liveContractFilter + `) AS active_expiry_dates`
}
