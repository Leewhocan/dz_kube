// Package api implements the HTTP surface: POST /ingest, GET /analyze,
// GET /metrics, GET /healthz and GET /readyz, plus Prometheus instrumentation.
package api

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"math"
	"net/http"
	"strconv"
	"strings"
	"time"

	"github.com/prometheus/client_golang/prometheus/promhttp"

	"highload-go/internal/analytics"
	"highload-go/internal/config"
	"highload-go/internal/metrics"
	"highload-go/internal/service"
)

const maxBodyBytes = 1 << 20

// Server owns the HTTP mux and its middleware.
type Server struct {
	cfg     config.Config
	svc     *service.Service
	logger  *slog.Logger
	handler http.Handler
}

// NewServer builds the routes and wraps them with metrics middleware.
func NewServer(cfg config.Config, svc *service.Service, logger *slog.Logger) *Server {
	if logger == nil {
		logger = slog.Default()
	}
	s := &Server{cfg: cfg, svc: svc, logger: logger}

	mux := http.NewServeMux()
	mux.HandleFunc("POST /ingest", s.handleIngest)
	mux.HandleFunc("GET /analyze", s.handleAnalyze)
	mux.HandleFunc("GET /metrics", s.handleMetrics)
	mux.HandleFunc("GET /healthz", s.handleHealth)
	mux.HandleFunc("GET /readyz", s.handleHealth)

	s.handler = s.withMetrics(mux)
	return s
}

// Handler returns the fully instrumented HTTP handler.
func (s *Server) Handler() http.Handler { return s.handler }

func (s *Server) withMetrics(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		rec := &statusRecorder{ResponseWriter: w, status: http.StatusOK}
		next.ServeHTTP(rec, r)

		route := r.Pattern
		if route == "" {
			route = "unmatched"
		} else if _, path, ok := strings.Cut(route, " "); ok {
			route = path
		}
		metrics.HTTPRequestsTotal.WithLabelValues(r.Method, route, strconv.Itoa(rec.status)).Inc()
		metrics.RequestDurationSeconds.WithLabelValues(r.Method, route).Observe(time.Since(start).Seconds())
		if rec.status >= http.StatusInternalServerError {
			s.logger.Error("http request failed", "method", r.Method, "route", route, "status", rec.status)
		}
	})
}

// statusRecorder captures the status code for metrics. Unwrap keeps
// http.ResponseController working with the underlying writer.
type statusRecorder struct {
	http.ResponseWriter
	status int
	wrote  bool
}

func (r *statusRecorder) WriteHeader(code int) {
	if r.wrote {
		return
	}
	r.status = code
	r.wrote = true
	r.ResponseWriter.WriteHeader(code)
}

func (r *statusRecorder) Write(p []byte) (int, error) {
	if !r.wrote {
		r.WriteHeader(http.StatusOK)
	}
	return r.ResponseWriter.Write(p)
}

func (r *statusRecorder) Unwrap() http.ResponseWriter { return r.ResponseWriter }

type ingestPayload struct {
	Timestamp json.RawMessage `json:"timestamp"`
	CPU       *float64        `json:"cpu"`
	RPS       *float64        `json:"rps"`
}

type ingestResponse struct {
	Status    string    `json:"status"`
	Timestamp time.Time `json:"timestamp"`
	CPU       float64   `json:"cpu"`
	RPS       float64   `json:"rps"`
	analytics.Result
}

type cacheStatus struct {
	Enabled bool `json:"enabled"`
	Healthy bool `json:"healthy"`
}

type analyzeResponse struct {
	Service       string      `json:"service"`
	Version       string      `json:"version"`
	Instance      string      `json:"instance"`
	UptimeSeconds float64     `json:"uptime_seconds"`
	Cache         cacheStatus `json:"cache"`
	analytics.Snapshot
}

type healthResponse struct {
	Status        string      `json:"status"`
	Degraded      bool        `json:"degraded"`
	Version       string      `json:"version"`
	Instance      string      `json:"instance"`
	UptimeSeconds float64     `json:"uptime_seconds"`
	Cache         cacheStatus `json:"cache"`
}

func (s *Server) handleIngest(w http.ResponseWriter, r *http.Request) {
	if ct := r.Header.Get("Content-Type"); ct != "" && !strings.HasPrefix(strings.ToLower(strings.TrimSpace(ct)), "application/json") {
		writeError(w, http.StatusUnsupportedMediaType, "Content-Type must be application/json")
		return
	}

	r.Body = http.MaxBytesReader(w, r.Body, maxBodyBytes)
	dec := json.NewDecoder(r.Body)
	dec.DisallowUnknownFields()

	var payload ingestPayload
	if err := dec.Decode(&payload); err != nil {
		var maxErr *http.MaxBytesError
		if errors.As(err, &maxErr) {
			writeError(w, http.StatusRequestEntityTooLarge, fmt.Sprintf("request body exceeds %d bytes", maxBodyBytes))
			return
		}
		writeError(w, http.StatusBadRequest, "invalid JSON body: "+err.Error())
		return
	}
	if err := ensureEOF(dec); err != nil {
		writeError(w, http.StatusBadRequest, err.Error())
		return
	}

	evt, err := payload.toEvent(time.Now().UTC())
	if err != nil {
		writeError(w, http.StatusBadRequest, err.Error())
		return
	}

	result, err := s.svc.Ingest(r.Context(), evt)
	if err != nil {
		switch {
		case errors.Is(err, service.ErrQueueFull):
			w.Header().Set("Retry-After", "1")
			writeError(w, http.StatusServiceUnavailable, "ingest queue is full; retry later")
		case errors.Is(err, service.ErrClosed):
			writeError(w, http.StatusServiceUnavailable, "service is shutting down")
		case errors.Is(err, context.Canceled), errors.Is(err, context.DeadlineExceeded):
			writeError(w, http.StatusServiceUnavailable, "request canceled or timed out")
		default:
			s.logger.Error("ingest failed", "error", err)
			writeError(w, http.StatusInternalServerError, "internal error")
		}
		return
	}

	writeJSON(w, http.StatusOK, ingestResponse{
		Status:    "accepted",
		Timestamp: evt.Timestamp,
		CPU:       evt.CPU,
		RPS:       evt.RPS,
		Result:    result,
	})
}

func (s *Server) handleAnalyze(w http.ResponseWriter, _ *http.Request) {
	writeJSON(w, http.StatusOK, analyzeResponse{
		Service:       "go-service",
		Version:       s.cfg.Version,
		Instance:      s.cfg.Instance,
		UptimeSeconds: s.svc.Uptime().Seconds(),
		Cache: cacheStatus{
			Enabled: s.svc.CacheEnabled(),
			Healthy: s.svc.CacheHealthy(),
		},
		Snapshot: s.svc.Snapshot(),
	})
}

func (s *Server) handleHealth(w http.ResponseWriter, _ *http.Request) {
	cacheEnabled := s.svc.CacheEnabled()
	cacheHealthy := s.svc.CacheHealthy()
	degraded := cacheEnabled && !cacheHealthy
	status := "ok"
	if degraded {
		status = "degraded"
	}
	writeJSON(w, http.StatusOK, healthResponse{
		Status:        status,
		Degraded:      degraded,
		Version:       s.cfg.Version,
		Instance:      s.cfg.Instance,
		UptimeSeconds: s.svc.Uptime().Seconds(),
		Cache: cacheStatus{
			Enabled: cacheEnabled,
			Healthy: cacheHealthy,
		},
	})
}

func (s *Server) handleMetrics(w http.ResponseWriter, r *http.Request) {
	promhttp.Handler().ServeHTTP(w, r)
}

func (p ingestPayload) toEvent(now time.Time) (analytics.Event, error) {
	if p.CPU == nil {
		return analytics.Event{}, errors.New("field 'cpu' is required")
	}
	if p.RPS == nil {
		return analytics.Event{}, errors.New("field 'rps' is required")
	}
	cpu, rps := *p.CPU, *p.RPS
	if math.IsNaN(cpu) || math.IsInf(cpu, 0) {
		return analytics.Event{}, errors.New("field 'cpu' must be a finite number")
	}
	if math.IsNaN(rps) || math.IsInf(rps, 0) {
		return analytics.Event{}, errors.New("field 'rps' must be a finite number")
	}
	if cpu < 0 || cpu > 100 {
		return analytics.Event{}, errors.New("field 'cpu' must be between 0 and 100")
	}
	if rps < 0 || rps > 1e9 {
		return analytics.Event{}, errors.New("field 'rps' must be between 0 and 1e9")
	}
	ts, err := parseTimestamp(p.Timestamp, now)
	if err != nil {
		return analytics.Event{}, err
	}
	return analytics.Event{Timestamp: ts, CPU: cpu, RPS: rps}, nil
}

// parseTimestamp accepts an RFC3339 string, a numeric Unix timestamp in seconds
// (or milliseconds when the value is >= 1e11), a quoted number, or nothing.
// A missing/null/zero timestamp is replaced with now.
func parseTimestamp(raw json.RawMessage, now time.Time) (time.Time, error) {
	if len(raw) == 0 || string(raw) == "null" {
		return now, nil
	}

	var s string
	if err := json.Unmarshal(raw, &s); err == nil {
		s = strings.TrimSpace(s)
		if s == "" {
			return now, nil
		}
		if t, err := time.Parse(time.RFC3339Nano, s); err == nil {
			return t.UTC(), nil
		}
		f, err := strconv.ParseFloat(s, 64)
		if err != nil {
			return time.Time{}, errors.New("field 'timestamp' must be RFC3339 or a Unix timestamp")
		}
		return unixToTime(f, now)
	}

	var n json.Number
	if err := json.Unmarshal(raw, &n); err == nil {
		f, err := strconv.ParseFloat(n.String(), 64)
		if err != nil {
			return time.Time{}, errors.New("field 'timestamp' must be numeric or RFC3339")
		}
		return unixToTime(f, now)
	}
	return time.Time{}, errors.New("field 'timestamp' must be numeric or RFC3339")
}

func unixToTime(f float64, now time.Time) (time.Time, error) {
	if math.IsNaN(f) || math.IsInf(f, 0) || math.Abs(f) > 1e15 {
		return time.Time{}, errors.New("field 'timestamp' is out of range")
	}
	if f == 0 {
		return now, nil
	}
	if math.Abs(f) >= 1e11 { // milliseconds
		f /= 1000
	}
	sec := math.Floor(f)
	nsec := math.Round((f - sec) * 1e9)
	return time.Unix(int64(sec), int64(nsec)).UTC(), nil
}

func ensureEOF(dec *json.Decoder) error {
	var extra any
	err := dec.Decode(&extra)
	if err == io.EOF {
		return nil
	}
	if err == nil {
		return errors.New("request body must contain exactly one JSON object")
	}
	return errors.New("invalid trailing data: " + err.Error())
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func writeError(w http.ResponseWriter, status int, message string) {
	writeJSON(w, status, map[string]string{"status": "error", "error": message})
}
