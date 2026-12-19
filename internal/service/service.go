// Package service owns the analytics worker, the asynchronous Redis cache
// writer and the periodic aggregate logger. HTTP handlers talk to this package
// through a single buffered channel, which decouples request handling from
// analytics processing.
package service

import (
	"context"
	"errors"
	"log/slog"
	"sync"
	"sync/atomic"
	"time"

	"highload-go/internal/analytics"
	"highload-go/internal/cache"
	"highload-go/internal/config"
	"highload-go/internal/metrics"
)

var (
	// ErrQueueFull is returned when the ingest channel is saturated.
	ErrQueueFull = errors.New("ingest queue is full")
	// ErrClosed is returned while the service is shutting down.
	ErrClosed = errors.New("service is shutting down")
)

const (
	ingestQueueSize = 16384
	cacheQueueSize  = 16384
	cacheBatchSize  = 512
	cacheFlushEvery = 250 * time.Millisecond
)

type ingestRequest struct {
	event analytics.Event
	reply chan ingestReply
}

type ingestReply struct {
	result analytics.Result
}

// Service is the concurrent core of the application.
type Service struct {
	cfg      config.Config
	detector *analytics.Detector
	store    *cache.Store
	logger   *slog.Logger

	ingestCh chan *ingestRequest
	cacheCh  chan cache.Record
	stopCh   chan struct{}

	started   time.Time
	startOnce sync.Once
	closeOnce sync.Once
	wg        sync.WaitGroup

	cacheEnabled bool
	cacheDrops   atomic.Uint64
}

// New creates a Service. store may be nil (cache disabled).
func New(cfg config.Config, store *cache.Store, logger *slog.Logger) *Service {
	if logger == nil {
		logger = slog.Default()
	}
	if cfg.LogInterval <= 0 {
		cfg.LogInterval = 10 * time.Second
	}
	return &Service{
		cfg:          cfg,
		detector:     analytics.NewDetector(cfg.WindowSize, cfg.ZThreshold, cfg.MinSamples),
		store:        store,
		logger:       logger,
		ingestCh:     make(chan *ingestRequest, ingestQueueSize),
		cacheCh:      make(chan cache.Record, cacheQueueSize),
		stopCh:       make(chan struct{}),
		started:      time.Now(),
		cacheEnabled: store != nil && store.Enabled(),
	}
}

// Start launches the analytics worker, the cache writer and the aggregate
// logger. It is idempotent.
func (s *Service) Start() {
	s.startOnce.Do(func() {
		if s.cacheEnabled && s.store.Healthy() {
			metrics.RedisUp.Set(1)
		} else {
			metrics.RedisUp.Set(0)
		}
		s.wg.Add(3)
		go s.workerLoop()
		go s.cacheWriterLoop()
		go s.loggerLoop()
	})
}

// Ingest sends one event to the analytics worker and waits for the result.
// The request is rejected immediately (ErrQueueFull) when the queue is full,
// providing backpressure instead of unbounded memory growth.
func (s *Service) Ingest(ctx context.Context, evt analytics.Event) (analytics.Result, error) {
	select {
	case <-s.stopCh:
		return analytics.Result{}, ErrClosed
	default:
	}

	req := &ingestRequest{event: evt, reply: make(chan ingestReply, 1)}
	select {
	case s.ingestCh <- req:
	default:
		return analytics.Result{}, ErrQueueFull
	}

	select {
	case rep := <-req.reply:
		return rep.result, nil
	case <-ctx.Done():
		return analytics.Result{}, ctx.Err()
	case <-s.stopCh:
		return analytics.Result{}, ErrClosed
	}
}

func (s *Service) workerLoop() {
	defer s.wg.Done()
	defer close(s.cacheCh)

	for {
		select {
		case req := <-s.ingestCh:
			res := s.detector.Process(req.event)

			metrics.IngestEventsTotal.Inc()
			metrics.CurrentRPS.Set(req.event.RPS)
			metrics.RollingAvg.Set(res.RollingAvg)
			metrics.AnomalyRate.Set(res.AnomalyRate)
			if res.Anomaly {
				metrics.AnomaliesTotal.Inc()
			}

			if s.cacheEnabled {
				rec := cache.Record{Event: req.event, Result: res}
				select {
				case s.cacheCh <- rec:
				default:
					metrics.CacheDroppedTotal.Inc()
					s.cacheDrops.Add(1)
				}
			}

			req.reply <- ingestReply{result: res}
		case <-s.stopCh:
			return
		}
	}
}

func (s *Service) cacheWriterLoop() {
	defer s.wg.Done()

	ticker := time.NewTicker(cacheFlushEvery)
	defer ticker.Stop()

	batch := make([]cache.Record, 0, cacheBatchSize)
	consecutiveErrors := 0

	flush := func() {
		if len(batch) == 0 || !s.cacheEnabled {
			batch = batch[:0]
			return
		}
		ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
		err := s.store.SaveBatch(ctx, batch)
		cancel()
		if err != nil {
			metrics.RedisErrorsTotal.Inc()
			metrics.RedisUp.Set(0)
			consecutiveErrors++
			// Rate-limit warning logs so a long Redis outage cannot flood the log.
			if consecutiveErrors == 1 || consecutiveErrors%20 == 0 {
				s.logger.Warn("redis cache write failed; continuing in degraded mode",
					"error", err, "batch_size", len(batch), "consecutive_errors", consecutiveErrors)
			}
		} else {
			metrics.RedisUp.Set(1)
			metrics.CacheEventsTotal.Add(float64(len(batch)))
			if consecutiveErrors > 0 {
				s.logger.Info("redis cache recovered", "consecutive_errors", consecutiveErrors)
			}
			consecutiveErrors = 0
		}
		batch = batch[:0]
	}

	for {
		select {
		case rec, ok := <-s.cacheCh:
			if !ok {
				flush()
				return
			}
			batch = append(batch, rec)
			if len(batch) >= cacheBatchSize {
				flush()
			}
		case <-ticker.C:
			flush()
		}
	}
}

func (s *Service) loggerLoop() {
	defer s.wg.Done()
	ticker := time.NewTicker(s.cfg.LogInterval)
	defer ticker.Stop()

	for {
		select {
		case <-ticker.C:
			snap := s.detector.Snapshot()
			s.logger.Info("aggregate",
				"rolling_avg", snap.RollingAvg,
				"current_rps", snap.CurrentRPS,
				"samples", snap.Samples,
				"anomaly_rate", snap.AnomalyRate,
				"anomalies_total", snap.TotalAnomalies,
				"events_total", snap.TotalEvents,
				"queue_len", len(s.ingestCh),
				"cache_enabled", s.cacheEnabled,
				"cache_healthy", s.CacheHealthy(),
				"cache_dropped", s.cacheDrops.Load(),
			)
		case <-s.stopCh:
			return
		}
	}
}

// Snapshot returns a thread-safe snapshot of the analytics state.
func (s *Service) Snapshot() analytics.Snapshot { return s.detector.Snapshot() }

// CacheEnabled reports whether Redis was configured.
func (s *Service) CacheEnabled() bool { return s.cacheEnabled }

// CacheHealthy reports the last known Redis health.
func (s *Service) CacheHealthy() bool { return s.cacheEnabled && s.store.Healthy() }

// Uptime returns the time elapsed since the service was constructed.
func (s *Service) Uptime() time.Duration { return time.Since(s.started) }

// Close performs a graceful shutdown: it signals all goroutines, waits for the
// worker and cache writer to finish, and closes the Redis client. It is safe to
// call more than once.
func (s *Service) Close() {
	s.closeOnce.Do(func() {
		close(s.stopCh)
		s.wg.Wait()
		if s.store != nil {
			_ = s.store.Close()
		}
	})
}
