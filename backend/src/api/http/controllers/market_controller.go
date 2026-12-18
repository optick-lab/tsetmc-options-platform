package controllers

import (
	"errors"
	"net/http"
	"strconv"

	"backend/src/api/http/dto"
	"backend/src/api/http/response"
	"backend/src/database"

	"github.com/gin-gonic/gin"
	"gorm.io/gorm"
)

// MarketController serves quality reports, daily history, candles, and ticks.
type MarketController struct{}

// NewMarketController creates a new MarketController.
func NewMarketController() *MarketController {
	return &MarketController{}
}

// LatestQualityReport handles GET /api/v1/quality/latest
func (ctrl *MarketController) LatestQualityReport(c *gin.Context) {
	db := database.GetDB()
	if db == nil {
		response.Api(c).
			SetStatusCode(http.StatusInternalServerError).
			SetMessage("database connection is not initialized").
			SetErrorCode(50000).
			Send()
		return
	}

	var report dto.DataQualityReportDto
	err := db.WithContext(c.Request.Context()).
		Table("data_quality_reports").
		Order("generated_at DESC, id DESC").
		First(&report).Error

	if err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			response.Api(c).
				SetStatusCode(http.StatusNotFound).
				SetMessage("no data quality report generated yet").
				SetErrorCode(40400).
				Send()
			return
		}
		response.Api(c).
			SetStatusCode(http.StatusInternalServerError).
			SetMessage("failed to load quality report").
			SetErrors([]string{err.Error()}).
			SetErrorCode(50000).
			Send()
		return
	}

	response.Api(c).
		SetStatusCode(http.StatusOK).
		SetMessage("success").
		SetData(report).
		Send()
}

// GetDailyPrices handles GET /api/v1/instruments/:ins_code/daily
func (ctrl *MarketController) GetDailyPrices(c *gin.Context) {
	insCode := c.Param("ins_code")
	limit := 120
	if lStr := c.Query("limit"); lStr != "" {
		if v, err := strconv.Atoi(lStr); err == nil && v >= 1 && v <= 1000 {
			limit = v
		}
	}

	db := database.GetDB()
	if db == nil {
		response.Api(c).SetStatusCode(http.StatusInternalServerError).SetMessage("db not initialized").Send()
		return
	}

	var items []dto.DailyPriceDto
	err := db.WithContext(c.Request.Context()).
		Table("daily_prices").
		Select("ins_code, to_char(trade_date, 'YYYY-MM-DD') as trade_date, p_closing, p_dr_cot_val, price_first, price_min, price_max, price_yesterday, z_tot_tran, q_tot_tran_5j, q_tot_cap").
		Where("ins_code = ?", insCode).
		Order("trade_date DESC").
		Limit(limit).
		Scan(&items).Error

	if err != nil {
		response.Api(c).SetStatusCode(http.StatusInternalServerError).SetMessage(err.Error()).Send()
		return
	}

	response.Api(c).SetStatusCode(http.StatusOK).SetMessage("success").SetData(items).Send()
}

// GetCandles handles GET /api/v1/instruments/:ins_code/candles?timeframe=5m&limit=200
func (ctrl *MarketController) GetCandles(c *gin.Context) {
	insCode := c.Param("ins_code")
	tf := c.DefaultQuery("timeframe", "5m")
	if tf != "1m" && tf != "5m" && tf != "15m" && tf != "1h" {
		response.Api(c).
			SetStatusCode(http.StatusBadRequest).
			SetMessage("timeframe must be one of 1m, 5m, 15m, 1h").
			SetErrorCode(40000).
			Send()
		return
	}

	limit := 200
	if lStr := c.Query("limit"); lStr != "" {
		if v, err := strconv.Atoi(lStr); err == nil && v >= 1 && v <= 2000 {
			limit = v
		}
	}

	db := database.GetDB()
	if db == nil {
		response.Api(c).SetStatusCode(http.StatusInternalServerError).SetMessage("db not initialized").Send()
		return
	}

	var items []dto.CandleDto
	err := db.WithContext(c.Request.Context()).
		Table("candles").
		Where("ins_code = ? AND timeframe = ?", insCode, tf).
		Order("bucket_start_utc DESC").
		Limit(limit).
		Scan(&items).Error

	if err != nil {
		response.Api(c).SetStatusCode(http.StatusInternalServerError).SetMessage(err.Error()).Send()
		return
	}

	// Reverse to chronological ASC for charting
	for i, j := 0, len(items)-1; i < j; i, j = i+1, j-1 {
		items[i], items[j] = items[j], items[i]
	}

	response.Api(c).SetStatusCode(http.StatusOK).SetMessage("success").SetData(items).Send()
}

// GetTicks handles GET /api/v1/instruments/:ins_code/ticks?date=YYYY-MM-DD&limit=500
func (ctrl *MarketController) GetTicks(c *gin.Context) {
	insCode := c.Param("ins_code")
	dateStr := c.Query("date")
	limit := 500
	if lStr := c.Query("limit"); lStr != "" {
		if v, err := strconv.Atoi(lStr); err == nil && v >= 1 && v <= 2000 {
			limit = v
		}
	}

	db := database.GetDB()
	if db == nil {
		response.Api(c).SetStatusCode(http.StatusInternalServerError).SetMessage("db not initialized").Send()
		return
	}

	q := db.WithContext(c.Request.Context()).
		Table("trade_ticks").
		Select("ins_code, to_char(trade_date, 'YYYY-MM-DD') as trade_date, n_tran, h_even, ts_utc, q_tit_tran as volume, p_tran as price, canceled").
		Where("ins_code = ?", insCode)

	if dateStr != "" {
		q = q.Where("trade_date = ?", dateStr)
	}

	var items []dto.TickDto
	err := q.Order("ts_utc DESC, n_tran DESC").Limit(limit).Scan(&items).Error
	if err != nil {
		response.Api(c).SetStatusCode(http.StatusInternalServerError).SetMessage(err.Error()).Send()
		return
	}

	response.Api(c).SetStatusCode(http.StatusOK).SetMessage("success").SetData(items).Send()
}
