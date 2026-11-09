package store

import (
	"encoding/base64"
	"errors"
	"strconv"
	"strings"
	"time"

	"github.com/google/uuid"
)

// A cursor is opaque to clients: the (created_at, id) of the last row of the page.
type cursor struct {
	at time.Time
	id uuid.UUID
}

func encodeCursor(at time.Time, id uuid.UUID) *string {
	s := base64.RawURLEncoding.EncodeToString([]byte(strconv.FormatInt(at.UnixMicro(), 10) + "|" + id.String()))
	return &s
}

// ErrBadCursor: the client sent a cursor this server did not issue.
var ErrBadCursor = errors.New("bad cursor")

func decodeCursor(s string) (*cursor, error) {
	if s == "" {
		return nil, nil
	}
	b, err := base64.RawURLEncoding.DecodeString(s)
	if err != nil {
		return nil, ErrBadCursor
	}
	at, id, ok := strings.Cut(string(b), "|")
	micros, err1 := strconv.ParseInt(at, 10, 64)
	uid, err2 := uuid.Parse(id)
	if !ok || err1 != nil || err2 != nil {
		return nil, ErrBadCursor
	}
	return &cursor{at: time.UnixMicro(micros), id: uid}, nil
}
