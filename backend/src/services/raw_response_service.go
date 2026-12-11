package services

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"time"

	"backend/src/api/http/dto"
	"backend/src/models"
	"backend/src/pkg/tsetmc"
	"backend/src/repositories"

	"gorm.io/gorm"
)

var (
	// ErrRawResponseNotFound indicates that the requested raw response ID does not exist.
	ErrRawResponseNotFound = errors.New("raw response not found")

	// ErrNotGetTradeHistory indicates that the raw response endpoint is not a GetTradeHistory endpoint.
	ErrNotGetTradeHistory = errors.New("endpoint is not GetTradeHistory")

	ErrNoTradingDay = errors.New("no trading day found for this instrument")
)

type dailyListPayload struct {
	ClosingPriceDaily []struct {
		DEven    int     `json:"dEven"`
		ZTotTran float64 `json:"zTotTran"`
	} `json:"closingPriceDaily"`
}

// RawResponseService defines business logic for stored raw responses.
type RawResponseService interface {
	GetRawResponses(ctx context.Context, insCode string) ([]dto.RawResponseListItemDto, error)
	GetTradesByRawResponseID(ctx context.Context, id int64) (*dto.TradesResponseDto, error)
	EnsureLatestTrades(ctx context.Context, insCode string) ([]dto.RawResponseListItemDto, error)
}

type rawResponseService struct {
	repo repositories.RawResponseRepository
}

// NewRawResponseService creates a new RawResponseService instance.
func NewRawResponseService(repo repositories.RawResponseRepository) RawResponseService {
	return &rawResponseService{repo: repo}
}

// GetRawResponses returns the list of archived responses without the body.
func (s *rawResponseService) GetRawResponses(ctx context.Context, insCode string) ([]dto.RawResponseListItemDto, error) {
	items, err := s.repo.GetAll(ctx, insCode)
	if err != nil {
		return nil, err
	}
	if items == nil {
		items = []dto.RawResponseListItemDto{}
	}
	return items, nil
}

// GetTradesByRawResponseID validates the endpoint and parses trades from the response body.
func (s *rawResponseService) GetTradesByRawResponseID(ctx context.Context, id int64) (*dto.TradesResponseDto, error) {
	record, err := s.repo.GetByID(ctx, id)
	if err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return nil, ErrRawResponseNotFound
		}
		return nil, err
	}

	if !strings.Contains(record.Endpoint, "GetTradeHistory") {
		return nil, ErrNotGetTradeHistory
	}

	return ParseTradeHistoryJSON([]byte(record.Body))
}

func (s *rawResponseService) EnsureLatestTrades(ctx context.Context, insCode string) ([]dto.RawResponseListItemDto, error) {
	insCode = strings.TrimSpace(insCode)
	if insCode == "" {
		return nil, errors.New("ins_code is required")
	}

	hasTrades, err := s.repo.HasNonEmptyTrades(ctx, insCode)
	if err != nil {
		return nil, err
	}
	if hasTrades {
		return s.GetRawResponses(ctx, insCode)
	}

	dailyPath := fmt.Sprintf("/ClosingPrice/GetClosingPriceDailyList/%s/0", insCode)
	dailyRes, err := tsetmc.Fetch(ctx, dailyPath)
	if err != nil {
		return nil, err
	}
	if err := s.persist(ctx, dailyPath, dailyRes, insCode); err != nil {
		return nil, err
	}

	dates := tradedDates(dailyRes.Body, 3)
	if len(dates) == 0 {
		return nil, ErrNoTradingDay
	}

	for _, tradeDate := range dates {
		histPath := fmt.Sprintf("/Trade/GetTradeHistory/%s/%s/false", insCode, tradeDate)
		histRes, err := tsetmc.Fetch(ctx, histPath)
		if err != nil {
			return nil, err
		}
		if err := s.persist(ctx, histPath, histRes, insCode); err != nil {
			return nil, err
		}
		if strings.Contains(string(histRes.Body), "nTran") {
			break
		}
	}

	return s.GetRawResponses(ctx, insCode)
}

func (s *rawResponseService) persist(ctx context.Context, endpoint string, res *tsetmc.Result, insCode string) error {
	sum := sha256.Sum256(res.Body)
	contentType := res.ContentType
	record := &models.RawResponse{
		Endpoint:    endpoint,
		URL:         res.URL,
		InsCode:     &insCode,
		FetchedAt:   time.Now().UTC(),
		HttpStatus:  res.Status,
		ContentType: &contentType,
		Body:        string(res.Body),
		BodySha256:  hex.EncodeToString(sum[:]),
		IsBlocked:   res.Blocked,
	}
	return s.repo.Create(ctx, record)
}

func tradedDates(body []byte, limit int) []string {
	var payload dailyListPayload
	if err := json.Unmarshal(body, &payload); err != nil {
		return nil
	}
	dates := make([]string, 0, limit)
	for _, row := range payload.ClosingPriceDaily {
		if row.ZTotTran > 0 && row.DEven > 0 {
			dates = append(dates, fmt.Sprintf("%08d", row.DEven))
			if len(dates) >= limit {
				break
			}
		}
	}
	return dates
}
