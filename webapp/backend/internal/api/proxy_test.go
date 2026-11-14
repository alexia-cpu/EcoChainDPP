package api

import (
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestProxyForwardsRequest(t *testing.T) {
	var got struct{ method, path, query, auth, body string }
	pt2 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		b, _ := io.ReadAll(r.Body)
		got.method, got.path, got.query, got.auth, got.body = r.Method, r.URL.Path, r.URL.RawQuery, r.Header.Get("Authorization"), string(b)
		w.Header().Set("X-Test", "from-pt2")
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(201)
		io.WriteString(w, `{"ok":true}`)
	}))
	defer pt2.Close()

	r := req("POST", "/v1/auth/register?x=1", `{"email":"a@upc.edu"}`)
	r.Header.Set("Authorization", "Bearer tok")
	rec := do(t, newTest(t, pt2.URL), r)

	wantStatus(t, rec, 201)
	if rec.Header().Get("X-Test") != "from-pt2" || rec.Body.String() != `{"ok":true}` {
		t.Fatalf("response %v %q", rec.Header(), rec.Body.String())
	}
	if got.method != "POST" || got.path != "/v1/auth/register" || got.query != "x=1" ||
		got.auth != "Bearer tok" || got.body != `{"email":"a@upc.edu"}` {
		t.Fatalf("PT2 saw %+v", got)
	}
}

// The web app's nginx puts the citizen's IP in X-Forwarded-For; PT2 needs it (login limit per IP).
func TestProxyKeepsForwardedFor(t *testing.T) {
	var got string
	pt2 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		got = r.Header.Get("X-Forwarded-For")
	}))
	defer pt2.Close()

	r := req("POST", "/v1/auth/login", "")
	r.RemoteAddr = "172.19.0.5:4000" // nginx
	r.Header.Set("X-Forwarded-For", "203.0.113.7")
	do(t, newTest(t, pt2.URL), r)

	if got != "203.0.113.7, 172.19.0.5" {
		t.Fatalf("PT2 saw X-Forwarded-For %q", got)
	}
}

func TestProxiedRoutes(t *testing.T) {
	var seen []string
	pt2 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		seen = append(seen, r.Method+" "+r.URL.Path)
	}))
	defer pt2.Close()
	s := newTest(t, pt2.URL)
	want := []string{
		"POST /v1/auth/login", "POST /v1/auth/refresh", "GET /v1/users/me", "PATCH /v1/users/me",
		"GET /v1/entities/abc", "POST /v1/entities", "GET /v1/entities/abc/did.json", "GET /v1/platform/did.json",
		"GET /v1/dpp", "POST /v1/dpp", "GET /v1/dpp/abc", "POST /v1/dpp/abc/versions", "POST /v1/dpp/abc/verify",
		"GET /v1/users/me/deposits", "POST /v1/recycling/sessions", "DELETE /v1/recycling/sessions/abc",
		"POST /v1/recycling/deposits", "GET /v1/recycling/deposits/abc",
	}
	for _, mp := range want {
		var m, p string
		for i := range mp {
			if mp[i] == ' ' {
				m, p = mp[:i], mp[i+1:]
				break
			}
		}
		do(t, s, req(m, p, ""))
	}
	if len(seen) != len(want) {
		t.Fatalf("PT2 saw %v", seen)
	}
	for i := range want {
		if seen[i] != want[i] {
			t.Errorf("%d: PT2 saw %q, want %q", i, seen[i], want[i])
		}
	}
}

func TestProxyPassesVcJwt(t *testing.T) {
	const jwt = "eyJhbGciOiJFUzI1NksifQ.eyJ4IjoxfQ.c2ln"
	pt2 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		b, _ := io.ReadAll(r.Body)
		if r.Header.Get("Content-Type") != "application/vc+jwt" || string(b) != jwt {
			t.Errorf("PT2 saw %q %q", r.Header.Get("Content-Type"), b)
		}
		if r.Header.Get("Accept") != "application/vc+jwt" {
			t.Errorf("Accept %q", r.Header.Get("Accept"))
		}
		w.Header().Set("Content-Type", "application/vc+jwt")
		io.WriteString(w, jwt)
	}))
	defer pt2.Close()
	r := httptest.NewRequest("POST", "/v1/dpp", strings.NewReader(jwt))
	r.Header.Set("Content-Type", "application/vc+jwt")
	r.Header.Set("Accept", "application/vc+jwt")
	rec := do(t, newTest(t, pt2.URL), r)
	if rec.Body.String() != jwt || rec.Header().Get("Content-Type") != "application/vc+jwt" {
		t.Fatalf("got %q %q", rec.Header().Get("Content-Type"), rec.Body.String())
	}
}

func TestProxyPassesProblems(t *testing.T) {
	const problem = `{"type":"about:blank","title":"Validation error","status":422,"detail":"x"}`
	pt2 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/problem+json")
		w.WriteHeader(422)
		io.WriteString(w, problem)
	}))
	defer pt2.Close()
	rec := do(t, newTest(t, pt2.URL), req("PATCH", "/v1/users/me", `{"x":1}`))
	wantStatus(t, rec, 422)
	if rec.Body.String() != problem || rec.Header().Get("Content-Type") != "application/problem+json" {
		t.Fatalf("got %q %q", rec.Header().Get("Content-Type"), rec.Body.String())
	}
}

func TestProxyDown503(t *testing.T) {
	l, _ := net.Listen("tcp", "127.0.0.1:0")
	addr := l.Addr().String()
	l.Close() // nothing listens there now
	rec := do(t, newTest(t, "http://"+addr), req("POST", "/v1/auth/login", `{}`))
	wantStatus(t, rec, 503)
	if rec.Header().Get("Content-Type") != "application/problem+json" {
		t.Fatalf("content type %q", rec.Header().Get("Content-Type"))
	}
}
