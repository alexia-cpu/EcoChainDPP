// Package api is the bridge between the citizen web app and pt2-dpp-api: it forwards the
// operations the app uses to PT2, unchanged.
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
	// UpstreamTimeout bounds the wait for PT2's response headers. Zero means 5s.
	UpstreamTimeout time.Duration
	ML              *url.URL // ML service (PT1); nil until it exists
	// MLTimeout bounds the wait for ML's response headers. Zero means 15s.
	MLTimeout time.Duration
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
	if d.MLTimeout == 0 {
		d.MLTimeout = 15 * time.Second
	}
	s := &Server{Deps: d, mux: http.NewServeMux()}
	s.routes()
	return s
}

// routes is the route table. A new module (e.g. ML) gets its own upstream and list here.
func (s *Server) routes() {
	pt2 := newProxy(s.PT2, s.UpstreamTimeout, s.Log)
	pt2Routes := []string{
		"/v1/auth/",
		"GET /v1/users/me",
		"PATCH /v1/users/me",
		"GET /v1/users/me/deposits",
		"/v1/entities",
		"/v1/entities/",
		"/v1/platform/",
		"/v1/dpp",
		"/v1/dpp/",
		"/v1/recycling/",
	}
	for _, pattern := range pt2Routes {
		s.mux.Handle(pattern, pt2)
	}

	// ML (PT1): the photo of a product → its DPP id and material classification.
	if s.ML != nil {
		ml := newProxy(s.ML, s.MLTimeout, s.Log)
		s.mux.HandleFunc("POST /v1/ml/identify", func(w http.ResponseWriter, r *http.Request) {
			// The user's PT2 token stays here: ML doesn't need it and must not be able to replay it.
			r.Header.Del("Authorization")
			ml.ServeHTTP(w, r)
		})
	} else {
		s.mux.HandleFunc("POST /v1/ml/identify", func(w http.ResponseWriter, r *http.Request) {
			writeProblem(w, http.StatusServiceUnavailable, "Service Unavailable", "ML not available")
		})
	}

	s.mux.HandleFunc("GET /v1/healthz", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	})
	s.mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) { notFound(w) })
}

func (s *Server) Handler() http.Handler { return s.mux }
