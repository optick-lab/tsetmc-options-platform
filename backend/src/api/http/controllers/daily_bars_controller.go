package controllers

import (
	"errors"
	"net/http"

	"backend/src/api/http/response"
	"backend/src/services"

	"github.com/gin-gonic/gin"
)

type DailyBarsController struct{}

func NewDailyBarsController() *DailyBarsController {
	return &DailyBarsController{}
}

func (ctrl *DailyBarsController) Start(c *gin.Context) {
	status, err := services.StartDailyBars()
	if err != nil {
		code := http.StatusBadRequest
		if errors.Is(err, services.ErrDailyBarsRunning) {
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

func (ctrl *DailyBarsController) Status(c *gin.Context) {
	response.Api(c).
		SetStatusCode(http.StatusOK).
		SetMessage("success").
		SetData(services.DailyBarsStatusNow()).
		Send()
}
