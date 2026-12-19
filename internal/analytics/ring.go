package analytics

import (
	"math"
	"sort"
)

// RingBuffer is a fixed-capacity circular buffer of float64 values. It never
// allocates after construction, which keeps the ingest hot path GC-friendly.
type RingBuffer struct {
	data  []float64
	size  int
	next  int
	count int
}

// NewRingBuffer creates a buffer that keeps at most size values.
func NewRingBuffer(size int) *RingBuffer {
	if size < 1 {
		size = 1
	}
	return &RingBuffer{data: make([]float64, size), size: size}
}

// Add writes v into the buffer, overwriting the oldest value when full.
func (r *RingBuffer) Add(v float64) {
	r.data[r.next] = v
	r.next = (r.next + 1) % r.size
	if r.count < r.size {
		r.count++
	}
}

// Len returns the number of values currently stored.
func (r *RingBuffer) Len() int { return r.count }

// Cap returns the fixed capacity.
func (r *RingBuffer) Cap() int { return r.size }

// Values returns a copy of the stored values in chronological order
// (oldest first, newest last).
func (r *RingBuffer) Values() []float64 {
	out := make([]float64, 0, r.count)
	start := (r.next - r.count + r.size) % r.size
	for i := 0; i < r.count; i++ {
		out = append(out, r.data[(start+i)%r.size])
	}
	return out
}

// Sum returns the sum of the stored values.
func (r *RingBuffer) Sum() float64 {
	var sum float64
	for i := 0; i < r.count; i++ {
		sum += r.data[i]
	}
	return sum
}

// Mean returns the arithmetic mean of the stored values (0 for an empty buffer).
func (r *RingBuffer) Mean() float64 {
	if r.count == 0 {
		return 0
	}
	return r.Sum() / float64(r.count)
}

// MeanAndStdDev returns the mean and the sample standard deviation (n-1).
// ok is false when fewer than two values are stored.
func (r *RingBuffer) MeanAndStdDev() (mean, stdDev float64, ok bool) {
	if r.count == 0 {
		return 0, 0, false
	}
	sum := 0.0
	for i := 0; i < r.count; i++ {
		sum += r.data[i]
	}
	mean = sum / float64(r.count)
	if r.count < 2 {
		return mean, 0, false
	}
	var sq float64
	for i := 0; i < r.count; i++ {
		d := r.data[i] - mean
		sq += d * d
	}
	return mean, math.Sqrt(sq / float64(r.count-1)), true
}

// MinMax returns the minimum and maximum values (0, 0 for an empty buffer).
func (r *RingBuffer) MinMax() (minV, maxV float64) {
	if r.count == 0 {
		return 0, 0
	}
	minV, maxV = r.data[0], r.data[0]
	for i := 1; i < r.count; i++ {
		if r.data[i] < minV {
			minV = r.data[i]
		}
		if r.data[i] > maxV {
			maxV = r.data[i]
		}
	}
	return minV, maxV
}

// Percentile returns the nearest-rank percentile p (0..100) of the values.
// For an empty buffer it returns 0.
func (r *RingBuffer) Percentile(p float64) float64 {
	if r.count == 0 {
		return 0
	}
	values := r.Values()
	sort.Float64s(values)
	if p <= 0 {
		return values[0]
	}
	if p >= 100 {
		return values[len(values)-1]
	}
	rank := int(math.Ceil(p / 100 * float64(len(values))))
	if rank < 1 {
		rank = 1
	}
	if rank > len(values) {
		rank = len(values)
	}
	return values[rank-1]
}
