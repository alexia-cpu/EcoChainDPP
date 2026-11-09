// Package api implements the EcoChain DPP API contract (api/openapi.yaml) over net/http.
package api

import (
	"context"
	"errors"
	"log/slog"
	"net/http"
	"sync"
	"time"

	"github.com/ecochain/backend/internal/chain"
	"github.com/ecochain/backend/internal/store"
	"github.com/ecochain/backend/internal/verify"
)

// Deps are the connections to the other parts of the project.
type Deps struct {
	Store    store.Store
	Chain    chain.Chain
	Verifier verify.Verifier
	Log      *slog.Logger
	// UpstreamTimeout bounds each background call (e.g. anchoring). Zero means 5s.
	UpstreamTimeout time.Duration
}

type Server struct {
	Deps
	mux    *http.ServeMux
	bg     sync.WaitGroup
	ctx    context.Context
	cancel context.CancelFunc
}

func New(d Deps) *Server {
	if d.Log == nil {
		d.Log = slog.Default()
	}
	if d.UpstreamTimeout == 0 {
		d.UpstreamTimeout = 5 * time.Second
	}
	s := &Server{Deps: d, mux: http.NewServeMux()}
	s.ctx, s.cancel = context.WithCancel(context.Background())
	s.routes()
	return s
}

func (s *Server) routes() {
	s.mux.HandleFunc("GET /v1/healthz", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	})
	s.mux.HandleFunc("POST /v1/auth/register", s.register)
	s.mux.HandleFunc("POST /v1/auth/login", s.login)
	s.mux.HandleFunc("POST /v1/auth/refresh", s.refreshToken)
	s.mux.HandleFunc("GET /v1/users/me", s.getMe)
	s.mux.HandleFunc("PATCH /v1/users/me", s.updateMe)
	s.mux.HandleFunc("GET /v1/users/me/deposits", s.listMyDeposits)
	s.mux.HandleFunc("GET /v1/entities/{entityId}", s.getEntity)
	s.mux.HandleFunc("POST /v1/recycling/sessions", s.openRecyclingSession)
	s.mux.HandleFunc("DELETE /v1/recycling/sessions/{sessionId}", s.closeRecyclingSession)
	s.dppRoutes()
	s.mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) { notFound(w) })
}

// fail answers an unexpected error (a real database failure) with a 500.
// Data the database refuses is the client's fault: 422.
func (s *Server) fail(w http.ResponseWriter, err error) {
	if errors.Is(err, store.ErrInvalid) {
		invalid(w, "the data contains characters that cannot be stored")
		return
	}
	s.Log.Error("request failed", "err", err)
	writeProblem(w, http.StatusInternalServerError, "Internal Server Error", "")
}

func (s *Server) Handler() http.Handler { return s.mux }

// Close cancels the background work still running.
func (s *Server) Close() { s.cancel() }

// Drain lets background work (e.g. anchoring) finish for up to timeout, then cancels
// what is left and waits for it to stop.
func (s *Server) Drain(timeout time.Duration) {
	done := make(chan struct{})
	go func() { s.Wait(); close(done) }()
	select {
	case <-done:
	case <-time.After(timeout):
		s.Close()
		<-done
	}
	s.Close()
}

// Wait blocks until every background job has finished.
func (s *Server) Wait() { s.bg.Wait() }
