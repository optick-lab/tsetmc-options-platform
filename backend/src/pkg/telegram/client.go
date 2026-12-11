package telegram

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strings"
	"sync"
	"time"
)

type Client struct {
	http    *http.Client
	baseURL string
	token   string
	chatID  string
	enabled bool
}

func NewFromEnv() *Client {
	token := strings.TrimSpace(os.Getenv("TELEGRAM_BOT_TOKEN"))
	chatID := strings.TrimSpace(os.Getenv("TELEGRAM_CHAT_ID"))
	flag := strings.ToLower(strings.TrimSpace(os.Getenv("TELEGRAM_ENABLED")))
	enabled := token != "" && chatID != ""
	switch flag {
	case "false", "0", "no":
		enabled = false
	case "true", "1", "yes":
		enabled = enabled && true
	}
	base := strings.TrimSpace(os.Getenv("TELEGRAM_BASE_URL"))
	if base == "" {
		base = "https://api.telegram.org"
	}
	transport := http.DefaultTransport.(*http.Transport).Clone()
	if proxyRaw := strings.TrimSpace(os.Getenv("TELEGRAM_PROXY")); proxyRaw != "" {
		if u, err := url.Parse(proxyRaw); err == nil && (u.Scheme == "http" || u.Scheme == "https") {
			transport.Proxy = http.ProxyURL(u)
		}
	}
	return &Client{
		http:    &http.Client{Timeout: 15 * time.Second, Transport: transport},
		baseURL: strings.TrimRight(base, "/"),
		token:   token,
		chatID:  chatID,
		enabled: enabled,
	}
}

func (c *Client) Enabled() bool {
	return c != nil && c.enabled
}

const sendGap = 3 * time.Second

var (
	sendMu   sync.Mutex
	nextSend time.Time
)

func (c *Client) Send(ctx context.Context, text string) error {
	if !c.Enabled() {
		return nil
	}
	var lastErr error
	for attempt := 1; attempt <= 5; attempt++ {
		if err := waitTurn(ctx); err != nil {
			return err
		}
		retryAfter, err := c.post(ctx, text)
		if err == nil {
			return nil
		}
		lastErr = err
		if retryAfter <= 0 {
			return err
		}
		timer := time.NewTimer(retryAfter)
		select {
		case <-ctx.Done():
			timer.Stop()
			return ctx.Err()
		case <-timer.C:
		}
	}
	return lastErr
}

func waitTurn(ctx context.Context) error {
	sendMu.Lock()
	wait := time.Until(nextSend)
	if wait < 0 {
		wait = 0
	}
	nextSend = time.Now().Add(wait + sendGap)
	sendMu.Unlock()
	if wait == 0 {
		return nil
	}
	timer := time.NewTimer(wait)
	select {
	case <-ctx.Done():
		timer.Stop()
		return ctx.Err()
	case <-timer.C:
		return nil
	}
}

func (c *Client) post(ctx context.Context, text string) (time.Duration, error) {
	payload, err := json.Marshal(map[string]string{
		"chat_id": c.chatID,
		"text":    text,
	})
	if err != nil {
		return 0, err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.baseURL+"/bot"+c.token+"/sendMessage", bytes.NewReader(payload))
	if err != nil {
		return 0, err
	}
	req.Header.Set("Content-Type", "application/json")
	resp, err := c.http.Do(req)
	if err != nil {
		return 0, fmt.Errorf("telegram sendMessage: %w", err)
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	var result struct {
		OK          bool   `json:"ok"`
		Description string `json:"description"`
		ErrorCode   int    `json:"error_code"`
		Parameters  struct {
			RetryAfter int `json:"retry_after"`
		} `json:"parameters"`
	}
	_ = json.Unmarshal(body, &result)
	if result.OK {
		return 0, nil
	}
	retryAfter := time.Duration(result.Parameters.RetryAfter) * time.Second
	if result.ErrorCode == http.StatusTooManyRequests && retryAfter <= 0 {
		retryAfter = 5 * time.Second
	}
	return retryAfter, fmt.Errorf("telegram sendMessage failed (status %d, error_code %d): %s", resp.StatusCode, result.ErrorCode, result.Description)
}
