package main

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promhttp"

	"task-tracker/internal/prober"
)

func main() {
	logger := slog.New(slog.NewJSONHandler(os.Stdout, nil)).With("service.name", "task-tracker-prober")
	if err := run(logger); err != nil {
		logger.Error("prober stopped", "error", err)
		os.Exit(1)
	}
}

func run(logger *slog.Logger) error {
	targetURL := env("TARGET_URL", "http://localhost:8080")
	port := env("PROBE_PORT", "9115")
	interval, err := durationEnv("PROBE_INTERVAL", 15*time.Second)
	if err != nil {
		return err
	}
	timeout, err := durationEnv("PROBE_TIMEOUT", 5*time.Second)
	if err != nil {
		return err
	}

	registry := prometheus.NewRegistry()
	success := prometheus.NewGauge(prometheus.GaugeOpts{
		Namespace: "task_tracker",
		Name:      "probe_success",
		Help:      "Whether the last end-to-end user journey succeeded (1) or failed (0).",
	})
	duration := prometheus.NewGauge(prometheus.GaugeOpts{
		Namespace: "task_tracker",
		Name:      "probe_duration_seconds",
		Help:      "Duration of the last end-to-end user journey in seconds.",
	})
	runs := prometheus.NewCounterVec(prometheus.CounterOpts{
		Namespace: "task_tracker",
		Name:      "probe_runs_total",
		Help:      "Total number of synthetic probe runs by result.",
	}, []string{"result"})
	registry.MustRegister(success, duration, runs)

	probe := func() {
		started := time.Now()
		ctx, cancel := context.WithTimeout(context.Background(), timeout)
		defer cancel()
		if err := prober.Run(ctx, http.DefaultClient, targetURL); err != nil {
			success.Set(0)
			runs.WithLabelValues("failure").Inc()
			logger.Warn("probe failed", "error", err)
		} else {
			success.Set(1)
			runs.WithLabelValues("success").Inc()
			logger.Info("probe succeeded")
		}
		duration.Set(time.Since(started).Seconds())
	}
	probe()

	mux := http.NewServeMux()
	mux.Handle("GET /metrics", promhttp.HandlerFor(registry, promhttp.HandlerOpts{EnableOpenMetrics: true}))
	mux.HandleFunc("GET /health/live", func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusNoContent)
	})
	server := &http.Server{
		Addr:              ":" + port,
		Handler:           mux,
		ReadHeaderTimeout: 5 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()
	serverResult := make(chan error, 1)
	go func() { serverResult <- server.ListenAndServe() }()
	go func() {
		ticker := time.NewTicker(interval)
		defer ticker.Stop()
		for {
			select {
			case <-ticker.C:
				probe()
			case <-ctx.Done():
				return
			}
		}
	}()

	select {
	case err := <-serverResult:
		if !errors.Is(err, http.ErrServerClosed) {
			return err
		}
	case <-ctx.Done():
	}
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	return server.Shutdown(shutdownCtx)
}

func env(name, fallback string) string {
	if value := os.Getenv(name); value != "" {
		return value
	}
	return fallback
}

func durationEnv(name string, fallback time.Duration) (time.Duration, error) {
	value := env(name, fallback.String())
	parsed, err := time.ParseDuration(value)
	if err != nil || parsed <= 0 {
		return 0, fmt.Errorf("%s must be a positive duration, got %s", name, strconv.Quote(value))
	}
	return parsed, nil
}
