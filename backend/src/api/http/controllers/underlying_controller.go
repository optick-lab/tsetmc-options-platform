package controllers

import (
	"errors"
	"net/http"
	"strconv"
	"strings"

	"backend/src/api/http/response"
	"backend/src/providers"
	"backend/src/services"

	"github.com/gin-gonic/gin"
	"gorm.io/gorm"
)

// ParsePaginationParams extracts and validates page and page_size query parameters.
func ParsePaginationParams(pageStr, pageSizeStr string) (int, int, error) {
	page := 1
	pageSize := 20

	if pageStr != "" {
		p, err := strconv.Atoi(pageStr)
		if err != nil || p < 1 {
			return 0, 0, errors.New("page must be an integer greater than or equal to 1")
		}
		page = p
	}

	if pageSizeStr != "" {
		ps, err := strconv.Atoi(pageSizeStr)
		if err != nil || ps < 1 {
			return 0, 0, errors.New("page_size must be an integer greater than or equal to 1")
		}
		if ps > 100 {
			return 0, 0, errors.New("page_size must not exceed 100")
		}
		pageSize = ps
	}

	return page, pageSize, nil
}

// UnderlyingController handles HTTP requests for underlying assets.
type UnderlyingController struct {
	service services.UnderlyingService
}

// NewUnderlyingController creates a new UnderlyingController instance.
func NewUnderlyingController(svc ...services.UnderlyingService) *UnderlyingController {
	var s services.UnderlyingService
	if len(svc) > 0 {
		s = svc[0]
	}
	return &UnderlyingController{service: s}
}

// List handles GET /api/v1/underlyings
func (ctrl *UnderlyingController) List(c *gin.Context) {
	pageStr := c.Query("page")
	pageSizeStr := c.Query("page_size")

	page, pageSize, err := ParsePaginationParams(pageStr, pageSizeStr)
	if err != nil {
		response.Api(c).
			SetStatusCode(http.StatusBadRequest).
			SetMessage(err.Error()).
			SetErrors([]string{err.Error()}).
			SetErrorCode(40000).
			Send()
		return
	}

	svc := ctrl.service
	if svc == nil {
		svc = providers.GetUnderlyingService()
	}

	result, err := svc.GetUnderlyings(c.Request.Context(), page, pageSize)
	if err != nil {
		response.Api(c).
			SetStatusCode(http.StatusInternalServerError).
			SetMessage("failed to retrieve underlying assets").
			SetErrors([]string{err.Error()}).
			SetErrorCode(50000).
			Send()
		return
	}

	response.Api(c).
		SetStatusCode(http.StatusOK).
		SetMessage("success").
		SetPaginatedData(result.Items, result.Page, result.PageSize, result.Total).
		Send()
}

// GetOptions handles GET /api/v1/underlyings/:id/options
func (ctrl *UnderlyingController) GetOptions(c *gin.Context) {
	idStr := c.Param("id")
	id, err := strconv.ParseInt(idStr, 10, 64)
	if err != nil || id < 1 {
		response.Api(c).
			SetStatusCode(http.StatusBadRequest).
			SetMessage("invalid underlying id").
			SetErrors([]string{"id must be a valid positive integer"}).
			SetErrorCode(40000).
			Send()
		return
	}

	optionType := strings.ToLower(strings.TrimSpace(c.Query("type")))
	if optionType != "" && optionType != "call" && optionType != "put" {
		response.Api(c).
			SetStatusCode(http.StatusBadRequest).
			SetMessage("type must be either 'call' or 'put'").
			SetErrors([]string{"invalid option type filter"}).
			SetErrorCode(40000).
			Send()
		return
	}

	status := strings.ToLower(strings.TrimSpace(c.Query("status")))
	if status != "" && status != "active" && status != "expired" {
		response.Api(c).
			SetStatusCode(http.StatusBadRequest).
			SetMessage("status must be either 'active' or 'expired'").
			SetErrors([]string{"invalid status filter"}).
			SetErrorCode(40000).
			Send()
		return
	}

	pageStr := c.Query("page")
	pageSizeStr := c.Query("page_size")
	page, pageSize, err := ParsePaginationParams(pageStr, pageSizeStr)
	if err != nil {
		response.Api(c).
			SetStatusCode(http.StatusBadRequest).
			SetMessage(err.Error()).
			SetErrors([]string{err.Error()}).
			SetErrorCode(40000).
			Send()
		return
	}

	svc := ctrl.service
	if svc == nil {
		svc = providers.GetUnderlyingService()
	}

	result, err := svc.GetUnderlyingOptions(c.Request.Context(), id, optionType, status, page, pageSize)
	if err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			response.Api(c).
				SetStatusCode(http.StatusNotFound).
				SetMessage("underlying asset not found").
				SetErrors([]string{"underlying asset with the given id does not exist"}).
				SetErrorCode(40400).
				Send()
			return
		}

		response.Api(c).
			SetStatusCode(http.StatusInternalServerError).
			SetMessage("failed to retrieve options for underlying asset").
			SetErrors([]string{err.Error()}).
			SetErrorCode(50000).
			Send()
		return
	}

	response.Api(c).
		SetStatusCode(http.StatusOK).
		SetMessage("success").
		SetData(result).
		Send()
}

// SyncExpired handles POST /api/v1/underlyings/:id/sync-expired
func (ctrl *UnderlyingController) SyncExpired(c *gin.Context) {
	idStr := c.Param("id")
	id, err := strconv.ParseInt(idStr, 10, 64)
	if err != nil || id < 1 {
		response.Api(c).
			SetStatusCode(http.StatusBadRequest).
			SetMessage("invalid underlying id").
			SetErrors([]string{"id must be a valid positive integer"}).
			SetErrorCode(40000).
			Send()
		return
	}

	svc := ctrl.service
	if svc == nil {
		svc = providers.GetUnderlyingService()
	}

	n, err := svc.EnsureExpiredContracts(c.Request.Context(), id)
	if err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			response.Api(c).
				SetStatusCode(http.StatusNotFound).
				SetMessage("underlying asset not found").
				SetErrorCode(40400).
				Send()
			return
		}
		response.Api(c).
			SetStatusCode(http.StatusBadGateway).
			SetMessage(err.Error()).
			SetErrors([]string{err.Error()}).
			SetErrorCode(50200).
			Send()
		return
	}

	response.Api(c).
		SetStatusCode(http.StatusOK).
		SetMessage("success").
		SetData(map[string]int{"upserted": n}).
		Send()
}
