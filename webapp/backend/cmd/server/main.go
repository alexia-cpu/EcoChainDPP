// Command server runs the bridge between the citizen web app and pt2-dpp-api on PORT
// (default 8080), under /v1.
package main

import (
	"context"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/ecochain/backend/internal/api"
	"github.com/ecochain/backend/internal/config"
)

func main() {
	log := slog.New(slog.NewTextHandler(os.Stderr, nil))
	cfg, err := config.Load()
	if err != nil {
		log.Error("config", "err", err)
		os.Exit(1)
	}

	srv := api.New(api.Deps{
		PT2: cfg.PT2URL, Log: log, UpstreamTimeout: cfg.UpstreamTimeout,
		ML: cfg.MLURL, MLTimeout: cfg.MLTimeout,
	})
	httpSrv := &http.Server{
		Addr:              ":" + cfg.Port,
		Handler:           srv.Handler(),
		ReadHeaderTimeout: 10 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	go func() {
		ml := "not configured"
		if cfg.MLURL != nil {
			ml = cfg.MLURL.String()
		}
		log.Info("listening", "addr", httpSrv.Addr, "pt2", cfg.PT2URL.String(), "ml", ml)
		if err := httpSrv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Error("listen", "err", err)
			os.Exit(1)
		}
	}()

	<-ctx.Done()
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := httpSrv.Shutdown(shutdownCtx); err != nil {
		log.Warn("shutdown", "err", err)
	}
}
