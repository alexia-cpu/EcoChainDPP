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

func TestLoadMLDefaults(t *testing.T) {
	t.Setenv("ML_API_URL", "")
	t.Setenv("ML_TIMEOUT", "")
	c, err := Load()
	if err != nil {
		t.Fatal(err)
	}
	if c.MLURL != nil || c.MLTimeout != 15*time.Second {
		t.Fatalf("ML defaults: %v %v", c.MLURL, c.MLTimeout)
	}
}

func TestLoadMLURL(t *testing.T) {
	t.Setenv("ML_API_URL", "http://ml:9000")
	c, err := Load()
	if err != nil {
		t.Fatal(err)
	}
	if c.MLURL == nil || c.MLURL.String() != "http://ml:9000" {
		t.Fatalf("ML URL %v", c.MLURL)
	}
}

func TestLoadBadMLURL(t *testing.T) {
	for _, v := range []string{"localhost:8000", "ftp://x", "not a url", "/v1", "http://localhost:8000/v1"} {
		t.Setenv("ML_API_URL", v)
		if _, err := Load(); err == nil {
			t.Errorf("%q accepted", v)
		}
	}
}

func TestLoadBadMLTimeout(t *testing.T) {
	t.Setenv("ML_TIMEOUT", "abc")
	if _, err := Load(); err == nil {
		t.Fatal("expected an error for a bad duration")
	}
}
