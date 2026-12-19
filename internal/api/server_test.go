package api

import (
	"encoding/json"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"highload-go/internal/config"
	"highload-go/internal/service"
)

func newTestServer(t *testing.T) *httptest.Server {
	t.Helper()
	cfg := config.Config{
		Port:            "0",
		PprofEnabled:    false,
		RedisAddr:       "",
		WindowSize:      50,
		ZThreshold:      2.0,
		MinSamples:      10,
		CacheEvents:     50,
		CacheTTL:        time.Hour,
		LogInterval:     time.Hour,
		ShutdownTimeout: time.Second,
		Instance:        "test-instance",
		Version:         "test",
	}
	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	svc := service.New(cfg, nil, logger)
	svc.Start()
	srv := NewServer(cfg, svc, logger)
	ts := httptest.NewServer(srv.Handler())
	t.Cleanup(func() {
		ts.Close()
		svc.Close()
	})
	return ts
}

func doJSON(t *testing.T, client *http.Client, method, url, body, contentType string) (*http.Response, []byte) {
	t.Helper()
	req, err := http.NewRequest(method, url, strings.NewReader(body))
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	if contentType != "" {
		req.Header.Set("Content-Type", contentType)
	}
	resp, err := client.Do(req)
	if err != nil {
		t.Fatalf("%s %s: %v", method, url, err)
	}
	defer resp.Body.Close()
	payload, err := io.ReadAll(resp.Body)
	if err != nil {
		t.Fatalf("read body: %v", err)
	}
	return resp, payload
}

func TestIngestAnalyzeHealthAndMetrics(t *testing.T) {
	ts := newTestServer(t)
	client := &http.Client{Timeout: 2 * time.Second}

	// 25 baseline samples (alternating 100/102 => mean 101, small stddev).
	for i := 0; i < 25; i++ {
		rps := 100.0
		if i%2 == 1 {
			rps = 102.0
		}
		body := fmt.Sprintf(`{"timestamp":%d,"cpu":40,"rps":%.1f}`, time.Now().Unix(), rps)
		resp, payload := doJSON(t, client, http.MethodPost, ts.URL+"/ingest", body, "application/json")
		if resp.StatusCode != http.StatusOK {
			t.Fatalf("baseline ingest %d status = %d body=%s", i, resp.StatusCode, payload)
		}
	}

	// One clear spike; the z-score must be far above 2 sigma.
	resp, payload := doJSON(t, client, http.MethodPost, ts.URL+"/ingest",
		`{"timestamp":"`+time.Now().UTC().Format(time.RFC3339Nano)+`","cpu":85,"rps":300}`,
		"application/json")
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("spike ingest status = %d body=%s", resp.StatusCode, payload)
	}
	var ingest struct {
		Status         string  `json:"status"`
		Anomaly        bool    `json:"anomaly"`
		ZScore         float64 `json:"z_score"`
		RollingAvg     float64 `json:"rolling_avg"`
		TotalAnomalies uint64  `json:"total_anomalies"`
	}
	if err := json.Unmarshal(payload, &ingest); err != nil {
		t.Fatalf("decode ingest response: %v body=%s", err, payload)
	}
	if ingest.Status != "accepted" || !ingest.Anomaly || ingest.ZScore <= 2 || ingest.RollingAvg <= 0 || ingest.TotalAnomalies != 1 {
		t.Fatalf("unexpected spike response: %+v body=%s", ingest, payload)
	}

	resp, payload = doJSON(t, client, http.MethodGet, ts.URL+"/analyze", "", "")
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("analyze status = %d body=%s", resp.StatusCode, payload)
	}
	var analyze map[string]any
	if err := json.Unmarshal(payload, &analyze); err != nil {
		t.Fatalf("decode analyze: %v body=%s", err, payload)
	}
	if analyze["service"] != "go-service" || analyze["samples"].(float64) != 26 {
		t.Fatalf("unexpected analyze response: %s", payload)
	}
	if analyze["total_anomalies"].(float64) < 1 {
		t.Fatalf("anomalies not counted: %s", payload)
	}
	if len(analyze["recent_anomalies"].([]any)) == 0 {
		t.Fatalf("recent_anomalies is empty: %s", payload)
	}
	cache, ok := analyze["cache"].(map[string]any)
	if !ok || cache["enabled"] != false || cache["healthy"] != false {
		t.Fatalf("unexpected cache status: %s", payload)
	}

	for _, path := range []string{"/healthz", "/readyz"} {
		resp, payload = doJSON(t, client, http.MethodGet, ts.URL+path, "", "")
		if resp.StatusCode != http.StatusOK {
			t.Fatalf("%s status = %d body=%s", path, resp.StatusCode, payload)
		}
		var health struct {
			Status   string `json:"status"`
			Degraded bool   `json:"degraded"`
		}
		if err := json.Unmarshal(payload, &health); err != nil || health.Status != "ok" || health.Degraded {
			t.Fatalf("%s unexpected body: %s", path, payload)
		}
	}

	resp, payload = doJSON(t, client, http.MethodGet, ts.URL+"/metrics", "", "")
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("metrics status = %d", resp.StatusCode)
	}
	body := string(payload)
	for _, metric := range []string{
		"http_requests_total", "request_duration_seconds_bucket", "anomalies_total",
		"anomaly_rate", "current_rps", "rolling_avg", "redis_up",
	} {
		if !strings.Contains(body, metric) {
			t.Fatalf("metric %q missing from /metrics output", metric)
		}
	}
}

func TestValidationAndRouting(t *testing.T) {
	ts := newTestServer(t)
	client := &http.Client{Timeout: 2 * time.Second}

	cases := []struct {
		name        string
		body        string
		contentType string
		wantStatus  int
	}{
		{"missing fields", `{}`, "application/json", http.StatusBadRequest},
		{"unknown field", `{"cpu":10,"rps":100,"extra":1}`, "application/json", http.StatusBadRequest},
		{"cpu too high", `{"cpu":101,"rps":100}`, "application/json", http.StatusBadRequest},
		{"cpu negative", `{"cpu":-1,"rps":100}`, "application/json", http.StatusBadRequest},
		{"rps negative", `{"cpu":10,"rps":-1}`, "application/json", http.StatusBadRequest},
		{"malformed json", `{"cpu":`, "application/json", http.StatusBadRequest},
		{"wrong type", `{"cpu":"high","rps":100}`, "application/json", http.StatusBadRequest},
		{"two objects", `{"cpu":10,"rps":100}{"cpu":11,"rps":101}`, "application/json", http.StatusBadRequest},
		{"wrong content type", `{"cpu":10,"rps":100}`, "text/plain", http.StatusUnsupportedMediaType},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			resp, payload := doJSON(t, client, http.MethodPost, ts.URL+"/ingest", tc.body, tc.contentType)
			if resp.StatusCode != tc.wantStatus {
				t.Fatalf("status = %d, want %d, body=%s", resp.StatusCode, tc.wantStatus, payload)
			}
			if resp.StatusCode >= 400 {
				var errBody map[string]string
				if err := json.Unmarshal(payload, &errBody); err != nil {
					t.Fatalf("error body is not JSON: %v body=%s", err, payload)
				}
				if errBody["status"] != "error" || errBody["error"] == "" {
					t.Fatalf("unexpected error body: %s", payload)
				}
			}
		})
	}

	resp, _ := doJSON(t, client, http.MethodGet, ts.URL+"/ingest", "", "")
	if resp.StatusCode != http.StatusMethodNotAllowed {
		t.Fatalf("GET /ingest status = %d, want 405", resp.StatusCode)
	}
	resp, _ = doJSON(t, client, http.MethodGet, ts.URL+"/does-not-exist", "", "")
	if resp.StatusCode != http.StatusNotFound {
		t.Fatalf("unknown route status = %d, want 404", resp.StatusCode)
	}
}

func TestTimestampFormats(t *testing.T) {
	ts := newTestServer(t)
	client := &http.Client{Timeout: 2 * time.Second}

	wantTime := time.Date(2026, 1, 2, 3, 4, 5, 0, time.UTC)
	payloads := []string{
		`{"timestamp":"2026-01-02T03:04:05Z","cpu":10,"rps":100}`,
		`{"timestamp":1767323045,"cpu":10,"rps":100}`,
		`{"timestamp":1767323045000,"cpu":10,"rps":100}`,
		`{"timestamp":"1767323045","cpu":10,"rps":100}`,
	}
	for _, body := range payloads {
		resp, payload := doJSON(t, client, http.MethodPost, ts.URL+"/ingest", body, "application/json")
		if resp.StatusCode != http.StatusOK {
			t.Fatalf("body %s => status %d: %s", body, resp.StatusCode, payload)
		}
		var decoded struct {
			Timestamp time.Time `json:"timestamp"`
		}
		if err := json.Unmarshal(payload, &decoded); err != nil {
			t.Fatalf("decode: %v", err)
		}
		if !decoded.Timestamp.Equal(wantTime) {
			t.Fatalf("body %s => timestamp %s, want %s", body, decoded.Timestamp, wantTime)
		}
	}

	// Missing timestamp defaults to now (must not be zero and must be close to now).
	resp, payload := doJSON(t, client, http.MethodPost, ts.URL+"/ingest", `{"cpu":10,"rps":100}`, "application/json")
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("missing timestamp status = %d: %s", resp.StatusCode, payload)
	}
	var decoded struct {
		Timestamp time.Time `json:"timestamp"`
	}
	if err := json.Unmarshal(payload, &decoded); err != nil {
		t.Fatalf("decode: %v", err)
	}
	if delta := time.Since(decoded.Timestamp); delta < -time.Minute || delta > time.Minute {
		t.Fatalf("default timestamp is not close to now: %s", decoded.Timestamp)
	}
}
