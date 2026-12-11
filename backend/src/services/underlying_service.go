package services

import (
	"context"
	"strings"
	"time"

	"backend/src/api/http/dto"
	"backend/src/repositories"
)

// UnderlyingService defines business logic for underlying assets and option contracts.
type UnderlyingService interface {
	GetUnderlyings(ctx context.Context, page, pageSize int) (*dto.PaginatedUnderlyingsDto, error)
	GetUnderlyingOptions(ctx context.Context, underlyingID int64, optionType string, status string, page, pageSize int) (*dto.PaginatedOptionsDto, error)
	EnsureExpiredContracts(ctx context.Context, underlyingID int64) (int, error)
}

type underlyingService struct {
	repo repositories.UnderlyingRepository
}

// NewUnderlyingService creates a new UnderlyingService instance.
func NewUnderlyingService(repo repositories.UnderlyingRepository) UnderlyingService {
	return &underlyingService{repo: repo}
}

// GetUnderlyings computes offset and retrieves paginated underlying assets with active option counts.
func (s *underlyingService) GetUnderlyings(ctx context.Context, page, pageSize int) (*dto.PaginatedUnderlyingsDto, error) {
	offset := (page - 1) * pageSize
	assets, total, err := s.repo.GetPaginated(ctx, offset, pageSize)
	if err != nil {
		return nil, err
	}

	items := make([]dto.UnderlyingItemDto, len(assets))
	for i, a := range assets {
		items[i] = mapUnderlyingItem(a)
	}

	return &dto.PaginatedUnderlyingsDto{
		Items:    items,
		Page:     page,
		PageSize: pageSize,
		Total:    total,
	}, nil
}

// GetUnderlyingOptions retrieves paginated options for a specific underlying asset.
func (s *underlyingService) GetUnderlyingOptions(ctx context.Context, underlyingID int64, optionType string, status string, page, pageSize int) (*dto.PaginatedOptionsDto, error) {
	underlying, err := s.repo.GetByID(ctx, underlyingID)
	if err != nil {
		return nil, err
	}

	offset := (page - 1) * pageSize
	contracts, total, err := s.repo.GetOptionsByUnderlyingID(ctx, underlyingID, optionType, status, offset, pageSize)
	if err != nil {
		return nil, err
	}

	items := make([]dto.OptionContractDto, len(contracts))
	for i, c := range contracts {
		var beginStr *string
		if c.BeginDate != nil {
			b := c.BeginDate.Format("2006-01-02")
			beginStr = &b
		}
		items[i] = dto.OptionContractDto{
			ID:           c.ID,
			InsCode:      c.InsCode,
			Symbol:       c.Symbol,
			Name:         c.Name,
			UnderlyingID: c.UnderlyingID,
			OptionType:   c.OptionType,
			StrikePrice:  c.StrikePrice,
			BeginDate:    beginStr,
			EndDate:      c.EndDate.Format("2006-01-02"),
			ContractSize: c.ContractSize,
			IsActive:     c.IsActive,
		}
	}

	return &dto.PaginatedOptionsDto{
		Underlying: mapUnderlyingItem(*underlying),
		Items:      items,
		Page:       page,
		PageSize:   pageSize,
		Total:      total,
	}, nil
}

func mapUnderlyingItem(a repositories.UnderlyingAssetWithCount) dto.UnderlyingItemDto {
	return dto.UnderlyingItemDto{
		ID:                  a.ID,
		Symbol:              a.Symbol,
		Name:                a.Name,
		InsCode:             a.InsCode,
		AssetType:           a.AssetType,
		ActiveOptionsCount:  a.ActiveOptionsCount,
		ExpiredOptionsCount: a.ExpiredOptionsCount,
		CallsCount:          a.CallsCount,
		PutsCount:           a.PutsCount,
		ExpiriesCount:       a.ExpiriesCount,
		NearestExpiry:       formatDatePtr(a.NearestExpiry),
		ActiveExpiryDates:   splitCSVDates(a.ActiveExpiryDatesCSV),
	}
}

func formatDatePtr(t *time.Time) *string {
	if t == nil || t.IsZero() {
		return nil
	}
	formatted := t.Format("2006-01-02")
	return &formatted
}

func splitCSVDates(raw string) []string {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return []string{}
	}
	out := make([]string, 0)
	for _, part := range strings.Split(raw, ",") {
		part = strings.TrimSpace(part)
		if part == "" {
			continue
		}
		if len(part) >= 10 {
			part = part[:10]
		}
		out = append(out, part)
	}
	return out
}
