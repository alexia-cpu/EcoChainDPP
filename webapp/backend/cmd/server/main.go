// Command server runs the EcoChain DPP API on PORT (default 8000), under /v1.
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
	"github.com/ecochain/backend/internal/chain"
	"github.com/ecochain/backend/internal/config"
	"github.com/ecochain/backend/internal/store"
	"github.com/ecochain/backend/internal/verify"
)

func main() {
	log := slog.New(slog.NewTextHandler(os.Stderr, nil))
	cfg, err := config.Load()
	if err != nil {
		log.Error("config", "err", err)
		os.Exit(1)
	}

	db := openStore(log, cfg.DatabaseURL)
	srv := api.New(api.Deps{
		Store:           db,
		Chain:           chain.NewHTTP(cfg.BlockchainURL, cfg.UpstreamTimeout),
		Verifier:        verify.NewHTTP(cfg.VerifierURL, cfg.UpstreamTimeout),
		Log:             log,
		UpstreamTimeout: cfg.UpstreamTimeout,
	})
	httpSrv := &http.Server{
		Addr:              ":" + cfg.Port,
		Handler:           srv.Handler(),
		ReadHeaderTimeout: 10 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	go func() {
		log.Info("listening", "addr", httpSrv.Addr,
			"database", cfg.DatabaseURL != "", "blockchain", cfg.BlockchainURL != "", "verifier", cfg.VerifierURL != "")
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
	srv.Drain(cfg.UpstreamTimeout)
}

// openStore connects to DATABASE_URL. With no URL, or a database that can't be reached,
// the server still starts and answers with zero values.
func openStore(log *slog.Logger, url string) store.Store {
	if url == "" {
		return store.Null{}
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	pg, err := store.NewPostgres(ctx, url)
	if err != nil {
		log.Warn("database unavailable, answering with zero values", "err", err)
		return store.Null{}
	}
	return pg
}
