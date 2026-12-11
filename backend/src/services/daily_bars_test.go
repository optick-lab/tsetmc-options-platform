package services

import "testing"

func TestBarsFromDayKeepsKnownOption(t *testing.T) {
	body := []byte(`{"closingPriceDailyHistoryWithInstDetails":[
		{"insCode":4172489693950998,"lVal30":"اختيارخ فملي-1853-1402/07/05","pClosing":6000,"priceMin":5900,"priceMax":6100,"priceFirst":5950,"priceYesterday":5800,"pDrCotVal":6050,"zTotTran":12.0,"qTotTran5J":3400.0,"qTotCap":20400000},
		{"insCode":1,"lVal30":"فولاد مبارکه","pClosing":1,"zTotTran":9,"qTotTran5J":1,"qTotCap":1},
		{"insCode":2,"lVal30":"اختيارخ ناشناس-10-1402/07/05","pClosing":1,"zTotTran":1,"qTotTran5J":1,"qTotCap":1}
	]}`)
	symbols := map[string]int64{normalizeSymbol("فملی"): 15}
	bars, err := barsFromDay("20240605", body, symbols)
	if err != nil {
		t.Fatal(err)
	}
	if len(bars) != 1 {
		t.Fatalf("bars %d", len(bars))
	}
	if bars[0].InsCode != "4172489693950998" || bars[0].TradeDate != "2024-06-05" || bars[0].ZTotTran != 12 {
		t.Fatalf("%+v", bars[0])
	}
}
