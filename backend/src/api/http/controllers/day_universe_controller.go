package controllers

import (
	"errors"
	"net/http"

	"backend/src/api/http/response"
	"backend/src/services"

	"github.com/gin-gonic/gin"
)

type DayUniverseController struct{}

func NewDayUniverseController() *DayUniverseController {
	return &DayUniverseController{}
}

// Start handles POST /api/v1/crawler/day-universe/start
func (ctrl *DayUniverseController) Start(c *gin.Context) {
	status, err := services.StartDayUniverse(c.Query("from"), c.Query("to"))
	if err != nil {
		code := http.StatusBadRequest
		if errors.Is(err, services.ErrDayUniverseRunning) {
			code = http.StatusConflict
		}
		response.Api(c).
			SetStatusCode(code).
			SetMessage(err.Error()).
			SetErrors([]string{err.Error()}).
			SetErrorCode(code * 100).
			Send()
		return
	}
	response.Api(c).
		SetStatusCode(http.StatusAccepted).
		SetMessage("started").
		SetData(status).
		Send()
}

// Status handles GET /api/v1/crawler/day-universe/status
func (ctrl *DayUniverseController) Status(c *gin.Context) {
	response.Api(c).
		SetStatusCode(http.StatusOK).
		SetMessage("success").
		SetData(services.DayUniverseStatusNow()).
		Send()
}
