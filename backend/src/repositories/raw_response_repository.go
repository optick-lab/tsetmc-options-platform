package repositories

import (
	"context"
	"errors"

	"backend/src/api/http/dto"
	"backend/src/models"

	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

// RawResponseRepository defines database operations for raw responses.
type RawResponseRepository interface {
	GetAll(ctx context.Context, insCode string) ([]dto.RawResponseListItemDto, error)
	GetByID(ctx context.Context, id int64) (*models.RawResponse, error)
	Create(ctx context.Context, record *models.RawResponse) error
	HasNonEmptyTrades(ctx context.Context, insCode string) (bool, error)
}

type rawResponseRepository struct {
	db *gorm.DB
}

// NewRawResponseRepository creates a new RawResponseRepository instance.
func NewRawResponseRepository(db *gorm.DB) RawResponseRepository {
	return &rawResponseRepository{db: db}
}

// GetAll retrieves all raw responses without the body, ordered by trade_date DESC, fetched_at DESC.
func (r *rawResponseRepository) GetAll(ctx context.Context, insCode string) ([]dto.RawResponseListItemDto, error) {
	if r.db == nil {
		return nil, errors.New("database connection is not initialized")
	}

	query := r.db.WithContext(ctx).
		Table("raw_responses rr").
		Select("rr.id, rr.endpoint, rr.ins_code, COALESCE(oc.symbol, ua.symbol) as symbol, COALESCE(oc.name, ua.name) as name, rr.http_status, rr.is_blocked, rr.fetched_at, LENGTH(rr.body) as body_size, COALESCE(SUBSTRING(rr.endpoint FROM '/GetTradeHistory/[^/]+/([0-9]{8})'), SUBSTRING(rr.url FROM '/GetTradeHistory/[^/]+/([0-9]{8})')) as trade_date").
		Joins("LEFT JOIN option_contracts oc ON oc.ins_code = rr.ins_code").
		Joins("LEFT JOIN underlying_assets ua ON ua.ins_code = rr.ins_code").
		Where("rr.endpoint LIKE ?", "%GetTradeHistory%")

	if insCode != "" {
		query = query.Where("rr.ins_code = ?", insCode)
	}

	var items []dto.RawResponseListItemDto
	err := query.
		Order("trade_date DESC NULLS LAST, rr.fetched_at DESC, rr.id DESC").
		Scan(&items).Error
	if err != nil {
		return nil, err
	}

	return items, nil
}

// GetByID retrieves a single raw response by primary key ID (including body).
func (r *rawResponseRepository) GetByID(ctx context.Context, id int64) (*models.RawResponse, error) {
	if r.db == nil {
		return nil, errors.New("database connection is not initialized")
	}

	var record models.RawResponse
	err := r.db.WithContext(ctx).First(&record, id).Error
	if err != nil {
		return nil, err
	}

	return &record, nil
}

func (r *rawResponseRepository) Create(ctx context.Context, record *models.RawResponse) error {
	if r.db == nil {
		return errors.New("database connection is not initialized")
	}
	return r.db.WithContext(ctx).
		Clauses(clause.OnConflict{
			Columns:   []clause.Column{{Name: "url"}, {Name: "body_sha256"}},
			DoNothing: true,
		}).
		Create(record).Error
}

func (r *rawResponseRepository) HasNonEmptyTrades(ctx context.Context, insCode string) (bool, error) {
	if r.db == nil {
		return false, errors.New("database connection is not initialized")
	}
	var count int64
	err := r.db.WithContext(ctx).
		Table("raw_responses").
		Where("ins_code = ?", insCode).
		Where("endpoint LIKE ?", "%GetTradeHistory%").
		Where("http_status = 200").
		Where("body LIKE ?", "%nTran%").
		Count(&count).Error
	return count > 0, err
}
