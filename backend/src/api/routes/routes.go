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
		v1.GET("/raw-responses", rawResponseController.List)
		v1.HEAD("/raw-responses", rawResponseController.List)
		v1.GET("/raw-responses/:id/trades", rawResponseController.GetTrades)
		v1.HEAD("/raw-responses/:id/trades", rawResponseController.GetTrades)
	}
}
