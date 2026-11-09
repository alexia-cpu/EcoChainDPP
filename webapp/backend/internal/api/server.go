// Package api is the bridge between the citizen web app and pt2-dpp-api: it forwards the
// operations PT2 implements and answers the ones PT2 doesn't have yet itself.
package api

import (
	"log/slog"
	"net/http"
	"net/url"
	"time"
)

// Deps are the services behind the bridge.
type Deps struct {
	PT2 *url.URL // pt2-dpp-api
	Log *slog.Logger
	// UpstreamTimeout bounds the wait for an upstream's response headers. Zero means 5s.
	UpstreamTimeout time.Duration
}

type Server struct {
	Deps
	mux *http.ServeMux
}

func New(d Deps) *Server {
	if d.Log == nil {
		d.Log = slog.Default()
	}
	if d.UpstreamTimeout == 0 {
		d.UpstreamTimeout = 5 * time.Second
	}
	s := &Server{Deps: d, mux: http.NewServeMux()}
	s.routes()
	return s
}

// routes is the route table. To hand an operation over to PT2 once it implements it,
// move its pattern from the local list to pt2Routes. A new module (e.g. ML) gets its own
// upstream and list here.
func (s *Server) routes() {
	pt2 := newProxy(s.PT2, s.UpstreamTimeout, s.Log)
	pt2Routes := []string{
		"/v1/auth/",
		"GET /v1/users/me",
		"PATCH /v1/users/me",
		"/v1/entities",
		"/v1/entities/",
		"/v1/platform/",
		"/v1/dpp",
		"/v1/dpp/",
	}
	for _, pattern := range pt2Routes {
		s.mux.Handle(pattern, pt2)
	}

	// Not in pt2-dpp-api yet: answered here with zero values.
	s.mux.HandleFunc("GET /v1/users/me/deposits", s.listMyDeposits)
	s.mux.HandleFunc("POST /v1/recycling/sessions", s.openRecyclingSession)
	s.mux.HandleFunc("DELETE /v1/recycling/sessions/{sessionId}", s.closeRecyclingSession)

	s.mux.HandleFunc("GET /v1/healthz", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	})
	s.mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) { notFound(w) })
}

func (s *Server) Handler() http.Handler { return s.mux }
