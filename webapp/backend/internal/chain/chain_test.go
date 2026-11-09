package chain

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/ecochain/backend/internal/upstream"
)

const addr = "0x1111111111111111111111111111111111111111"

func TestBalanceOK(t *testing.T) {
	pt5 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "GET" || r.URL.Path != "/balances/"+addr {
			t.Errorf("unexpected %s %s", r.Method, r.URL.Path)
		}
		w.Write([]byte(`{"balance":"1500"}`))
	}))
	defer pt5.Close()
	got, err := NewHTTP(pt5.URL, time.Second).TokenBalance(context.Background(), addr)
	if err != nil || got != "1500" {
		t.Fatalf("got %q, %v", got, err)
	}
}

func TestBalanceNoURL(t *testing.T) {
	_, err := NewHTTP("", time.Second).TokenBalance(context.Background(), addr)
	if !errors.Is(err, upstream.ErrUnavailable) {
		t.Fatalf("err = %v", err)
	}
}

func TestBalanceTimeout(t *testing.T) {
	pt5 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-time.After(200 * time.Millisecond):
		case <-r.Context().Done():
		}
	}))
	defer pt5.Close()
	start := time.Now()
	_, err := NewHTTP(pt5.URL, 50*time.Millisecond).TokenBalance(context.Background(), addr)
	if !errors.Is(err, upstream.ErrUnavailable) {
		t.Fatalf("err = %v", err)
	}
	if d := time.Since(start); d > 150*time.Millisecond {
		t.Fatalf("took %v", d)
	}
}

func TestAnchor(t *testing.T) {
	pt5 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct{ Digest string }
		json.NewDecoder(r.Body).Decode(&body)
		if r.Method != "POST" || r.URL.Path != "/anchors" || body.Digest != "0xabc" {
			t.Errorf("unexpected %s %s %+v", r.Method, r.URL.Path, body)
		}
		w.Write([]byte(`{"txHash":"0xtx"}`))
	}))
	defer pt5.Close()
	tx, err := NewHTTP(pt5.URL, time.Second).Anchor(context.Background(), "0xabc")
	if err != nil || tx != "0xtx" {
		t.Fatalf("got %q, %v", tx, err)
	}
}

func TestAnchorTxNotAnchored(t *testing.T) {
	pt5 := httptest.NewServer(http.NotFoundHandler())
	defer pt5.Close()
	tx, err := NewHTTP(pt5.URL, time.Second).AnchorTx(context.Background(), "0xabc")
	if err != nil || tx != "" {
		t.Fatalf("got %q, %v", tx, err)
	}
}

func TestAnchorServerError(t *testing.T) {
	pt5 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(500)
	}))
	defer pt5.Close()
	_, err := NewHTTP(pt5.URL, time.Second).Anchor(context.Background(), "0xabc")
	if !errors.Is(err, upstream.ErrUnavailable) {
		t.Fatalf("err = %v", err)
	}
}
