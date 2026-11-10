// Package config reads the bridge settings from environment variables.
package config

import (
	"fmt"
	"net/url"
	"os"
	"time"
)

type Config struct {
	Port string
	// PT2URL is pt2-dpp-api, the API the bridge forwards to.
	PT2URL *url.URL
	// UpstreamTimeout bounds how long the bridge waits for an upstream's response headers.
	UpstreamTimeout time.Duration
}

func Load() (Config, error) {
	c := Config{Port: env("PORT", "8080"), UpstreamTimeout: 5 * time.Second}
	u, err := url.Parse(env("PT2_API_URL", "http://localhost:8000"))
	// Only scheme and host: the bridge forwards /v1/... as it gets it, so a base path (such as
	// the contract's server URL, .../v1) would double it.
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.Host == "" || (u.Path != "" && u.Path != "/") {
		return Config{}, fmt.Errorf("PT2_API_URL must be http(s)://host[:port] without a path, got %q", os.Getenv("PT2_API_URL"))
	}
	u.Path = ""
	c.PT2URL = u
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
