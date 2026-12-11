package services

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"sync"
	"time"

	"backend/src/database"
	"backend/src/pkg/telegram"

	"gorm.io/gorm"
)

var ErrDailyBarsRunning = errors.New("daily bar load is already running")

type DailyBarsStatus struct {
	Running   bool   `json:"running"`
	Days      int    `json:"days"`
	Done      int    `json:"done"`
	Empty     int    `json:"empty"`
	Upserted  int    `json:"upserted"`
	Current   string `json:"current"`
	LastError string `json:"last_error"`
}

type dailyBarsJob struct {
	mu     sync.Mutex
	status DailyBarsStatus
}

var barsJob = &dailyBarsJob{}

func DailyBarsStatusNow() DailyBarsStatus {
	barsJob.mu.Lock()
	defer barsJob.mu.Unlock()
	return barsJob.status
}

func StartDailyBars() (DailyBarsStatus, error) {
	barsJob.mu.Lock()
	if barsJob.status.Running {
		status := barsJob.status
		barsJob.mu.Unlock()
		return status, ErrDailyBarsRunning
	}
	barsJob.status = DailyBarsStatus{Running: true}
	barsJob.mu.Unlock()
	go barsJob.run(context.Background())
	return DailyBarsStatusNow(), nil
}

func (j *dailyBarsJob) run(ctx context.Context) {
	defer func() {
		j.mu.Lock()
		j.status.Running = false
		j.status.Current = ""
		j.mu.Unlock()
	}()

	db := database.GetDB()
	symbols, err := loadUnderlyingSymbols(ctx, db)
	if err != nil {
		j.fail(err)
		return
	}
	tg := telegram.NewFromEnv()
	_ = tg.Send(ctx, "خواندن قیمت روزانه از پاسخ‌های ذخیره‌شده شروع شد")

	rows, err := db.WithContext(ctx).Raw(`
		SELECT endpoint, body
		FROM raw_responses
		WHERE endpoint LIKE '/ClosingPrice/GetInstrmentsHistoryInDay/%'
		  AND http_status = 200
		  AND is_blocked = false
		ORDER BY endpoint
	`).Rows()
	if err != nil {
		j.fail(err)
		_ = tg.Send(ctx, "خواندن قیمت روزانه خطا داد: "+err.Error())
		return
	}
	defer rows.Close()

	for rows.Next() {
		var endpoint, body string
		if err := rows.Scan(&endpoint, &body); err != nil {
			j.fail(err)
			continue
		}
		key := endpoint[strings.LastIndex(endpoint, "/")+1:]
		j.mu.Lock()
		j.status.Current = key
		j.status.Days++
		j.mu.Unlock()

		bars, err := barsFromDay(key, []byte(body), symbols)
		if err != nil {
			j.fail(err)
			continue
		}
		if len(bars) == 0 {
			j.mu.Lock()
			j.status.Done++
			j.status.Empty++
			j.mu.Unlock()
			continue
		}
		n, err := upsertDailyBars(ctx, db, bars)
		if err != nil {
			j.fail(err)
			continue
		}
		j.mu.Lock()
		j.status.Done++
		j.status.Upserted += n
		done := j.status.Done
		upserted := j.status.Upserted
		j.mu.Unlock()
		if done%200 == 0 {
			_ = tg.Send(ctx, fmt.Sprintf("قیمت روزانه\nروز پردازش‌شده: %d\nآخرین: %s\nردیف: %d", done, key, upserted))
		}
	}
	if err := rows.Err(); err != nil {
		j.fail(err)
	}
	status := DailyBarsStatusNow()
	_ = tg.Send(ctx, fmt.Sprintf("قیمت روزانه تمام شد\nروز: %d\nخالی: %d\nردیف: %d", status.Done, status.Empty, status.Upserted))
}

func (j *dailyBarsJob) fail(err error) {
	j.mu.Lock()
	j.status.LastError = err.Error()
	j.mu.Unlock()
}

type dayPriceRow struct {
	InsCode        jsonString `json:"insCode"`
	LVal30         string     `json:"lVal30"`
	PClosing       *float64   `json:"pClosing"`
	PDrCotVal      *float64   `json:"pDrCotVal"`
	PriceFirst     *float64   `json:"priceFirst"`
	PriceMin       *float64   `json:"priceMin"`
	PriceMax       *float64   `json:"priceMax"`
	PriceYesterday *float64   `json:"priceYesterday"`
	ZTotTran       float64    `json:"zTotTran"`
	QTotTran5J     float64    `json:"qTotTran5J"`
	QTotCap        float64    `json:"qTotCap"`
}

type dailyBar struct {
	InsCode        string
	TradeDate      string
	PClosing       *float64
	PDrCotVal      *float64
	PriceFirst     *float64
	PriceMin       *float64
	PriceMax       *float64
	PriceYesterday *float64
	ZTotTran       int
	QTotTran5J     int64
	QTotCap        float64
}

func barsFromDay(day string, body []byte, symbols map[string]int64) ([]dailyBar, error) {
	if _, err := time.Parse("20060102", day); err != nil {
		return nil, fmt.Errorf("bad day %s", day)
	}
	tradeDate := day[:4] + "-" + day[4:6] + "-" + day[6:]
	var payload struct {
		Rows []dayPriceRow `json:"closingPriceDailyHistoryWithInstDetails"`
	}
	if err := json.Unmarshal(body, &payload); err != nil {
		return nil, err
	}
	byCode := make(map[string]dailyBar, len(payload.Rows))
	for _, row := range payload.Rows {
		parsed := parseOptionTitle(row.LVal30)
		if parsed == nil {
			continue
		}
		if _, ok := symbols[normalizeSymbol(parsed.underlying)]; !ok {
			continue
		}
		code := strings.TrimSpace(string(row.InsCode))
		if code == "" {
			continue
		}
		byCode[code] = dailyBar{
			InsCode:        code,
			TradeDate:      tradeDate,
			PClosing:       row.PClosing,
			PDrCotVal:      row.PDrCotVal,
			PriceFirst:     row.PriceFirst,
			PriceMin:       row.PriceMin,
			PriceMax:       row.PriceMax,
			PriceYesterday: row.PriceYesterday,
			ZTotTran:       int(row.ZTotTran),
			QTotTran5J:     int64(row.QTotTran5J),
			QTotCap:        row.QTotCap,
		}
	}
	out := make([]dailyBar, 0, len(byCode))
	for _, bar := range byCode {
		out = append(out, bar)
	}
	return out, nil
}

func upsertDailyBars(ctx context.Context, db *gorm.DB, bars []dailyBar) (int, error) {
	if db == nil {
		return 0, errors.New("database connection is not initialized")
	}
	const size = 200
	written := 0
	for start := 0; start < len(bars); start += size {
		end := start + size
		if end > len(bars) {
			end = len(bars)
		}
		part := bars[start:end]
		args := make([]any, 0, len(part)*11)
		var b strings.Builder
		b.WriteString(`INSERT INTO daily_prices (
			ins_code, trade_date, p_closing, p_dr_cot_val, price_first, price_min, price_max, price_yesterday,
			z_tot_tran, q_tot_tran_5j, q_tot_cap, updated_at
		) VALUES `)
		for i, bar := range part {
			if i > 0 {
				b.WriteByte(',')
			}
			base := i*11 + 1
			fmt.Fprintf(&b, "($%d,$%d,$%d,$%d,$%d,$%d,$%d,$%d,$%d,$%d,$%d,now())",
				base, base+1, base+2, base+3, base+4, base+5, base+6, base+7, base+8, base+9, base+10)
			args = append(args,
				bar.InsCode, bar.TradeDate, bar.PClosing, bar.PDrCotVal, bar.PriceFirst, bar.PriceMin, bar.PriceMax, bar.PriceYesterday,
				bar.ZTotTran, bar.QTotTran5J, bar.QTotCap,
			)
		}
		b.WriteString(` ON CONFLICT (ins_code, trade_date) DO UPDATE SET
			p_closing = EXCLUDED.p_closing,
			p_dr_cot_val = EXCLUDED.p_dr_cot_val,
			price_first = EXCLUDED.price_first,
			price_min = EXCLUDED.price_min,
			price_max = EXCLUDED.price_max,
			price_yesterday = EXCLUDED.price_yesterday,
			z_tot_tran = EXCLUDED.z_tot_tran,
			q_tot_tran_5j = EXCLUDED.q_tot_tran_5j,
			q_tot_cap = EXCLUDED.q_tot_cap,
			updated_at = now()`)
		if err := db.WithContext(ctx).Exec(b.String(), args...).Error; err != nil {
			return written, err
		}
		written += len(part)
	}
	return written, nil
}
