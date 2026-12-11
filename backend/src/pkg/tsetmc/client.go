package tsetmc

import (
	"context"
	"crypto/tls"
	"fmt"
	"io"
	"net"
	"net/http"
	"strings"
	"sync"
	"time"
)

const (
	BaseURL   = "https://cdn.tsetmc.com/api"
	Host      = "cdn.tsetmc.com"
	StableIP  = "46.102.143.218"
	UserAgent = "tsetmc-options-platform/0.1 (student project; optick-lab)"
)

var blockSignatures = []string{"cloudflare", "access denied", "ip blocked", "captcha", "waf"}

type Result struct {
	Status      int
	Body        []byte
	ContentType string
	URL         string
	Blocked     bool
}

var (
	mu     sync.Mutex
	lastAt time.Time
	minGap = 8 * time.Second
	client = newPinnedClient()
)

func newPinnedClient() *http.Client {
	dialer := &net.Dialer{Timeout: 12 * time.Second, KeepAlive: 30 * time.Second}
	transport := &http.Transport{
		Proxy: http.ProxyFromEnvironment,
		DialContext: func(ctx context.Context, network, addr string) (net.Conn, error) {
			host, port, err := net.SplitHostPort(addr)
			if err != nil {
				return nil, err
			}
			if host == Host || host == StableIP {
				addr = net.JoinHostPort(StableIP, port)
			}
			return dialer.DialContext(ctx, network, addr)
		},
		TLSClientConfig:       &tls.Config{ServerName: Host, MinVersion: tls.VersionTLS12},
		TLSHandshakeTimeout:   15 * time.Second,
		ResponseHeaderTimeout: 30 * time.Second,
		IdleConnTimeout:       60 * time.Second,
		ForceAttemptHTTP2:     false,
	}
	return &http.Client{Timeout: 45 * time.Second, Transport: transport}
}

func Fetch(ctx context.Context, path string) (*Result, error) {
	return FetchGap(ctx, path, minGap)
}

// FetchGap is Fetch with a caller-chosen minimum gap since the previous TSETMC call.
// A gap of 0 still serializes on the shared client lock.
func FetchGap(ctx context.Context, path string, gap time.Duration) (*Result, error) {
	mu.Lock()
	defer mu.Unlock()

	if wait := gap - time.Since(lastAt); wait > 0 && !lastAt.IsZero() {
		timer := time.NewTimer(wait)
		select {
		case <-ctx.Done():
			timer.Stop()
			return nil, ctx.Err()
		case <-timer.C:
		}
	}

	var lastErr error
	for attempt := 1; attempt <= 4; attempt++ {
		if attempt > 1 {
			backoff := time.Duration(1<<uint(attempt-1)) * time.Second
			timer := time.NewTimer(backoff)
			select {
			case <-ctx.Done():
				timer.Stop()
				return nil, ctx.Err()
			case <-timer.C:
			}
		}

		res, err := doOnce(ctx, path)
		lastAt = time.Now()
		if res != nil && res.Blocked {
			return res, fmt.Errorf("BLOCKED — stop and notify mentor")
		}
		if err == nil && res != nil && res.Status < 500 {
			return res, nil
		}
		if err != nil {
			lastErr = err
			if !isRetryable(err) {
				return nil, err
			}
			continue
		}
		lastErr = fmt.Errorf("http %d from TSETMC", res.Status)
	}
	return nil, lastErr
}

func doOnce(ctx context.Context, path string) (*Result, error) {
	url := BaseURL + path
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return nil, err
	}
	req.Host = Host
	req.Header.Set("User-Agent", UserAgent)
	req.Header.Set("Accept", "application/json")
	req.Header.Set("Connection", "close")

	resp, err := client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	body, err := io.ReadAll(io.LimitReader(resp.Body, 32<<20))
	if err != nil {
		return nil, err
	}

	result := &Result{
		Status:      resp.StatusCode,
		Body:        body,
		ContentType: resp.Header.Get("Content-Type"),
		URL:         url,
		Blocked:     isBlocked(resp.StatusCode, string(body)),
	}
	return result, nil
}

func isRetryable(err error) bool {
	if err == nil {
		return false
	}
	msg := strings.ToLower(err.Error())
	return strings.Contains(msg, "timeout") ||
		strings.Contains(msg, "tls") ||
		strings.Contains(msg, "connection") ||
		strings.Contains(msg, "reset") ||
		strings.Contains(msg, "eof") ||
		strings.Contains(msg, "temporary")
}

func isBlocked(status int, body string) bool {
	if status == http.StatusForbidden || status == http.StatusTooManyRequests {
		return true
	}
	lower := strings.ToLower(body)
	for _, sig := range blockSignatures {
		if strings.Contains(lower, sig) {
			return true
		}
	}
	return false
}
