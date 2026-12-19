// Command eval runs the synthetic forecast/accuracy benchmark and prints the
// result as JSON. It is used to produce evidence and can be run from the repo:
//
//	go run ./cmd/eval -n 5000 -window 50 -threshold 2 -min-samples 10
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"

	"highload-go/internal/analytics"
)

func main() {
	seed := flag.Int64("seed", 42, "random seed")
	n := flag.Int("n", 5000, "number of synthetic samples")
	window := flag.Int("window", 50, "ring buffer size")
	threshold := flag.Float64("threshold", 2.0, "z-score threshold")
	minSamples := flag.Int("min-samples", 10, "warm-up samples before detection")
	out := flag.String("out", "", "optional output JSON file")
	flag.Parse()

	if *n <= *window || *window < 2 || *minSamples < 2 || *minSamples > *window || *threshold <= 0 {
		fmt.Fprintln(os.Stderr, "invalid parameters: require n > window >= 2, 2 <= min-samples <= window, threshold > 0")
		os.Exit(2)
	}

	evaluation := analytics.EvaluateSynthetic(*seed, *n, *window, *threshold, *minSamples)
	payload, err := json.MarshalIndent(evaluation, "", "  ")
	if err != nil {
		fmt.Fprintln(os.Stderr, "marshal:", err)
		os.Exit(1)
	}
	payload = append(payload, '\n')
	if *out != "" {
		if err := os.WriteFile(*out, payload, 0o644); err != nil {
			fmt.Fprintln(os.Stderr, "write output:", err)
			os.Exit(1)
		}
	}
	_, _ = os.Stdout.Write(payload)
}
