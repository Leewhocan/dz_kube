// Package metrics registers the Prometheus metrics exported by the service.
// Metric names intentionally match the names required by the assignment.
package metrics

import "github.com/prometheus/client_golang/prometheus"

var (
	// HTTPRequestsTotal counts HTTP requests by method, normalized route and status.
	HTTPRequestsTotal = prometheus.NewCounterVec(prometheus.CounterOpts{
		Name: "http_requests_total",
		Help: "Total number of HTTP requests processed, partitioned by method, route and status code.",
	}, []string{"method", "route", "status"})

	// RequestDurationSeconds is the latency histogram of all HTTP requests.
	RequestDurationSeconds = prometheus.NewHistogramVec(prometheus.HistogramOpts{
		Name:    "request_duration_seconds",
		Help:    "HTTP request latency in seconds, partitioned by method and normalized route.",
		Buckets: []float64{0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5},
	}, []string{"method", "route"})

	// AnomaliesTotal counts z-score anomalies across all pods.
	AnomaliesTotal = prometheus.NewCounter(prometheus.CounterOpts{
		Name: "anomalies_total",
		Help: "Total number of z-score anomalies detected.",
	})

	// AnomalyRate is the fraction of anomalous samples in the current ring buffer (0..1).
	AnomalyRate = prometheus.NewGauge(prometheus.GaugeOpts{
		Name: "anomaly_rate",
		Help: "Fraction (0..1) of anomalous samples in the current analysis window.",
	})

	// CurrentRPS is the last ingested RPS value.
	CurrentRPS = prometheus.NewGauge(prometheus.GaugeOpts{
		Name: "current_rps",
		Help: "Last ingested requests-per-second value.",
	})

	// RollingAvg is the rolling average of RPS over the current ring buffer.
	RollingAvg = prometheus.NewGauge(prometheus.GaugeOpts{
		Name: "rolling_avg",
		Help: "Rolling average of RPS over the analysis window.",
	})

	// IngestEventsTotal counts accepted /ingest events.
	IngestEventsTotal = prometheus.NewCounter(prometheus.CounterOpts{
		Name: "ingest_events_total",
		Help: "Total number of telemetry events accepted by the analytics worker.",
	})

	// RedisUp reports whether the most recent Redis interaction succeeded.
	RedisUp = prometheus.NewGauge(prometheus.GaugeOpts{
		Name: "redis_up",
		Help: "1 if the Redis cache is enabled and the last operation succeeded, else 0.",
	})

	// RedisErrorsTotal counts failed Redis cache writes.
	RedisErrorsTotal = prometheus.NewCounter(prometheus.CounterOpts{
		Name: "redis_errors_total",
		Help: "Total number of failed Redis cache operations.",
	})

	// CacheEventsTotal counts events successfully flushed to Redis.
	CacheEventsTotal = prometheus.NewCounter(prometheus.CounterOpts{
		Name: "cache_events_total",
		Help: "Total number of events successfully written to the Redis cache.",
	})

	// CacheDroppedTotal counts cache records dropped because the cache queue was full.
	CacheDroppedTotal = prometheus.NewCounter(prometheus.CounterOpts{
		Name: "cache_dropped_total",
		Help: "Total number of cache records dropped due to a full asynchronous queue.",
	})

	// BuildInfo exposes the version and pod instance as a one-hot gauge.
	BuildInfo = prometheus.NewGaugeVec(prometheus.GaugeOpts{
		Name: "go_service_build_info",
		Help: "Build information for the go-service process.",
	}, []string{"version", "instance"})
)

func init() {
	prometheus.MustRegister(
		HTTPRequestsTotal,
		RequestDurationSeconds,
		AnomaliesTotal,
		AnomalyRate,
		CurrentRPS,
		RollingAvg,
		IngestEventsTotal,
		RedisUp,
		RedisErrorsTotal,
		CacheEventsTotal,
		CacheDroppedTotal,
		BuildInfo,
	)
}

// SetBuildInfo publishes the version/instance labels of this process.
func SetBuildInfo(version, instance string) {
	BuildInfo.WithLabelValues(version, instance).Set(1)
}
