// Package cache implements the optional Redis cache. The service is fully
// functional without Redis: failures only flip the health flag and increment a
// metric, while ingest continues in memory (graceful degradation).
package cache

import (
	"context"
	"encoding/json"
	"fmt"
	"sync/atomic"
	"time"

	"github.com/redis/go-redis/v9"

	"highload-go/internal/analytics"
)

const (
	// EventsKey is a Redis list with the most recent events (newest at the tail).
	EventsKey = "highload:events"
	// AnalysisKey stores the latest lightweight aggregate as JSON.
	AnalysisKey = "highload:analysis"
)

// Record couples one processed event with its analytics result.
type Record struct {
	Event  analytics.Event  `json:"event"`
	Result analytics.Result `json:"result"`
}

// Aggregate is the compact state persisted under AnalysisKey.
type Aggregate struct {
	UpdatedAt      time.Time `json:"updated_at"`
	RollingAvg     float64   `json:"rolling_avg"`
	CurrentRPS     float64   `json:"current_rps"`
	ForecastNext   float64   `json:"forecast_next"`
	AnomalyRate    float64   `json:"anomaly_rate"`
	Samples        int       `json:"samples"`
	TotalEvents    uint64    `json:"total_events"`
	TotalAnomalies uint64    `json:"total_anomalies"`
}

// Store wraps a go-redis client with health tracking and batched writes.
type Store struct {
	client      *redis.Client
	enabled     bool
	healthy     atomic.Bool
	eventsKey   string
	analysisKey string
	maxEvents   int64
	ttl         time.Duration
}

// NewStore creates the client and performs one initial PING with a short
// timeout. A non-nil error means Redis is currently unreachable, but the
// returned Store is still valid and can recover later; callers should log the
// error and continue in degraded mode.
func NewStore(addr, password string, db int, ttl time.Duration, maxEvents int64) (*Store, error) {
	if maxEvents < 1 {
		maxEvents = 50
	}
	if ttl <= 0 {
		ttl = time.Hour
	}
	s := &Store{
		enabled:     addr != "",
		eventsKey:   EventsKey,
		analysisKey: AnalysisKey,
		maxEvents:   maxEvents,
		ttl:         ttl,
	}
	if !s.enabled {
		return s, nil
	}
	s.client = redis.NewClient(&redis.Options{
		Addr:         addr,
		Password:     password,
		DB:           db,
		DialTimeout:  400 * time.Millisecond,
		ReadTimeout:  400 * time.Millisecond,
		WriteTimeout: 400 * time.Millisecond,
		PoolTimeout:  400 * time.Millisecond,
		MaxRetries:   0,
		PoolSize:     32,
		MinIdleConns: 4,
	})
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	if err := s.client.Ping(ctx).Err(); err != nil {
		s.healthy.Store(false)
		return s, fmt.Errorf("redis ping %s: %w", addr, err)
	}
	s.healthy.Store(true)
	return s, nil
}

// Enabled reports whether a Redis address was configured.
func (s *Store) Enabled() bool { return s != nil && s.enabled }

// Healthy reports the result of the most recent Redis operation.
func (s *Store) Healthy() bool { return s != nil && s.healthy.Load() }

// SaveBatch writes events to the capped Redis list and updates the aggregate
// via one pipeline. A failed operation marks the cache unhealthy; the caller
// decides how to log and meter it.
func (s *Store) SaveBatch(ctx context.Context, records []Record) error {
	if s == nil || !s.enabled || len(records) == 0 {
		return nil
	}
	pipe := s.client.Pipeline()
	for _, rec := range records {
		payload, err := json.Marshal(rec.Event)
		if err != nil {
			continue
		}
		pipe.RPush(ctx, s.eventsKey, payload)
	}
	// Keep only the newest maxEvents entries (RPUSH appends at the tail).
	pipe.LTrim(ctx, s.eventsKey, -s.maxEvents, -1)
	pipe.Expire(ctx, s.eventsKey, s.ttl)

	last := records[len(records)-1]
	agg := Aggregate{
		UpdatedAt:      time.Now().UTC(),
		RollingAvg:     last.Result.RollingAvg,
		CurrentRPS:     last.Event.RPS,
		ForecastNext:   last.Result.RollingAvg,
		AnomalyRate:    last.Result.AnomalyRate,
		Samples:        last.Result.Samples,
		TotalEvents:    last.Result.TotalEvents,
		TotalAnomalies: last.Result.TotalAnomalies,
	}
	aggPayload, err := json.Marshal(agg)
	if err != nil {
		s.healthy.Store(false)
		return fmt.Errorf("marshal aggregate: %w", err)
	}
	pipe.Set(ctx, s.analysisKey, aggPayload, s.ttl)

	if _, err := pipe.Exec(ctx); err != nil {
		s.healthy.Store(false)
		return err
	}
	s.healthy.Store(true)
	return nil
}

// Close releases the Redis connection pool.
func (s *Store) Close() error {
	if s == nil || s.client == nil {
		return nil
	}
	err := s.client.Close()
	s.healthy.Store(false)
	return err
}
