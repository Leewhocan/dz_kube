// Package config loads runtime configuration from environment variables.
// All settings have safe defaults so the binary starts without any env vars.
package config

import (
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"
)

// Config is the effective runtime configuration.
type Config struct {
	Port            string
	PprofAddr       string
	PprofEnabled    bool
	RedisAddr       string
	RedisPassword   string
	RedisDB         int
	WindowSize      int
	ZThreshold      float64
	MinSamples      int
	CacheEvents     int64
	CacheTTL        time.Duration
	LogInterval     time.Duration
	ShutdownTimeout time.Duration
	Instance        string
	Version         string
}

// Load reads configuration from the process environment and validates it.
func Load() (Config, error) {
	host, _ := os.Hostname()
	cfg := Config{
		Port:            "8080",
		PprofAddr:       ":6060",
		PprofEnabled:    true,
		RedisAddr:       "localhost:6379",
		RedisDB:         0,
		WindowSize:      50,
		ZThreshold:      2.0,
		MinSamples:      10,
		CacheEvents:     50,
		CacheTTL:        time.Hour,
		LogInterval:     10 * time.Second,
		ShutdownTimeout: 10 * time.Second,
		Instance:        host,
		Version:         "dev",
	}

	if v, ok := os.LookupEnv("PORT"); ok && strings.TrimSpace(v) != "" {
		cfg.Port = strings.TrimPrefix(strings.TrimSpace(v), ":")
	}
	if v, ok := os.LookupEnv("PPROF_ADDR"); ok && strings.TrimSpace(v) != "" {
		cfg.PprofAddr = strings.TrimSpace(v)
		if !strings.Contains(cfg.PprofAddr, ":") {
			cfg.PprofAddr = ":" + cfg.PprofAddr
		}
	}
	if v, ok := os.LookupEnv("REDIS_ADDR"); ok {
		cfg.RedisAddr = strings.TrimSpace(v) // empty string disables the cache
	}
	if v, ok := os.LookupEnv("REDIS_PASSWORD"); ok {
		cfg.RedisPassword = v
	}
	if v, ok := os.LookupEnv("INSTANCE"); ok && strings.TrimSpace(v) != "" {
		cfg.Instance = strings.TrimSpace(v)
	}
	if v, ok := os.LookupEnv("VERSION"); ok && strings.TrimSpace(v) != "" {
		cfg.Version = strings.TrimSpace(v)
	}

	var err error
	if cfg.RedisDB, err = intEnv("REDIS_DB", cfg.RedisDB); err != nil {
		return cfg, err
	}
	if cfg.WindowSize, err = intEnv("WINDOW_SIZE", cfg.WindowSize); err != nil {
		return cfg, err
	}
	if cfg.MinSamples, err = intEnv("MIN_SAMPLES", cfg.MinSamples); err != nil {
		return cfg, err
	}
	if cfg.ZThreshold, err = floatEnv("Z_THRESHOLD", cfg.ZThreshold); err != nil {
		return cfg, err
	}
	if cfg.CacheEvents, err = int64Env("CACHE_EVENTS", cfg.CacheEvents); err != nil {
		return cfg, err
	}
	if cfg.CacheTTL, err = durationEnv("CACHE_TTL", cfg.CacheTTL); err != nil {
		return cfg, err
	}
	if cfg.LogInterval, err = durationEnv("LOG_INTERVAL", cfg.LogInterval); err != nil {
		return cfg, err
	}
	if cfg.ShutdownTimeout, err = durationEnv("SHUTDOWN_TIMEOUT", cfg.ShutdownTimeout); err != nil {
		return cfg, err
	}
	if v, ok := os.LookupEnv("PPROF_ENABLED"); ok && strings.TrimSpace(v) != "" {
		if cfg.PprofEnabled, err = strconv.ParseBool(strings.TrimSpace(v)); err != nil {
			return cfg, fmt.Errorf("PPROF_ENABLED: %w", err)
		}
	}

	if cfg.WindowSize < 5 {
		return cfg, fmt.Errorf("WINDOW_SIZE must be >= 5, got %d", cfg.WindowSize)
	}
	if cfg.MinSamples < 2 || cfg.MinSamples > cfg.WindowSize {
		return cfg, fmt.Errorf("MIN_SAMPLES must be in [2, WINDOW_SIZE], got %d (window %d)", cfg.MinSamples, cfg.WindowSize)
	}
	if cfg.ZThreshold <= 0 || cfg.ZThreshold > 20 {
		return cfg, fmt.Errorf("Z_THRESHOLD must be in (0, 20], got %v", cfg.ZThreshold)
	}
	if cfg.CacheEvents < 1 {
		return cfg, fmt.Errorf("CACHE_EVENTS must be >= 1, got %d", cfg.CacheEvents)
	}
	if cfg.RedisDB < 0 {
		return cfg, fmt.Errorf("REDIS_DB must be >= 0, got %d", cfg.RedisDB)
	}
	if cfg.LogInterval < time.Second {
		return cfg, fmt.Errorf("LOG_INTERVAL must be >= 1s, got %s", cfg.LogInterval)
	}
	if cfg.ShutdownTimeout < time.Second {
		return cfg, fmt.Errorf("SHUTDOWN_TIMEOUT must be >= 1s, got %s", cfg.ShutdownTimeout)
	}
	if cfg.CacheTTL < time.Second {
		return cfg, fmt.Errorf("CACHE_TTL must be >= 1s, got %s", cfg.CacheTTL)
	}
	return cfg, nil
}

// Addr returns the listen address of the public HTTP API.
func (c Config) Addr() string { return ":" + c.Port }

func intEnv(name string, def int) (int, error) {
	v, ok := os.LookupEnv(name)
	if !ok || strings.TrimSpace(v) == "" {
		return def, nil
	}
	n, err := strconv.Atoi(strings.TrimSpace(v))
	if err != nil {
		return def, fmt.Errorf("%s: %w", name, err)
	}
	return n, nil
}

func int64Env(name string, def int64) (int64, error) {
	v, ok := os.LookupEnv(name)
	if !ok || strings.TrimSpace(v) == "" {
		return def, nil
	}
	n, err := strconv.ParseInt(strings.TrimSpace(v), 10, 64)
	if err != nil {
		return def, fmt.Errorf("%s: %w", name, err)
	}
	return n, nil
}

func floatEnv(name string, def float64) (float64, error) {
	v, ok := os.LookupEnv(name)
	if !ok || strings.TrimSpace(v) == "" {
		return def, nil
	}
	f, err := strconv.ParseFloat(strings.TrimSpace(v), 64)
	if err != nil {
		return def, fmt.Errorf("%s: %w", name, err)
	}
	return f, nil
}

func durationEnv(name string, def time.Duration) (time.Duration, error) {
	v, ok := os.LookupEnv(name)
	if !ok || strings.TrimSpace(v) == "" {
		return def, nil
	}
	d, err := time.ParseDuration(strings.TrimSpace(v))
	if err != nil {
		return def, fmt.Errorf("%s: %w", name, err)
	}
	return d, nil
}
