package analytics

import (
	"math"
	"sync"
	"time"
)

// zeroStdDeviationZ is used as a finite stand-in for z=+inf when the baseline
// window is perfectly constant but the new sample differs from it. Returning a
// finite number keeps JSON responses and Prometheus labels valid.
const zeroStdDeviationZ = 1000.0

// Anomaly describes one z-score outlier.
type Anomaly struct {
	Timestamp time.Time `json:"timestamp"`
	Value     float64   `json:"value"`
	Mean      float64   `json:"mean"`
	StdDev    float64   `json:"std_dev"`
	ZScore    float64   `json:"z_score"`
	Direction string    `json:"direction"`
}

// Result is the outcome of processing one event.
type Result struct {
	Anomaly        bool    `json:"anomaly"`
	ZScore         float64 `json:"z_score"`
	WindowMean     float64 `json:"window_mean"`
	WindowStdDev   float64 `json:"window_std_dev"`
	Forecast       float64 `json:"forecast"`
	RollingAvg     float64 `json:"rolling_avg"`
	Samples        int     `json:"samples"`
	AnomalyRate    float64 `json:"anomaly_rate"`
	TotalEvents    uint64  `json:"total_events"`
	TotalAnomalies uint64  `json:"total_anomalies"`
}

// Statistics summarizes the current RPS window.
type Statistics struct {
	Mean   float64 `json:"mean"`
	StdDev float64 `json:"std_dev"`
	Min    float64 `json:"min"`
	Max    float64 `json:"max"`
	P50    float64 `json:"p50"`
	P95    float64 `json:"p95"`
}

// Snapshot is a consistent copy of the detector state, served by GET /analyze.
type Snapshot struct {
	Timestamp       time.Time  `json:"timestamp"`
	WindowSize      int        `json:"window_size"`
	Samples         int        `json:"samples"`
	RollingAvg      float64    `json:"rolling_avg"`
	CurrentRPS      float64    `json:"current_rps"`
	LastCPU         float64    `json:"last_cpu"`
	ForecastNext    float64    `json:"forecast_next"`
	ForecastMethod  string     `json:"forecast_method"`
	ZThreshold      float64    `json:"z_threshold"`
	Statistics      Statistics `json:"statistics"`
	AnomalyRate     float64    `json:"anomaly_rate"`
	TotalEvents     uint64     `json:"total_events"`
	TotalAnomalies  uint64     `json:"total_anomalies"`
	RecentAnomalies []Anomaly  `json:"recent_anomalies"`
}

// Detector keeps a ring buffer of the last windowSize RPS values. For each new
// sample it first compares the sample with the previous window (mean/stddev of
// up to windowSize prior samples), then adds the sample to the window.
//
// This "prior window" convention avoids a single large outlier both triggering
// and then masking itself by inflating the baseline standard deviation. The
// rolling average and the "next RPS" forecast exposed via the API are the mean
// of the window including the newest sample.
type Detector struct {
	mu sync.Mutex

	window       *RingBuffer
	anomalyFlags *RingBuffer

	zThreshold float64
	minSamples int

	anomalies    []Anomaly
	maxAnomalies int

	lastRPS       float64
	lastCPU       float64
	lastTimestamp time.Time

	totalEvents    uint64
	totalAnomalies uint64
}

// NewDetector creates a detector. windowSize is the ring-buffer capacity,
// zThreshold is the absolute z-score above which a sample is an anomaly, and
// minSamples is the warm-up length before anomalies may be emitted.
func NewDetector(windowSize int, zThreshold float64, minSamples int) *Detector {
	if windowSize < 2 {
		windowSize = 50
	}
	if zThreshold <= 0 {
		zThreshold = 2.0
	}
	if minSamples < 2 {
		minSamples = 10
	}
	if minSamples > windowSize {
		minSamples = windowSize
	}
	return &Detector{
		window:       NewRingBuffer(windowSize),
		anomalyFlags: NewRingBuffer(windowSize),
		zThreshold:   zThreshold,
		minSamples:   minSamples,
		anomalies:    make([]Anomaly, 0, 128),
		maxAnomalies: 128,
	}
}

// Process locks the detector, computes the baseline and z-score against the
// previous window, records the sample and returns the per-event result.
func (d *Detector) Process(evt Event) Result {
	d.mu.Lock()
	defer d.mu.Unlock()

	priorSamples := d.window.Len()
	mean, stdDev, _ := d.window.MeanAndStdDev()
	forecast := 0.0
	if priorSamples > 0 {
		forecast = mean
	}

	z := 0.0
	anomaly := false
	if priorSamples > 0 {
		diff := evt.RPS - mean
		switch {
		case stdDev > 1e-9:
			z = diff / stdDev
		case math.Abs(diff) > 1e-9:
			z = math.Copysign(zeroStdDeviationZ, diff)
		default:
			z = 0
		}
		// Only emit anomalies after the warm-up period; before that the baseline
		// is too small to be trustworthy.
		anomaly = priorSamples >= d.minSamples && math.Abs(z) > d.zThreshold
	}

	d.window.Add(evt.RPS)

	if anomaly {
		d.anomalyFlags.Add(1)
		d.totalAnomalies++
		direction := "spike"
		if evt.RPS < mean {
			direction = "drop"
		}
		d.anomalies = append(d.anomalies, Anomaly{
			Timestamp: evt.Timestamp,
			Value:     evt.RPS,
			Mean:      mean,
			StdDev:    stdDev,
			ZScore:    z,
			Direction: direction,
		})
		if len(d.anomalies) > d.maxAnomalies {
			d.anomalies = append(d.anomalies[:0], d.anomalies[len(d.anomalies)-d.maxAnomalies:]...)
		}
	} else {
		d.anomalyFlags.Add(0)
	}

	d.totalEvents++
	d.lastRPS = evt.RPS
	d.lastCPU = evt.CPU
	d.lastTimestamp = evt.Timestamp

	anomalyRate := 0.0
	if n := d.anomalyFlags.Len(); n > 0 {
		anomalyRate = d.anomalyFlags.Sum() / float64(n)
	}

	return Result{
		Anomaly:        anomaly,
		ZScore:         z,
		WindowMean:     mean,
		WindowStdDev:   stdDev,
		Forecast:       forecast,
		RollingAvg:     d.window.Mean(),
		Samples:        d.window.Len(),
		AnomalyRate:    anomalyRate,
		TotalEvents:    d.totalEvents,
		TotalAnomalies: d.totalAnomalies,
	}
}

// Snapshot returns a deep copy of the current state. Safe for concurrent use.
func (d *Detector) Snapshot() Snapshot {
	d.mu.Lock()
	defer d.mu.Unlock()

	samples := d.window.Len()
	mean, stdDev, _ := d.window.MeanAndStdDev()
	minV, maxV := d.window.MinMax()

	snap := Snapshot{
		Timestamp:      d.lastTimestamp,
		WindowSize:     d.window.Cap(),
		Samples:        samples,
		RollingAvg:     mean,
		CurrentRPS:     d.lastRPS,
		LastCPU:        d.lastCPU,
		ForecastNext:   mean,
		ForecastMethod: "rolling_average",
		ZThreshold:     d.zThreshold,
		TotalEvents:    d.totalEvents,
		TotalAnomalies: d.totalAnomalies,
	}
	if samples > 0 {
		snap.Statistics = Statistics{
			Mean:   mean,
			StdDev: stdDev,
			Min:    minV,
			Max:    maxV,
			P50:    d.window.Percentile(50),
			P95:    d.window.Percentile(95),
		}
	}
	if n := d.anomalyFlags.Len(); n > 0 {
		snap.AnomalyRate = d.anomalyFlags.Sum() / float64(n)
	}

	limit := 20
	if len(d.anomalies) < limit {
		limit = len(d.anomalies)
	}
	snap.RecentAnomalies = make([]Anomaly, 0, limit)
	snap.RecentAnomalies = append(snap.RecentAnomalies, d.anomalies[len(d.anomalies)-limit:]...)
	return snap
}
