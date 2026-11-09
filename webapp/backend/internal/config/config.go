// Package config reads the server settings from environment variables.
package config

import (
	"fmt"
	"os"
	"time"
)

type Config struct {
	Port string
	// Connections to the other parts of the project. Empty means "not there yet":
	// the server still runs and answers with zero values.
	DatabaseURL     string
	BlockchainURL   string
	VerifierURL     string
	UpstreamTimeout time.Duration
}

func Load() (Config, error) {
	c := Config{
		Port:            env("PORT", "8000"),
		DatabaseURL:     os.Getenv("DATABASE_URL"),
		BlockchainURL:   os.Getenv("BLOCKCHAIN_URL"),
		VerifierURL:     os.Getenv("VERIFIER_URL"),
		UpstreamTimeout: 5 * time.Second,
	}
	if v := os.Getenv("UPSTREAM_TIMEOUT"); v != "" {
		d, err := time.ParseDuration(v)
		if err != nil {
			return Config{}, fmt.Errorf("UPSTREAM_TIMEOUT: %w", err)
		}
		c.UpstreamTimeout = d
	}
	return c, nil
}

func env(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}
