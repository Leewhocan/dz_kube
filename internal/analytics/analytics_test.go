package analytics

import (
	"math"
	"math/rand"
	"testing"
	"time"
)

func TestRingBufferWrapsAround(t *testing.T) {
	r := NewRingBuffer(3)
	for i := 1; i <= 5; i++ {
		r.Add(float64(i))
	}
	if got, want := r.Len(), 3; got != want {
		t.Fatalf("Len() = %d, want %d", got, want)
	}
	values := r.Values()
	want := []float64{3, 4, 5}
	for i := range want {
		if values[i] != want[i] {
			t.Fatalf("Values() = %v, want %v", values, want)
		}
	}
	mean, std, ok := r.MeanAndStdDev()
	if !ok || math.Abs(mean-4) > 1e-9 || math.Abs(std-1) > 1e-9 {
		t.Fatalf("MeanAndStdDev() = (%v, %v, %v), want (4, 1, true)", mean, std, ok)
	}
	if got := r.Percentile(50); got != 4 {
		t.Fatalf("P50 = %v, want 4", got)
	}
	if got := r.Percentile(95); got != 5 {
		t.Fatalf("P95 = %v, want 5", got)
	}
	if minV, maxV := r.MinMax(); minV != 3 || maxV != 5 {
		t.Fatalf("MinMax() = (%v, %v), want (3, 5)", minV, maxV)
	}
}

func TestDetectorFlagsSpikeAndDrop(t *testing.T) {
	rng := rand.New(rand.NewSource(7))
	d := NewDetector(50, 2.0, 10)
	base := time.Unix(1700000000, 0).UTC()

	feed := func(i int, rps float64) Result {
		return d.Process(Event{Timestamp: base.Add(time.Duration(i) * time.Second), CPU: 30, RPS: rps})
	}
	for i := 0; i < 40; i++ {
		feed(i, 1000+rng.NormFloat64()*20)
	}

	spike := feed(40, 1500)
	if !spike.Anomaly {
		t.Fatalf("spike was not flagged: %+v", spike)
	}
	if math.Abs(spike.ZScore) <= 2.0 || math.IsInf(spike.ZScore, 0) || math.IsNaN(spike.ZScore) {
		t.Fatalf("unexpected spike z-score: %v", spike.ZScore)
	}
	if spike.Forecast <= 0 || spike.RollingAvg <= 0 {
		t.Fatalf("forecast/rolling average not populated: %+v", spike)
	}

	// Let the window recover after the spike, then verify a downward outlier.
	for i := 41; i < 100; i++ {
		feed(i, 1000+rng.NormFloat64()*20)
	}
	drop := feed(100, 500)
	if !drop.Anomaly {
		t.Fatalf("drop was not flagged: %+v", drop)
	}

	snap := d.Snapshot()
	if snap.TotalAnomalies < 2 {
		t.Fatalf("TotalAnomalies = %d, want >= 2", snap.TotalAnomalies)
	}
	if snap.WindowSize != 50 || snap.Samples != 50 {
		t.Fatalf("unexpected window state: size=%d samples=%d", snap.WindowSize, snap.Samples)
	}
	if len(snap.RecentAnomalies) == 0 || snap.RecentAnomalies[len(snap.RecentAnomalies)-1].Direction != "drop" {
		t.Fatalf("recent anomalies not recorded correctly: %+v", snap.RecentAnomalies)
	}
	if snap.Statistics.P50 <= 0 || snap.Statistics.P95 <= 0 || snap.ForecastNext <= 0 {
		t.Fatalf("statistics not computed: %+v", snap.Statistics)
	}
}

func TestZeroStdDeviationIsHandled(t *testing.T) {
	d := NewDetector(50, 2.0, 10)
	base := time.Unix(1700000000, 0).UTC()
	for i := 0; i < 20; i++ {
		res := d.Process(Event{Timestamp: base.Add(time.Duration(i) * time.Second), CPU: 10, RPS: 100})
		if res.Anomaly {
			t.Fatalf("constant baseline sample %d flagged as anomaly", i)
		}
	}
	res := d.Process(Event{Timestamp: base.Add(21 * time.Second), CPU: 10, RPS: 250})
	if !res.Anomaly {
		t.Fatalf("deviation from a constant baseline was not flagged: %+v", res)
	}
	if res.ZScore != zeroStdDeviationZ {
		t.Fatalf("ZScore = %v, want finite sentinel %v", res.ZScore, zeroStdDeviationZ)
	}
	if math.IsInf(res.ZScore, 0) || math.IsNaN(res.ZScore) {
		t.Fatalf("ZScore must be finite, got %v", res.ZScore)
	}
}

func TestSyntheticForecastAccuracyAndFalsePositives(t *testing.T) {
	evaluation := EvaluateSynthetic(42, 5000, 50, 2.0, 10)
	t.Logf("synthetic evaluation: %+v", evaluation)
	t.Logf("forecast accuracy (1-MAPE) = %.2f%%, within 10%% = %.2f%%, false positive rate = %.2f%% (%d/%d), MAPE = %.4f",
		evaluation.ForecastAccuracyPct, evaluation.ForecastWithin10Pct,
		evaluation.FalsePositiveRatePct, evaluation.AnomaliesOnClean, evaluation.EvaluatedSamples, evaluation.MAPE)

	if evaluation.EvaluatedSamples != 4950 {
		t.Fatalf("EvaluatedSamples = %d, want 4950", evaluation.EvaluatedSamples)
	}
	if evaluation.ForecastAccuracyPct <= 70 {
		t.Fatalf("forecast accuracy = %.2f%%, want > 70%%", evaluation.ForecastAccuracyPct)
	}
	if evaluation.ForecastWithin10Pct <= 70 {
		t.Fatalf("forecast within 10%% = %.2f%%, want > 70%%", evaluation.ForecastWithin10Pct)
	}
	if evaluation.FalsePositiveRatePct >= 10 {
		t.Fatalf("false positive rate = %.2f%%, want < 10%%", evaluation.FalsePositiveRatePct)
	}
}

func TestEvaluationIsDeterministic(t *testing.T) {
	a := EvaluateSynthetic(42, 1000, 50, 2.0, 10)
	b := EvaluateSynthetic(42, 1000, 50, 2.0, 10)
	if a != b {
		t.Fatalf("evaluation is not deterministic:\n%+v\n%+v", a, b)
	}
}

func TestInjectedAnomalyRecall(t *testing.T) {
	rng := rand.New(rand.NewSource(99))
	d := NewDetector(50, 2.0, 10)
	base := time.Unix(1700000000, 0).UTC()

	const n = 2000
	var injected, detected, falsePositives int
	for i := 0; i < n; i++ {
		rps := 1000 + rng.NormFloat64()*20
		isInjected := i >= 100 && i%100 == 0
		if isInjected {
			injected++
			if (i/100)%2 == 0 {
				rps += 600
			} else {
				rps -= 600
			}
		}
		res := d.Process(Event{Timestamp: base.Add(time.Duration(i) * time.Second), CPU: 30, RPS: rps})
		if isInjected && res.Anomaly {
			detected++
		}
		if !isInjected && res.Anomaly && i >= 100 {
			falsePositives++
		}
	}
	recall := float64(detected) / float64(injected)
	t.Logf("injected=%d detected=%d recall=%.2f%% false_positives_on_clean=%d", injected, detected, recall*100, falsePositives)
	if recall < 0.70 {
		t.Fatalf("anomaly recall = %.2f%%, want >= 70%%", recall*100)
	}
}
