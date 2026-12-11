package controllers_test

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"

	"backend/src/api/http/controllers"
	"backend/src/api/http/dto"
	"backend/src/api/routes"
	"backend/src/providers"

	"github.com/gin-gonic/gin"
	"gorm.io/gorm"
)

// Unit tests for ParsePaginationParams
func TestParsePaginationParams(t *testing.T) {
	tests := []struct {
		name         string
		pageStr      string
		pageSizeStr  string
		expectedPage int
		expectedSize int
		expectErr    bool
	}{
		{
			name:         "Default values when empty",
			pageStr:      "",
			pageSizeStr:  "",
			expectedPage: 1,
			expectedSize: 20,
			expectErr:    false,
		},
		{
			name:         "Valid custom page and page_size",
			pageStr:      "2",
			pageSizeStr:  "10",
			expectedPage: 2,
			expectedSize: 10,
			expectErr:    false,
		},
		{
			name:         "Valid boundary max page_size of 100",
			pageStr:      "5",
			pageSizeStr:  "100",
			expectedPage: 5,
			expectedSize: 100,
			expectErr:    false,
		},
		{
			name:        "Invalid page zero",
			pageStr:     "0",
			pageSizeStr: "20",
			expectErr:   true,
		},
		{
			name:        "Invalid negative page",
			pageStr:     "-1",
			pageSizeStr: "20",
			expectErr:   true,
		},
		{
			name:        "Invalid non-integer page",
			pageStr:     "abc",
			pageSizeStr: "20",
			expectErr:   true,
		},
		{
			name:        "Invalid page_size zero",
			pageStr:     "1",
			pageSizeStr: "0",
			expectErr:   true,
		},
		{
			name:        "Invalid negative page_size",
			pageStr:     "1",
			pageSizeStr: "-10",
			expectErr:   true,
		},
		{
			name:        "Invalid page_size exceeding 100",
			pageStr:     "1",
			pageSizeStr: "101",
			expectErr:   true,
		},
		{
			name:        "Invalid non-integer page_size",
			pageStr:     "1",
			pageSizeStr: "xyz",
			expectErr:   true,
		},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			p, ps, err := controllers.ParsePaginationParams(tc.pageStr, tc.pageSizeStr)
			if tc.expectErr {
				if err == nil {
					t.Fatalf("Expected error for inputs page=%q, page_size=%q, got nil", tc.pageStr, tc.pageSizeStr)
				}
			} else {
				if err != nil {
					t.Fatalf("Unexpected error: %v", err)
				}
				if p != tc.expectedPage {
					t.Errorf("Expected page %d, got %d", tc.expectedPage, p)
				}
				if ps != tc.expectedSize {
					t.Errorf("Expected page_size %d, got %d", tc.expectedSize, ps)
				}
			}
		})
	}
}

// MockUnderlyingService simulates business logic responses.
type mockUnderlyingService struct {
	getUnderlyingsFn       func(ctx context.Context, page, pageSize int) (*dto.PaginatedUnderlyingsDto, error)
	getUnderlyingOptionsFn func(ctx context.Context, underlyingID int64, optionType string, status string, page, pageSize int) (*dto.PaginatedOptionsDto, error)
}

func (m *mockUnderlyingService) GetUnderlyings(ctx context.Context, page, pageSize int) (*dto.PaginatedUnderlyingsDto, error) {
	if m.getUnderlyingsFn != nil {
		return m.getUnderlyingsFn(ctx, page, pageSize)
	}
	return nil, errors.New("not implemented")
}

func (m *mockUnderlyingService) GetUnderlyingOptions(ctx context.Context, underlyingID int64, optionType string, status string, page, pageSize int) (*dto.PaginatedOptionsDto, error) {
	if m.getUnderlyingOptionsFn != nil {
		return m.getUnderlyingOptionsFn(ctx, underlyingID, optionType, status, page, pageSize)
	}
	return nil, errors.New("not implemented")
}

func (m *mockUnderlyingService) EnsureExpiredContracts(ctx context.Context, underlyingID int64) (int, error) {
	return 0, nil
}

type paginatedEnvelopeResponse struct {
	IsSuccessful bool                        `json:"is_successful"`
	RequestUUID  string                      `json:"request_uuid"`
	StatusCode   int                         `json:"status_code"`
	Message      string                      `json:"message"`
	Data         dto.PaginatedUnderlyingsDto `json:"data"`
	Errors       []string                    `json:"errors"`
	ErrorCode    int                         `json:"error_code"`
}

type optionsEnvelopeResponse struct {
	IsSuccessful bool                    `json:"is_successful"`
	RequestUUID  string                  `json:"request_uuid"`
	StatusCode   int                     `json:"status_code"`
	Message      string                  `json:"message"`
	Data         dto.PaginatedOptionsDto `json:"data"`
	Errors       []string                `json:"errors"`
	ErrorCode    int                     `json:"error_code"`
}

func TestUnderlyingController_List_Success(t *testing.T) {
	gin.SetMode(gin.TestMode)

	mockSvc := &mockUnderlyingService{
		getUnderlyingsFn: func(ctx context.Context, page, pageSize int) (*dto.PaginatedUnderlyingsDto, error) {
			items := make([]dto.UnderlyingItemDto, pageSize)
			for i := 0; i < pageSize; i++ {
				items[i] = dto.UnderlyingItemDto{
					ID:                 int64(i + 1),
					Symbol:             "خودرو",
					InsCode:            nil,
					AssetType:          "stock",
					ActiveOptionsCount: 39,
				}
			}
			return &dto.PaginatedUnderlyingsDto{
				Items:    items,
				Page:     page,
				PageSize: pageSize,
				Total:    25,
			}, nil
		},
	}

	providers.SetUnderlyingService(mockSvc)

	router := gin.New()
	routes.RegisterRoutes(router)

	req, err := http.NewRequest(http.MethodGet, "/api/v1/underlyings?page=1&page_size=10", nil)
	if err != nil {
		t.Fatalf("Failed to create request: %v", err)
	}

	w := httptest.NewRecorder()
	router.ServeHTTP(w, req)

	if w.Code != http.StatusOK {
		t.Fatalf("Expected status 200, got %d: %s", w.Code, w.Body.String())
	}

	var res paginatedEnvelopeResponse
	if err := json.Unmarshal(w.Body.Bytes(), &res); err != nil {
		t.Fatalf("Failed to parse response: %v", err)
	}

	if !res.IsSuccessful {
		t.Errorf("Expected is_successful=true, got false")
	}

	if len(res.Data.Items) != 10 {
		t.Errorf("Expected 10 items in data.items, got %d", len(res.Data.Items))
	}
	if res.Data.Total != 25 {
		t.Errorf("Expected data.total=25, got %d", res.Data.Total)
	}
	if res.Data.Items[0].ActiveOptionsCount != 39 {
		t.Errorf("Expected active_options_count=39, got %d", res.Data.Items[0].ActiveOptionsCount)
	}
}

func TestUnderlyingController_GetOptions_Success(t *testing.T) {
	gin.SetMode(gin.TestMode)

	mockSvc := &mockUnderlyingService{
		getUnderlyingOptionsFn: func(ctx context.Context, underlyingID int64, optionType string, status string, page, pageSize int) (*dto.PaginatedOptionsDto, error) {
			inscode := "65883838195688438"
			name := "ایران خودرو"
			return &dto.PaginatedOptionsDto{
				Underlying: dto.UnderlyingItemDto{
					ID:                 underlyingID,
					Symbol:             "خودرو",
					Name:               &name,
					InsCode:            &inscode,
					AssetType:          "stock",
					ActiveOptionsCount: 2,
				},
				Items: []dto.OptionContractDto{
					{
						ID:           1,
						InsCode:      "4526677786911636",
						Symbol:       "ضخود1169",
						UnderlyingID: underlyingID,
						OptionType:   "call",
						StrikePrice:  900.0,
						EndDate:      "2027-01-27",
						ContractSize: 1000,
						IsActive:     true,
					},
					{
						ID:           2,
						InsCode:      "2221988549184901",
						Symbol:       "طخود1169",
						UnderlyingID: underlyingID,
						OptionType:   "put",
						StrikePrice:  900.0,
						EndDate:      "2027-01-27",
						ContractSize: 1000,
						IsActive:     true,
					},
				},
				Page:     page,
				PageSize: pageSize,
				Total:    2,
			}, nil
		},
	}

	providers.SetUnderlyingService(mockSvc)

	router := gin.New()
	routes.RegisterRoutes(router)

	req, err := http.NewRequest(http.MethodGet, "/api/v1/underlyings/11/options?type=call&page=1&page_size=20", nil)
	if err != nil {
		t.Fatalf("Failed to create request: %v", err)
	}

	w := httptest.NewRecorder()
	router.ServeHTTP(w, req)

	if w.Code != http.StatusOK {
		t.Fatalf("Expected status 200, got %d: %s", w.Code, w.Body.String())
	}

	var res optionsEnvelopeResponse
	if err := json.Unmarshal(w.Body.Bytes(), &res); err != nil {
		t.Fatalf("Failed to parse response: %v", err)
	}

	if !res.IsSuccessful {
		t.Errorf("Expected is_successful=true, got false")
	}
	if res.Data.Underlying.ID != 11 {
		t.Errorf("Expected underlying.id=11, got %d", res.Data.Underlying.ID)
	}
	if len(res.Data.Items) != 2 {
		t.Errorf("Expected 2 option items, got %d", len(res.Data.Items))
	}
}

func TestUnderlyingController_GetOptions_NotFound_404(t *testing.T) {
	gin.SetMode(gin.TestMode)

	mockSvc := &mockUnderlyingService{
		getUnderlyingOptionsFn: func(ctx context.Context, underlyingID int64, optionType string, status string, page, pageSize int) (*dto.PaginatedOptionsDto, error) {
			return nil, gorm.ErrRecordNotFound
		},
	}

	providers.SetUnderlyingService(mockSvc)

	router := gin.New()
	routes.RegisterRoutes(router)

	req, _ := http.NewRequest(http.MethodGet, "/api/v1/underlyings/999/options", nil)
	w := httptest.NewRecorder()
	router.ServeHTTP(w, req)

	if w.Code != http.StatusNotFound {
		t.Fatalf("Expected status 404, got %d", w.Code)
	}
}

func TestUnderlyingController_GetOptions_InvalidType_400(t *testing.T) {
	gin.SetMode(gin.TestMode)

	router := gin.New()
	routes.RegisterRoutes(router)

	req, _ := http.NewRequest(http.MethodGet, "/api/v1/underlyings/11/options?type=invalid", nil)
	w := httptest.NewRecorder()
	router.ServeHTTP(w, req)

	if w.Code != http.StatusBadRequest {
		t.Fatalf("Expected status 400 for invalid type, got %d", w.Code)
	}
}
