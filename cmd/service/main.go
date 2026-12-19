// Command service is the high-load Go telemetry service.
package main

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	_ "net/http/pprof"
	"os"
	"os/signal"
	"strings"
	"syscall"
	"time"

	"highload-go/internal/api"
	"highload-go/internal/cache"
	"highload-go/internal/config"
	"highload-go/internal/metrics"
	"highload-go/internal/service"
)

// version is overridden at build time with -ldflags "-X main.version=...".
var version = "dev"

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, "fatal:", err)
		os.Exit(1)
	}
}

func run() error {
	cfg, err := config.Load()
	if err != nil {
		return fmt.Errorf("config: %w", err)
	}
	if version != "dev" {
		cfg.Version = version
	}

	level := slog.LevelInfo
	switch strings.ToLower(strings.TrimSpace(os.Getenv("LOG_LEVEL"))) {
	case "debug":
		level = slog.LevelDebug
	case "warn", "warning":
		level = slog.LevelWarn
	case "error":
		level = slog.LevelError
	}
	logger := slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{Level: level}))
	slog.SetDefault(logger)

	metrics.SetBuildInfo(cfg.Version, cfg.Instance)

	store, cacheErr := cache.NewStore(cfg.RedisAddr, cfg.RedisPassword, cfg.RedisDB, cfg.CacheTTL, cfg.CacheEvents)
	if cacheErr != nil {
		logger.Warn("redis unavailable at startup; continuing in degraded mode",
			"redis_addr", cfg.RedisAddr, "error", cacheErr)
	}
	if store != nil && store.Enabled() && store.Healthy() {
		metrics.RedisUp.Set(1)
	} else {
		metrics.RedisUp.Set(0)
	}

	svc := service.New(cfg, store, logger)
	svc.Start()
	apiSrv := api.NewServer(cfg, svc, logger)

	httpSrv := &http.Server{
		Addr:              cfg.Addr(),
		Handler:           apiSrv.Handler(),
		ReadHeaderTimeout: 2 * time.Second,
		ReadTimeout:       5 * time.Second,
		WriteTimeout:      10 * time.Second,
		IdleTimeout:       60 * time.Second,
	}

	errCh := make(chan error, 1)
	go func() {
		logger.Info("http server listening", "addr", cfg.Addr(), "version", cfg.Version)
		if err := httpSrv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			errCh <- err
		}
	}()

	var pprofSrv *http.Server
	if cfg.PprofEnabled {
		pprofSrv = &http.Server{
			Addr:              cfg.PprofAddr,
			Handler:           http.DefaultServeMux, // only net/http/pprof handlers are registered here
			ReadHeaderTimeout: 2 * time.Second,
		}
		go func() {
			logger.Info("pprof server listening", "addr", cfg.PprofAddr)
			if err := pprofSrv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
				logger.Warn("pprof server stopped", "error", err)
			}
		}()
	}

	logger.Info("service started",
		"window_size", cfg.WindowSize,
		"z_threshold", cfg.ZThreshold,
		"min_samples", cfg.MinSamples,
		"redis_addr", cfg.RedisAddr,
		"cache_enabled", store != nil && store.Enabled(),
		"cache_events", cfg.CacheEvents,
		"instance", cfg.Instance,
		"version", cfg.Version,
		"pprof_enabled", cfg.PprofEnabled,
	)

	sigCtx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	var runErr error
	select {
	case <-sigCtx.Done():
		logger.Info("shutdown signal received")
	case err := <-errCh:
		runErr = fmt.Errorf("http server: %w", err)
		logger.Error("http server stopped unexpectedly", "error", err)
	}

	shutdownCtx, cancel := context.WithTimeout(context.Background(), cfg.ShutdownTimeout)
	defer cancel()
	if err := httpSrv.Shutdown(shutdownCtx); err != nil {
		logger.Warn("graceful http shutdown failed; forcing close", "error", err)
		_ = httpSrv.Close()
	}
	if pprofSrv != nil {
		pprofCtx, pprofCancel := context.WithTimeout(context.Background(), 2*time.Second)
		_ = pprofSrv.Shutdown(pprofCtx)
		pprofCancel()
	}

	svc.Close()
	logger.Info("service stopped")
	return runErr
}
