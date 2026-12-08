package repositories

import (
	"context"
	"errors"

	"backend/src/models"

	"gorm.io/gorm"
)

// UnderlyingAssetWithCount embeds UnderlyingAsset with option counts.
type UnderlyingAssetWithCount struct {
	models.UnderlyingAsset
	ActiveOptionsCount  int64 `gorm:"column:active_options_count"`
	ExpiredOptionsCount int64 `gorm:"column:expired_options_count"`
}

// UnderlyingRepository defines database operations for underlying assets and option contracts.
type UnderlyingRepository interface {
	GetPaginated(ctx context.Context, offset int, limit int) ([]UnderlyingAssetWithCount, int64, error)
	GetByID(ctx context.Context, id int64) (*UnderlyingAssetWithCount, error)
	GetOptionsByUnderlyingID(ctx context.Context, underlyingID int64, optionType string, status string, offset int, limit int) ([]models.OptionContract, int64, error)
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
		Select(`ua.id, ua.symbol, ua.name, ua.ins_code, ua.asset_type, ua.created_at, ua.updated_at,
			(SELECT COUNT(*) FROM option_contracts oc WHERE oc.underlying_id = ua.id AND oc.is_active = true) AS active_options_count,
			(SELECT COUNT(*) FROM option_contracts oc WHERE oc.underlying_id = ua.id AND oc.is_active = false) AS expired_options_count`).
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
		Select(`ua.id, ua.symbol, ua.name, ua.ins_code, ua.asset_type, ua.created_at, ua.updated_at,
			(SELECT COUNT(*) FROM option_contracts oc WHERE oc.underlying_id = ua.id AND oc.is_active = true) AS active_options_count,
			(SELECT COUNT(*) FROM option_contracts oc WHERE oc.underlying_id = ua.id AND oc.is_active = false) AS expired_options_count`).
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
