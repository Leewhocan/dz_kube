package analytics

import (
	"math"
	"math/rand"
	"time"
)

// Evaluation is the result of the offline synthetic benchmark used by the
// tests and by cmd/eval. It is intentionally explicit about metric definitions:
//
//	forecast_accuracy_pct = 100 * (1 - MAPE), where MAPE is measured over
//	    samples for which the prior window is full;
//	forecast_within_10_pct = share of samples whose absolute percentage
//	    forecast error is <= 10%;
//	false_positive_rate_pct = share of clean samples (after warm-up) that the
//	    z-score detector incorrectly marks as anomalies. The synthetic series
//	    contains no injected anomalies, so every detection is a false positive.
type Evaluation struct {
	Seed                 int64   `json:"seed"`
	N                    int     `json:"n"`
	WindowSize           int     `json:"window_size"`
	ZThreshold           float64 `json:"z_threshold"`
	MinSamples           int     `json:"min_samples"`
	EvaluatedSamples     int     `json:"evaluated_samples"`
	ForecastAccuracyPct  float64 `json:"forecast_accuracy_pct"`
	ForecastWithin10Pct  float64 `json:"forecast_within_10_pct"`
	MAPE                 float64 `json:"mape"`
	FalsePositiveRatePct float64 `json:"false_positive_rate_pct"`
	AnomaliesOnClean     int     `json:"anomalies_on_clean"`
}

// SyntheticRPS generates a reproducible non-stationary RPS stream: a stable
// baseline, a slow daily-like wave, a faster seasonal component and Gaussian
// noise. It models "normal" traffic and contains no injected anomalies.
func SyntheticRPS(seed int64, n int) []float64 {
	rng := rand.New(rand.NewSource(seed))
	out := make([]float64, n)
	for i := 0; i < n; i++ {
		t := float64(i)
		v := 1000 +
			45*math.Sin(2*math.Pi*t/500) +
			8*math.Sin(2*math.Pi*t/73+0.7) +
			rng.NormFloat64()*18
		if v < 1 {
			v = 1
		}
		out[i] = v
	}
	return out
}

// EvaluateSynthetic runs the forecast and false-positive benchmark.
func EvaluateSynthetic(seed int64, n, windowSize int, zThreshold float64, minSamples int) Evaluation {
	detector := NewDetector(windowSize, zThreshold, minSamples)
	series := SyntheticRPS(seed, n)
	base := time.Unix(1700000000, 0).UTC()

	result := Evaluation{
		Seed:       seed,
		N:          n,
		WindowSize: windowSize,
		ZThreshold: zThreshold,
		MinSamples: minSamples,
	}

	var apeSum float64
	var evaluated, within, cleanAnomalies int
	for i, rps := range series {
		evt := Event{
			Timestamp: base.Add(time.Duration(i) * time.Second),
			CPU:       35 + 5*math.Sin(float64(i)/30),
			RPS:       rps,
		}
		res := detector.Process(evt)

		// Evaluate only after the prior window is full; this removes warm-up
		// effects from both the forecast score and the false-positive rate.
		if i < windowSize {
			continue
		}
		evaluated++
		if rps > 0 && res.Forecast > 0 {
			ape := math.Abs(rps-res.Forecast) / rps
			apeSum += ape
			if ape <= 0.10 {
				within++
			}
		}
		if res.Anomaly {
			cleanAnomalies++
		}
	}

	if evaluated > 0 {
		mape := apeSum / float64(evaluated)
		result.MAPE = mape
		result.ForecastAccuracyPct = 100 * (1 - mape)
		result.ForecastWithin10Pct = 100 * float64(within) / float64(evaluated)
		result.FalsePositiveRatePct = 100 * float64(cleanAnomalies) / float64(evaluated)
		result.AnomaliesOnClean = cleanAnomalies
	}
	result.EvaluatedSamples = evaluated
	return result
}
