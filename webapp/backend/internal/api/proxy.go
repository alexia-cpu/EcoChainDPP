package api

import (
	"log/slog"
	"net/http"
	"net/http/httputil"
	"net/url"
	"time"
)

// newProxy forwards requests to target unchanged (method, path, query, headers including
// Authorization, body) and returns its answer unchanged. If target can't be reached, the
// client gets a 503 problem.
func newProxy(target *url.URL, timeout time.Duration, log *slog.Logger) http.Handler {
	transport := http.DefaultTransport.(*http.Transport).Clone()
	transport.ResponseHeaderTimeout = timeout
	return &httputil.ReverseProxy{
		Rewrite: func(pr *httputil.ProxyRequest) {
			pr.SetURL(target)
			pr.SetXForwarded()
		},
		Transport: transport,
		ErrorHandler: func(w http.ResponseWriter, r *http.Request, err error) {
			log.Warn("upstream unavailable", "upstream", target.Host, "path", r.URL.Path, "err", err)
			writeProblem(w, http.StatusServiceUnavailable, "Service Unavailable", "the "+target.Host+" API is not reachable")
		},
	}
}
