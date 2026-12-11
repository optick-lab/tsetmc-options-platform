package services

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"

	"backend/src/database"
	"backend/src/models"

	"backend/src/pkg/jalali"
	"backend/src/pkg/telegram"
	"backend/src/pkg/tsetmc"
	"backend/src/repositories"
	"gorm.io/gorm"
)

var (
	ErrDayUniverseRunning = errors.New("day universe crawl is already running")
	ErrBadDate            = errors.New("date must be YYYYMMDD")
)

var dayOptionNameRe = regexp.MustCompile(`(اختيارخ|اختيارف|اختیارخ|اختیارف)\s+(.+?)-(\d+(?:\.\d+)?)-(\d{2,4})/(\d{2})/(\d{2})`)

type DayUniverseStatus struct {
	Running      bool    `json:"running"`
	DelaySeconds float64 `json:"delay_seconds"`
	From         string  `json:"from"`
	To           string  `json:"to"`
	Current      string  `json:"current"`
	Fetched      int     `json:"fetched"`
	Empty        int     `json:"empty"`
	BlockedWaits int     `json:"blocked_waits"`
	Upserted     int     `json:"upserted"`
	LastError    string  `json:"last_error"`
	Telegram     bool    `json:"telegram"`
}

type dayUniverseJob struct {
	mu     sync.Mutex
	status DayUniverseStatus
	cancel context.CancelFunc
}

var universeJob = &dayUniverseJob{}

func DayUniverseStatusNow() DayUniverseStatus {
	universeJob.mu.Lock()
	defer universeJob.mu.Unlock()
	universeJob.status.DelaySeconds = dayDelay().Seconds()
	universeJob.status.Telegram = telegram.NewFromEnv().Enabled()
	return universeJob.status
}

func StartDayUniverse(from, to string) (DayUniverseStatus, error) {
	from = strings.TrimSpace(from)
	to = strings.TrimSpace(to)
	if from == "" {
		from = "20230321"
	}
	if _, err := time.Parse("20060102", from); err != nil {
		return DayUniverseStatus{}, ErrBadDate
	}
	if to == "" {
		to = time.Now().In(tehran()).Format("20060102")
	}
	if _, err := time.Parse("20060102", to); err != nil {
		return DayUniverseStatus{}, ErrBadDate
	}
	if from > to {
		return DayUniverseStatus{}, errors.New("from must be <= to")
	}

	universeJob.mu.Lock()
	if universeJob.status.Running {
		universeJob.mu.Unlock()
		return universeJob.status, ErrDayUniverseRunning
	}
	ctx, cancel := context.WithCancel(context.Background())
	universeJob.cancel = cancel
	universeJob.status = DayUniverseStatus{
		Running:      true,
		DelaySeconds: dayDelay().Seconds(),
		From:         from,
		To:           to,
		Telegram:     telegram.NewFromEnv().Enabled(),
	}
	universeJob.mu.Unlock()

	go universeJob.run(ctx, from, to)
	return DayUniverseStatusNow(), nil
}

func (j *dayUniverseJob) run(ctx context.Context, from, to string) {
	defer func() {
		j.mu.Lock()
		j.status.Running = false
		j.status.Current = ""
		j.mu.Unlock()
	}()

	db := database.GetDB()
	rawRepo := repositories.NewRawResponseRepository(db)
	optRepo := repositories.NewUnderlyingRepository(db)
	symbols, err := loadUnderlyingSymbols(ctx, db)
	if err != nil {
		j.fail(err)
		return
	}
	tg := telegram.NewFromEnv()
	_ = tg.Send(ctx, fmt.Sprintf("کرال روزها ادامه پیدا کرد\nاز %s تا %s\nروز ذخیره‌شده دوباره گرفته نمی‌شود\nفاصله هر پیام تلگرام: ۳ ثانیه", from, to))

	start, _ := time.Parse("20060102", from)
	end, _ := time.Parse("20060102", to)
	for day := start; !day.After(end); day = day.AddDate(0, 0, 1) {
		if ctx.Err() != nil {
			return
		}
		key := day.Format("20060102")
		j.mu.Lock()
		j.status.Current = key
		j.mu.Unlock()

		path := "/ClosingPrice/GetInstrmentsHistoryInDay/" + key
		if _, ok, err := storedDayBody(ctx, db, path); err != nil {
			j.fail(err)
			_ = tg.Send(ctx, fmt.Sprintf("روز %s\nخواندن پاسخ ذخیره‌شده خطا داد: %s", key, err.Error()))
			continue
		} else if ok {
			continue
		}

		var res *tsetmc.Result
		var fetchErr error
		for {
			res, fetchErr = tsetmc.FetchGap(ctx, path, dayDelay())
			blocked := (res != nil && res.Blocked) || (fetchErr != nil && strings.Contains(fetchErr.Error(), "BLOCKED"))
			if fetchErr != nil && !blocked {
				j.fail(fetchErr)
				_ = tg.Send(ctx, fmt.Sprintf("روز %s\nخطا: %s\n۳۰ ثانیه صبر می‌کنم و همان روز را دوباره می‌زنم.", key, fetchErr.Error()))
				if !sleepCtx(ctx, 30*time.Second) {
					return
				}
				continue
			}
			if !blocked {
				break
			}
			j.mu.Lock()
			j.status.BlockedWaits++
			j.status.LastError = "blocked"
			j.mu.Unlock()
			_ = tg.Send(ctx, fmt.Sprintf("روز %s\nبلاک شد. %s صبر می‌کنم و همان روز را دوباره می‌زنم.", key, blockWait()))
			if !sleepCtx(ctx, blockWait()) {
				return
			}
		}
		rows := 0
		upserted := 0
		if res != nil {
			if err := saveDayRaw(ctx, rawRepo, path, res); err != nil {
				j.fail(err)
			}
			n, saved, err := ingestDay(ctx, optRepo, symbols, res.Body)
			if err != nil {
				j.fail(err)
				_ = tg.Send(ctx, fmt.Sprintf("روز %s\nپاسخ آمد ولی خوانده نشد: %s", key, err.Error()))
				continue
			}
			rows = n
			upserted = saved
		}
		j.mu.Lock()
		j.status.Fetched++
		j.status.Upserted += upserted
		if rows == 0 {
			j.status.Empty++
		}
		j.mu.Unlock()
		label := "معامله"
		if rows == 0 {
			label = "خالی (تعطیل یا بدون نماد)"
		}
		_ = tg.Send(ctx, fmt.Sprintf("روز %s\n%s\nنماد: %d\nقرارداد ۲۵ دارایی: %d", key, label, rows, upserted))
	}
	_ = tg.Send(ctx, fmt.Sprintf("کرال روزها تمام شد\nگرفته‌شده: %d\nخالی: %d\nذخیره قرارداد: %d",
		DayUniverseStatusNow().Fetched, DayUniverseStatusNow().Empty, DayUniverseStatusNow().Upserted))
}

func sleepCtx(ctx context.Context, d time.Duration) bool {
	timer := time.NewTimer(d)
	defer timer.Stop()
	select {
	case <-ctx.Done():
		return false
	case <-timer.C:
		return true
	}
}

func storedDayBody(ctx context.Context, db *gorm.DB, endpoint string) ([]byte, bool, error) {
	if db == nil {
		return nil, false, errors.New("database connection is not initialized")
	}
	var record models.RawResponse
	err := db.WithContext(ctx).
		Where("endpoint = ? AND http_status = 200 AND is_blocked = false", endpoint).
		Order("id DESC").
		First(&record).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return nil, false, nil
	}
	if err != nil {
		return nil, false, err
	}
	return []byte(record.Body), true, nil
}

func (j *dayUniverseJob) fail(err error) {
	j.mu.Lock()
	j.status.LastError = err.Error()
	j.mu.Unlock()
}

func dayDelay() time.Duration {
	raw := strings.TrimSpace(os.Getenv("DAY_UNIVERSE_DELAY_SECONDS"))
	if raw == "" {
		return 0
	}
	sec, err := strconv.ParseFloat(raw, 64)
	if err != nil || sec < 0 {
		return 0
	}
	return time.Duration(sec * float64(time.Second))
}

func blockWait() time.Duration {
	raw := strings.TrimSpace(os.Getenv("DAY_UNIVERSE_BLOCK_WAIT_SECONDS"))
	if raw == "" {
		return 15 * time.Minute
	}
	sec, err := strconv.Atoi(raw)
	if err != nil || sec < 1 {
		return 15 * time.Minute
	}
	return time.Duration(sec) * time.Second
}

func tehran() *time.Location {
	loc, err := time.LoadLocation("Asia/Tehran")
	if err != nil {
		return time.FixedZone("IRST", 3*3600+30*60)
	}
	return loc
}

type jsonString string

func (s *jsonString) UnmarshalJSON(b []byte) error {
	if string(b) == "null" {
		*s = ""
		return nil
	}
	if len(b) > 0 && b[0] == '"' {
		var v string
		if err := json.Unmarshal(b, &v); err != nil {
			return err
		}
		*s = jsonString(v)
		return nil
	}
	*s = jsonString(b)
	return nil
}

type dayRow struct {
	InsCode   jsonString `json:"insCode"`
	LVal18AFC string     `json:"lVal18AFC"`
	LVal30    string     `json:"lVal30"`
}

func decodeDayRows(body []byte) ([]dayRow, error) {
	var payload struct {
		Rows []dayRow `json:"closingPriceDailyHistoryWithInstDetails"`
	}
	if err := json.Unmarshal(body, &payload); err != nil {
		return nil, err
	}
	return payload.Rows, nil
}

func ingestDay(ctx context.Context, repo repositories.UnderlyingRepository, symbols map[string]int64, body []byte) (int, int, error) {
	rows, err := decodeDayRows(body)
	if err != nil {
		return 0, 0, err
	}
	saved := 0
	today := time.Now().In(tehran()).Format("2006-01-02")
	for _, row := range rows {
		parsed := parseOptionTitle(row.LVal30)
		if parsed == nil {
			continue
		}
		underlyingID, ok := symbols[normalizeSymbol(parsed.underlying)]
		if !ok {
			continue
		}
		end, err := time.Parse("2006-01-02", parsed.endDate)
		if err != nil {
			continue
		}
		name := row.LVal30
		contract := &models.OptionContract{
			InsCode:      strings.TrimSpace(string(row.InsCode)),
			Symbol:       strings.TrimSpace(row.LVal18AFC),
			Name:         &name,
			UnderlyingID: underlyingID,
			OptionType:   parsed.optionType,
			StrikePrice:  parsed.strike,
			EndDate:      end,
			ContractSize: 1000,
			IsActive:     parsed.endDate >= today,
			FirstSeenAt:  time.Now().UTC(),
			LastSeenAt:   time.Now().UTC(),
			UpdatedAt:    time.Now().UTC(),
		}
		if contract.InsCode == "" || contract.Symbol == "" {
			continue
		}
		if err := repo.UpsertOption(ctx, contract); err != nil {
			return len(rows), saved, err
		}
		saved++
	}
	return len(rows), saved, nil
}

type parsedTitle struct {
	underlying string
	optionType string
	strike     float64
	endDate    string
}

func parseOptionTitle(name string) *parsedTitle {
	m := dayOptionNameRe.FindStringSubmatch(strings.TrimSpace(name))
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
	year, _ := strconv.Atoi(m[4])
	month, _ := strconv.Atoi(m[5])
	day, _ := strconv.Atoi(m[6])
	if year < 100 {
		year += 1400
	}
	if year < 1402 {
		return nil
	}
	return &parsedTitle{
		underlying: strings.TrimSpace(m[2]),
		optionType: optionType,
		strike:     strike,
		endDate:    jalali.ToGregorian(year, month, day),
	}
}

func normalizeSymbol(s string) string {
	s = strings.TrimSpace(s)
	s = strings.ReplaceAll(s, "ي", "ی")
	s = strings.ReplaceAll(s, "ك", "ک")
	return s
}

func loadUnderlyingSymbols(ctx context.Context, db *gorm.DB) (map[string]int64, error) {
	if db == nil {
		return nil, errors.New("database connection is not initialized")
	}
	var rows []struct {
		ID     int64
		Symbol string
	}
	if err := db.WithContext(ctx).Model(&models.UnderlyingAsset{}).Select("id", "symbol").Find(&rows).Error; err != nil {
		return nil, err
	}
	out := make(map[string]int64, len(rows))
	for _, row := range rows {
		out[normalizeSymbol(row.Symbol)] = row.ID
	}
	return out, nil
}

func saveDayRaw(ctx context.Context, repo repositories.RawResponseRepository, endpoint string, res *tsetmc.Result) error {
	sum := sha256.Sum256(res.Body)
	contentType := res.ContentType
	record := &models.RawResponse{
		Endpoint:    endpoint,
		URL:         res.URL,
		FetchedAt:   time.Now().UTC(),
		HttpStatus:  res.Status,
		ContentType: &contentType,
		Body:        string(res.Body),
		BodySha256:  hex.EncodeToString(sum[:]),
		IsBlocked:   res.Blocked,
	}
	return repo.Create(ctx, record)
}
