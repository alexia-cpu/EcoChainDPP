package config

import (
	"testing"
	"time"
)

func TestLoadDefaults(t *testing.T) {
	for _, k := range []string{"PORT", "DATABASE_URL", "BLOCKCHAIN_URL", "VERIFIER_URL", "UPSTREAM_TIMEOUT"} {
		t.Setenv(k, "")
	}
	c, err := Load()
	if err != nil {
		t.Fatal(err)
	}
	if c.Port != "8000" || c.UpstreamTimeout != 5*time.Second {
		t.Fatalf("defaults: %+v", c)
	}
	if c.DatabaseURL != "" || c.BlockchainURL != "" || c.VerifierURL != "" {
		t.Fatalf("urls should be empty: %+v", c)
	}
}

func TestLoadBadTimeout(t *testing.T) {
	t.Setenv("UPSTREAM_TIMEOUT", "abc")
	if _, err := Load(); err == nil {
		t.Fatal("expected an error for a bad duration")
	}
}
