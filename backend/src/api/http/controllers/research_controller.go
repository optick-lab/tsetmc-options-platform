package controllers

import (
	"math"
	"net/http"
	"sort"
	"strconv"

	"backend/src/api/http/dto"
	"backend/src/api/http/response"
	"backend/src/database"

	"github.com/gin-gonic/gin"
)

// ResearchController serves Phase 2 Implied Volatility Smile and IV vs Realized Volatility endpoints.
type ResearchController struct{}

// NewResearchController creates a new ResearchController.
func NewResearchController() *ResearchController {
	return &ResearchController{}
}

// GetIVSmile handles GET /api/v1/research/iv-smile?underlying_id=11&date=YYYY-MM-DD
func (ctrl *ResearchController) GetIVSmile(c *gin.Context) {
	uaIDStr := c.DefaultQuery("underlying_id", "11")
	uaID, err := strconv.ParseInt(uaIDStr, 10, 64)
	if err != nil || uaID < 1 {
		response.Api(c).SetStatusCode(http.StatusBadRequest).SetMessage("invalid underlying_id").SetErrorCode(40000).Send()
		return
	}

	db := database.GetDB()
	if db == nil {
		response.Api(c).SetStatusCode(http.StatusInternalServerError).SetMessage("db not initialized").Send()
		return
	}

	var symbol string
	if err := db.WithContext(c.Request.Context()).
		Table("underlying_assets").
		Select("symbol").
		Where("id = ?", uaID).
		Scan(&symbol).Error; err != nil || symbol == "" {
		response.Api(c).SetStatusCode(http.StatusNotFound).SetMessage("underlying not found").SetErrorCode(40400).Send()
		return
	}

	tradeDate := c.Query("date")
	if tradeDate == "" {
		// Pick the most recent date with at least 4 IV points for a rich smile
		db.WithContext(c.Request.Context()).
			Table("iv_snapshots").
			Select("to_char(trade_date, 'YYYY-MM-DD')").
			Where("underlying_id = ?", uaID).
			Group("trade_date").
			Having("COUNT(*) >= 4").
			Order("trade_date DESC").
			Limit(1).
			Scan(&tradeDate)

		if tradeDate == "" {
			db.WithContext(c.Request.Context()).
				Table("iv_snapshots").
				Select("to_char(trade_date, 'YYYY-MM-DD')").
				Where("underlying_id = ?", uaID).
				Order("trade_date DESC").
				Limit(1).
				Scan(&tradeDate)
		}
	}

	if tradeDate == "" {
		response.Api(c).SetStatusCode(http.StatusOK).SetMessage("success").SetData(dto.IVSmileResponseDto{
			UnderlyingID: uaID,
			Symbol:       symbol,
			Expiries:     []string{},
			Points:       []dto.IVSmilePointDto{},
		}).Send()
		return
	}

	var points []dto.IVSmilePointDto
	err = db.WithContext(c.Request.Context()).
		Table("iv_snapshots").
		Select("option_ins_code, option_symbol, option_type, to_char(expiry_date, 'YYYY-MM-DD') as expiry_date, days_to_expiry, spot_price, strike_price, option_price, moneyness, iv_annual").
		Where("underlying_id = ? AND trade_date = ? AND iv_annual <= 3.0", uaID, tradeDate).
		Order("expiry_date ASC, strike_price ASC").
		Scan(&points).Error

	if err != nil {
		response.Api(c).SetStatusCode(http.StatusInternalServerError).SetMessage(err.Error()).Send()
		return
	}

	expirySet := make(map[string]struct{})
	var spot float64
	for _, p := range points {
		expirySet[p.ExpiryDate] = struct{}{}
		if spot == 0 {
			spot = p.SpotPrice
		}
	}
	expiries := make([]string, 0, len(expirySet))
	for e := range expirySet {
		expiries = append(expiries, e)
	}
	sort.Strings(expiries)

	response.Api(c).SetStatusCode(http.StatusOK).SetMessage("success").SetData(dto.IVSmileResponseDto{
		UnderlyingID: uaID,
		Symbol:       symbol,
		TradeDate:    tradeDate,
		SpotPrice:    spot,
		Expiries:     expiries,
		Points:       points,
	}).Send()
}

// GetIVvsRV handles GET /api/v1/research/iv-vs-rv?underlying_id=11
func (ctrl *ResearchController) GetIVvsRV(c *gin.Context) {
	uaIDStr := c.DefaultQuery("underlying_id", "11")
	uaID, err := strconv.ParseInt(uaIDStr, 10, 64)
	if err != nil || uaID < 1 {
		response.Api(c).SetStatusCode(http.StatusBadRequest).SetMessage("invalid underlying_id").SetErrorCode(40000).Send()
		return
	}

	db := database.GetDB()
	if db == nil {
		response.Api(c).SetStatusCode(http.StatusInternalServerError).SetMessage("db not initialized").Send()
		return
	}

	var symbol string
	if err := db.WithContext(c.Request.Context()).
		Table("underlying_assets").
		Select("symbol").
		Where("id = ?", uaID).
		Scan(&symbol).Error; err != nil || symbol == "" {
		response.Api(c).SetStatusCode(http.StatusNotFound).SetMessage("underlying not found").SetErrorCode(40400).Send()
		return
	}

	var series []dto.IVvsRVPointDto
	err = db.WithContext(c.Request.Context()).
		Table("iv_snapshots").
		Select("to_char(trade_date, 'YYYY-MM-DD') as trade_date, AVG(iv_annual) as mean_iv, AVG(rv_forward_annual) as mean_rv, COUNT(*)::int as sample_count").
		Where("underlying_id = ? AND rv_forward_annual IS NOT NULL AND moneyness BETWEEN 0.85 AND 1.15 AND iv_annual <= 2.5 AND rv_forward_annual <= 2.5", uaID).
		Group("trade_date").
		Order("trade_date ASC").
		Scan(&series).Error

	if err != nil {
		response.Api(c).SetStatusCode(http.StatusInternalServerError).SetMessage(err.Error()).Send()
		return
	}

	n := len(series)
	var sumIV, sumRV, sumAbsErr, sumSqErr float64
	for _, pt := range series {
		sumIV += pt.MeanIV
		sumRV += pt.MeanRV
		diff := pt.MeanIV - pt.MeanRV
		sumAbsErr += math.Abs(diff)
		sumSqErr += diff * diff
	}

	summary := dto.IVvsRVSummaryDto{SampleDays: n}
	if n > 0 {
		meanIV := sumIV / float64(n)
		meanRV := sumRV / float64(n)
		summary.MeanIV = math.Round(meanIV*10000) / 10000
		summary.MeanRV = math.Round(meanRV*10000) / 10000
		summary.Bias = math.Round((meanIV-meanRV)*10000) / 10000
		summary.MAE = math.Round((sumAbsErr/float64(n))*10000) / 10000
		summary.RMSE = math.Round(math.Sqrt(sumSqErr/float64(n))*10000) / 10000

		var cov, varIV, varRV float64
		for _, pt := range series {
			di := pt.MeanIV - meanIV
			dr := pt.MeanRV - meanRV
			cov += di * dr
			varIV += di * di
			varRV += dr * dr
		}
		if varIV > 0 && varRV > 0 {
			summary.Correlation = math.Round((cov/math.Sqrt(varIV*varRV))*10000) / 10000
		}
	}

	response.Api(c).SetStatusCode(http.StatusOK).SetMessage("success").SetData(dto.IVvsRVResponseDto{
		UnderlyingID: uaID,
		Symbol:       symbol,
		Summary:      summary,
		Series:       series,
	}).Send()
}
