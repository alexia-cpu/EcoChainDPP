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
	// UpstreamTimeout bounds how long the bridge waits for PT2's response headers.
	UpstreamTimeout time.Duration
	// MLURL is the ML service (PT1); nil when ML_API_URL is unset.
	MLURL *url.URL
	// MLTimeout bounds how long the bridge waits for ML's response headers.
	MLTimeout time.Duration
}

func Load() (Config, error) {
	c := Config{Port: env("PORT", "8080")}
	var err error
	if c.PT2URL, err = parseBaseURL("PT2_API_URL", env("PT2_API_URL", "http://localhost:8000")); err != nil {
		return Config{}, err
	}
	if v := os.Getenv("ML_API_URL"); v != "" {
		if c.MLURL, err = parseBaseURL("ML_API_URL", v); err != nil {
			return Config{}, err
		}
	}
	if c.UpstreamTimeout, err = duration("UPSTREAM_TIMEOUT", 5*time.Second); err != nil {
		return Config{}, err
	}
	if c.MLTimeout, err = duration("ML_TIMEOUT", 15*time.Second); err != nil {
		return Config{}, err
	}
	return c, nil
}

// parseBaseURL accepts only scheme and host: the bridge forwards /v1/... as it gets it, so a
// base path (such as the contract's server URL, .../v1) would double it.
func parseBaseURL(name, value string) (*url.URL, error) {
	u, err := url.Parse(value)
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.Host == "" || (u.Path != "" && u.Path != "/") {
		return nil, fmt.Errorf("%s must be http(s)://host[:port] without a path, got %q", name, value)
	}
	u.Path = ""
	return u, nil
}

func duration(name string, def time.Duration) (time.Duration, error) {
	v := os.Getenv(name)
	if v == "" {
		return def, nil
	}
	d, err := time.ParseDuration(v)
	if err != nil {
		return 0, fmt.Errorf("%s: %w", name, err)
	}
	return d, nil
}

func env(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}
