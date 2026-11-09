package verify

import (
	"context"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/ecochain/backend/internal/upstream"
)

func TestVerifyOK(t *testing.T) {
	pt6 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		if r.URL.Path != "/verify" || r.Header.Get("Content-Type") != "application/vc+jwt" || string(body) != "a.b.c" {
			t.Errorf("unexpected %s %q %q", r.URL.Path, r.Header.Get("Content-Type"), body)
		}
		w.Write([]byte(`{"checks":{"headerValid":true,"signatureValid":true,"notRevoked":null},"errors":["x"]}`))
	}))
	defer pt6.Close()
	res, err := NewHTTP(pt6.URL, time.Second).Verify(context.Background(), "a.b.c")
	if err != nil {
		t.Fatal(err)
	}
	if !res.Checks.HeaderValid || !res.Checks.SignatureValid || res.Checks.SchemaValid || res.Checks.NotRevoked != nil {
		t.Fatalf("checks %+v", res.Checks)
	}
	if len(res.Errors) != 1 || res.Errors[0] != "x" {
		t.Fatalf("errors %v", res.Errors)
	}
}

func TestVerifyUnavailable(t *testing.T) {
	_, err := NewHTTP("", time.Second).Verify(context.Background(), "a.b.c")
	if !errors.Is(err, upstream.ErrUnavailable) {
		t.Fatalf("err = %v", err)
	}
}
