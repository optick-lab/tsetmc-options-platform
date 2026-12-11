package services

import "testing"

func TestParseOptionName1402(t *testing.T) {
	got := parseOptionName("اختيارخ خودرو-2800-1402/03/03")
	if got == nil {
		t.Fatal("expected parsed option")
	}
	if got.optionType != "call" {
		t.Fatalf("type=%s", got.optionType)
	}
	if got.strike != 2800 {
		t.Fatalf("strike=%v", got.strike)
	}
	if got.endDate != "2023-05-24" {
		t.Fatalf("endDate=%s", got.endDate)
	}
}

func TestParseOptionNameBefore1402Skipped(t *testing.T) {
	if parseOptionName("اختيارخ خودرو-1000-1401/12/29") != nil {
		t.Fatal("expected skip before 1402")
	}
}
