package services

import (
	"context"
	"encoding/json"
	"fmt"
	"net/url"
	"regexp"
	"strconv"
	"strings"
	"time"

	"backend/src/models"
	"backend/src/pkg/jalali"
	"backend/src/pkg/tsetmc"
)

const minExpiry = "2023-03-21" // 1402/01/01

var optionNameRe = regexp.MustCompile(`(اختيارخ|اختيارف|اختیارخ|اختیارف)\s+(.+?)-(\d+(?:\.\d+)?)-(\d{4})/(\d{2})/(\d{2})`)

type instrumentSearchPayload struct {
	InstrumentSearch []struct {
		InsCode    string `json:"insCode"`
		LVal18AFC  string `json:"lVal18AFC"`
		LVal30     string `json:"lVal30"`
		Flow       int    `json:"flow"`
		LastDate   int    `json:"lastDate"`
	} `json:"instrumentSearch"`
}

func (s *underlyingService) EnsureExpiredContracts(ctx context.Context, underlyingID int64) (int, error) {
	underlying, err := s.repo.GetByID(ctx, underlyingID)
	if err != nil {
		return 0, err
	}

	prefixes, err := s.repo.ListOptionPrefixes(ctx, underlyingID)
	if err != nil {
		return 0, err
	}
	if len(prefixes) == 0 {
		prefixes = []string{"ض" + underlying.Symbol, "ط" + underlying.Symbol}
	}

	queries := make([]string, 0, len(prefixes)*3)
	seen := map[string]bool{}
	for _, prefix := range prefixes {
		prefix = strings.TrimSpace(prefix)
		if prefix == "" {
			continue
		}
		for _, q := range []string{prefix, prefix + "3", prefix + "4"} {
			if !seen[q] {
				seen[q] = true
				queries = append(queries, q)
			}
		}
	}

	upserted := 0
	today := time.Now().Format("2006-01-02")
	for _, q := range queries {
		path := "/Instrument/GetInstrumentSearch/" + url.PathEscape(q)
		res, err := tsetmc.Fetch(ctx, path)
		if err != nil {
			return upserted, err
		}
		n, err := s.ingestSearchBody(ctx, underlyingID, res.Body, today)
		if err != nil {
			return upserted, err
		}
		upserted += n
	}
	return upserted, nil
}

func (s *underlyingService) ingestSearchBody(ctx context.Context, underlyingID int64, body []byte, today string) (int, error) {
	var payload instrumentSearchPayload
	if err := json.Unmarshal(body, &payload); err != nil {
		return 0, fmt.Errorf("parse search payload: %w", err)
	}
	count := 0
	for _, item := range payload.InstrumentSearch {
		if item.Flow != 3 {
			continue
		}
		parsed := parseOptionName(item.LVal30)
		if parsed == nil || parsed.endDate < minExpiry {
			continue
		}
		end, err := time.Parse("2006-01-02", parsed.endDate)
		if err != nil {
			continue
		}
		name := item.LVal30
		isActive := parsed.endDate >= today && item.LastDate == 1
		contract := &models.OptionContract{
			InsCode:      strings.TrimSpace(item.InsCode),
			Symbol:       strings.TrimSpace(item.LVal18AFC),
			Name:         &name,
			UnderlyingID: underlyingID,
			OptionType:   parsed.optionType,
			StrikePrice:  parsed.strike,
			EndDate:      end,
			ContractSize: 1000,
			IsActive:     isActive,
			FirstSeenAt:  time.Now().UTC(),
			LastSeenAt:   time.Now().UTC(),
			UpdatedAt:    time.Now().UTC(),
		}
		if contract.InsCode == "" || contract.Symbol == "" {
			continue
		}
		if err := s.repo.UpsertOption(ctx, contract); err != nil {
			return count, err
		}
		count++
	}
	return count, nil
}

type parsedOption struct {
	optionType string
	strike     float64
	endDate    string
}

func parseOptionName(name string) *parsedOption {
	name = strings.TrimSpace(name)
	m := optionNameRe.FindStringSubmatch(name)
	if m == nil {
		return nil
	}
	kind := m[1]
	optionType := "put"
	if strings.HasSuffix(kind, "خ") {
		optionType = "call"
	}
	strike, err := strconv.ParseFloat(m[3], 64)
	if err != nil {
		return nil
	}
	jy, _ := strconv.Atoi(m[4])
	jm, _ := strconv.Atoi(m[5])
	jd, _ := strconv.Atoi(m[6])
	if jy < 1402 {
		return nil
	}
	return &parsedOption{
		optionType: optionType,
		strike:     strike,
		endDate:    jalali.ToGregorian(jy, jm, jd),
	}
}
