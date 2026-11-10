package config

import (
	"testing"
	"time"
)

func TestLoadDefaults(t *testing.T) {
	for _, k := range []string{"PORT", "PT2_API_URL", "UPSTREAM_TIMEOUT"} {
		t.Setenv(k, "")
	}
	c, err := Load()
	if err != nil {
		t.Fatal(err)
	}
	if c.Port != "8080" || c.PT2URL.String() != "http://localhost:8000" || c.UpstreamTimeout != 5*time.Second {
		t.Fatalf("defaults: %+v", c)
	}
}

func TestLoadBadTimeout(t *testing.T) {
	t.Setenv("UPSTREAM_TIMEOUT", "abc")
	if _, err := Load(); err == nil {
		t.Fatal("expected an error for a bad duration")
	}
}

func TestLoadBadPT2URL(t *testing.T) {
	for _, v := range []string{"localhost:8000", "ftp://x", "not a url", "/v1", "http://localhost:8000/v1"} {
		t.Setenv("PT2_API_URL", v)
		if _, err := Load(); err == nil {
			t.Errorf("%q accepted", v)
		}
	}
}

func TestLoadPT2URLTrailingSlash(t *testing.T) {
	t.Setenv("PT2_API_URL", "http://pt2:8000/")
	if _, err := Load(); err != nil {
		t.Fatal(err)
	}
}
