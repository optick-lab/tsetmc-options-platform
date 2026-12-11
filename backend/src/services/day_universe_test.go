package services

import "testing"

func TestParseOptionTitle1402(t *testing.T) {
	got := parseOptionTitle("اختيارخ فملي-1853-1402/07/05")
	if got == nil {
		t.Fatal("expected parse")
	}
	if got.underlying != "فملي" || got.optionType != "call" || got.strike != 1853 {
		t.Fatalf("%+v", got)
	}
	if got.endDate != "2023-09-27" {
		t.Fatalf("end %s", got.endDate)
	}
}

func TestParseOptionTitleShortYearAndBefore1402(t *testing.T) {
	got := parseOptionTitle("اختيارخ دارونو-38000-05/10/15")
	if got == nil || got.underlying != "دارونو" {
		t.Fatalf("%+v", got)
	}
	if parseOptionTitle("اختيارخ خودرو-2800-1400/03/03") != nil {
		t.Fatal("1400 must be skipped")
	}
}

func TestDecodeDayRowsNumericInsCode(t *testing.T) {
	body := []byte(`{"closingPriceDailyHistoryWithInstDetails":[{"insCode":4172489693950998,"lVal18AFC":"ضملي7020","lVal30":"اختيارخ فملي-1853-1402/07/05"}]}`)
	rows, err := decodeDayRows(body)
	if err != nil {
		t.Fatal(err)
	}
	if len(rows) != 1 || string(rows[0].InsCode) != "4172489693950998" {
		t.Fatalf("%+v", rows)
	}
}

func TestDayDelayDefaultZero(t *testing.T) {
	t.Setenv("DAY_UNIVERSE_DELAY_SECONDS", "")
	if dayDelay() != 0 {
		t.Fatalf("delay %s", dayDelay())
	}
}
