package api

import (
	"net/http"
	"net/mail"
	"regexp"
	"strconv"
	"unicode/utf8"

	"github.com/google/uuid"
)

var walletRe = regexp.MustCompile(`^0x[0-9a-fA-F]{40}$`)

func validEmail(s string) bool {
	a, err := mail.ParseAddress(s)
	return err == nil && a.Address == s
}

func validWallet(p *string) bool { return p == nil || walletRe.MatchString(*p) }

func lenBetween(s string, min, max int) bool {
	n := utf8.RuneCountInString(s)
	return n >= min && n <= max
}

// parseLimit reads ?limit= (1–100, default 20).
func parseLimit(r *http.Request) (int, bool) {
	v := r.URL.Query().Get("limit")
	if v == "" {
		return 20, true
	}
	n, err := strconv.Atoi(v)
	return n, err == nil && n >= 1 && n <= 100
}

// pathUUID reads a {name} path segment as a UUID.
func pathUUID(r *http.Request, name string) (uuid.UUID, bool) {
	id, err := uuid.Parse(r.PathValue(name))
	return id, err == nil
}
