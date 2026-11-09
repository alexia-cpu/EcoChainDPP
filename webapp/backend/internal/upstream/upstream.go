// Package upstream holds what the connectors to the other parts of the project share:
// the "not there" sentinel and a small JSON-over-HTTP client.
package upstream

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"
)

// ErrUnavailable means the system is not configured, did not answer in time, or failed.
// Callers answer with zero values instead of an error.
var ErrUnavailable = errors.New("upstream unavailable")

// StatusError is a non-2xx answer. It counts as ErrUnavailable.
type StatusError struct{ Code int }

func (e *StatusError) Error() string { return fmt.Sprintf("upstream answered %d", e.Code) }
func (e *StatusError) Unwrap() error { return ErrUnavailable }

// IsStatus reports whether err is an upstream answer with that HTTP status.
func IsStatus(err error, code int) bool {
	var se *StatusError
	return errors.As(err, &se) && se.Code == code
}

type Client struct {
	base string
	http *http.Client
}

func NewClient(baseURL string, timeout time.Duration) Client {
	return Client{base: strings.TrimRight(baseURL, "/"), http: &http.Client{Timeout: timeout}}
}

// Do sends body (if any) to base+path and decodes a JSON answer into out (if not nil).
func (c Client) Do(ctx context.Context, method, path, contentType string, body io.Reader, out any) error {
	if c.base == "" {
		return fmt.Errorf("%w: not configured", ErrUnavailable)
	}
	req, err := http.NewRequestWithContext(ctx, method, c.base+path, body)
	if err != nil {
		return fmt.Errorf("%w: %v", ErrUnavailable, err)
	}
	if contentType != "" {
		req.Header.Set("Content-Type", contentType)
	}
	req.Header.Set("Accept", "application/json")
	resp, err := c.http.Do(req)
	if err != nil {
		return fmt.Errorf("%w: %v", ErrUnavailable, err)
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode > 299 {
		return &StatusError{Code: resp.StatusCode}
	}
	if out == nil {
		return nil
	}
	if err := json.NewDecoder(io.LimitReader(resp.Body, 1<<20)).Decode(out); err != nil {
		return fmt.Errorf("%w: bad answer: %v", ErrUnavailable, err)
	}
	return nil
}

// JSON encodes v as a request body.
func JSON(v any) io.Reader {
	b, _ := json.Marshal(v)
	return strings.NewReader(string(b))
}
