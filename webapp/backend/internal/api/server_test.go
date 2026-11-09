package api

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
	"time"
)

// newTest builds a bridge towards pt2 (a fake PT2 API).
func newTest(t *testing.T, pt2 string) *Server {
	t.Helper()
	u, err := url.Parse(pt2)
	if err != nil {
		t.Fatal(err)
	}
	return New(Deps{PT2: u, UpstreamTimeout: time.Second})
}

// unusedPT2 fails the test if the bridge forwards anything to it.
func unusedPT2(t *testing.T) *httptest.Server {
	pt2 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		t.Errorf("unexpected call to PT2: %s %s", r.Method, r.URL)
	}))
	t.Cleanup(pt2.Close)
	return pt2
}

func do(t *testing.T, s *Server, req *http.Request) *httptest.ResponseRecorder {
	t.Helper()
	rec := httptest.NewRecorder()
	s.Handler().ServeHTTP(rec, req)
	return rec
}

func req(method, path, body string) *http.Request {
	var r io.Reader
	if body != "" {
		r = strings.NewReader(body)
	}
	q := httptest.NewRequest(method, path, r)
	if body != "" {
		q.Header.Set("Content-Type", "application/json")
	}
	return q
}

func decode[T any](t *testing.T, rec *httptest.ResponseRecorder) T {
	t.Helper()
	var v T
	if err := json.Unmarshal(rec.Body.Bytes(), &v); err != nil {
		t.Fatalf("decode %q: %v", rec.Body.String(), err)
	}
	return v
}

func wantStatus(t *testing.T, rec *httptest.ResponseRecorder, code int) {
	t.Helper()
	if rec.Code != code {
		t.Fatalf("status %d, want %d: %s", rec.Code, code, rec.Body.String())
	}
}

func TestHealthz(t *testing.T) {
	rec := do(t, newTest(t, unusedPT2(t).URL), req("GET", "/v1/healthz", ""))
	if rec.Code != 200 || rec.Body.String() != "{\"status\":\"ok\"}\n" {
		t.Fatalf("got %d %q", rec.Code, rec.Body.String())
	}
}

func TestUnknownRouteProblem(t *testing.T) {
	rec := do(t, newTest(t, unusedPT2(t).URL), req("GET", "/v1/nope", ""))
	wantStatus(t, rec, 404)
	if ct := rec.Header().Get("Content-Type"); ct != "application/problem+json" {
		t.Fatalf("content type %q", ct)
	}
}
