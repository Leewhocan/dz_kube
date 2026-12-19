// Package analytics contains the streaming analytics core of the service:
// a fixed-size ring buffer, rolling averages, z-score anomaly detection and
// a small offline evaluator for the forecast quality.
package analytics

import "time"

// Event is one telemetry sample accepted by POST /ingest.
type Event struct {
	Timestamp time.Time `json:"timestamp"`
	CPU       float64   `json:"cpu"`
	RPS       float64   `json:"rps"`
}
