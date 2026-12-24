package routes

import (
	"net/http"

	"backend/src/api/http/controllers"
	"backend/src/api/http/response"

	"github.com/gin-gonic/gin"
)

// RegisterRoutes mounts all application routes and custom error handlers.
func RegisterRoutes(router *gin.Engine) {
	// NoRoute handler -> 404 envelope with error_code 40400
	router.NoRoute(func(c *gin.Context) {
		response.Api(c).
			SetStatusCode(http.StatusNotFound).
			SetMessage("Route not found").
			SetErrorCode(40400).
			SetErrors([]string{"The requested endpoint does not exist"}).
			Send()
	})

	healthController := controllers.NewHealthController()
	underlyingController := controllers.NewUnderlyingController()
	rawResponseController := controllers.NewRawResponseController()
	dayUniverseController := controllers.NewDayUniverseController()
	dailyBarsController := controllers.NewDailyBarsController()
	marketController := controllers.NewMarketController()
	researchController := controllers.NewResearchController()

	v1 := router.Group("/api/v1")
	{
		v1.GET("/health", healthController.Health)
		v1.HEAD("/health", healthController.Health)
		v1.GET("/health/db", healthController.DBHealth)
		v1.HEAD("/health/db", healthController.DBHealth)
		v1.GET("/underlyings", underlyingController.List)
		v1.HEAD("/underlyings", underlyingController.List)
		v1.GET("/underlyings/:id/options", underlyingController.GetOptions)
		v1.HEAD("/underlyings/:id/options", underlyingController.GetOptions)
		v1.POST("/underlyings/:id/sync-expired", underlyingController.SyncExpired)
		v1.POST("/crawler/day-universe/start", dayUniverseController.Start)
		v1.GET("/crawler/day-universe/status", dayUniverseController.Status)
		v1.POST("/crawler/daily-bars/start", dailyBarsController.Start)
		v1.GET("/crawler/daily-bars/status", dailyBarsController.Status)
		v1.GET("/raw-responses", rawResponseController.List)
		v1.HEAD("/raw-responses", rawResponseController.List)
		v1.POST("/raw-responses/sync", rawResponseController.Sync)
		v1.GET("/raw-responses/:id/trades", rawResponseController.GetTrades)
		v1.HEAD("/raw-responses/:id/trades", rawResponseController.GetTrades)
		v1.GET("/quality/latest", marketController.LatestQualityReport)
		v1.GET("/instruments/:ins_code/daily", marketController.GetDailyPrices)
		v1.GET("/instruments/:ins_code/candles", marketController.GetCandles)
		v1.GET("/instruments/:ins_code/ticks", marketController.GetTicks)
		v1.GET("/research/iv-smile", researchController.GetIVSmile)
		v1.GET("/research/iv-vs-rv", researchController.GetIVvsRV)
	}
}
