package vcjwt

import (
	"testing"
	"time"

	"github.com/google/uuid"
)

func TestParseOK(t *testing.T) {
	item := uuid.New()
	jwt := Build(map[string]any{
		"issuer":    map[string]any{"id": "did:web:api.ecochain.local:v1:entities:x"},
		"validFrom": "2026-11-01T10:00:00Z",
		"credentialSubject": map[string]any{
			"id": "https://id.ecochain.local/dpp/" + item.String(), "itemNumber": item.String(), "batchNumber": "B1",
		},
	})
	c, err := Parse(jwt)
	if err != nil {
		t.Fatal(err)
	}
	if c.Raw != jwt || c.ItemNumber != item || c.BatchNumber != "B1" ||
		c.ProductID != "https://id.ecochain.local/dpp/"+item.String() ||
		c.Issuer != "did:web:api.ecochain.local:v1:entities:x" ||
		!c.ValidFrom.Equal(time.Date(2026, 11, 1, 10, 0, 0, 0, time.UTC)) {
		t.Fatalf("credential %+v", c)
	}
}

func TestParseIssuerString(t *testing.T) {
	c, err := Parse(Build(map[string]any{
		"issuer": "did:web:a", "validFrom": "2026-11-01T10:00:00Z",
		"credentialSubject": map[string]any{"id": "https://x", "itemNumber": uuid.NewString()},
	}))
	if err != nil || c.Issuer != "did:web:a" {
		t.Fatalf("%+v %v", c, err)
	}
}

func TestParseNotJWT(t *testing.T) {
	for _, s := range []string{"", "abc", "a.b", "a.b.c.d", "a.b!.c"} {
		if _, err := Parse(s); err == nil {
			t.Errorf("%q parsed", s)
		}
	}
}

func TestParseBadPayload(t *testing.T) {
	for _, s := range []string{
		"eyJhbGciOiJFUzI1NksifQ.bm90LWpzb24.c2ln",                                     // payload not JSON
		Build(map[string]any{"credentialSubject": map[string]any{}}),                  // no itemNumber
		Build(map[string]any{"credentialSubject": map[string]any{"itemNumber": "x"}}), // not a uuid
	} {
		if _, err := Parse(s); err == nil {
			t.Errorf("%q parsed", s)
		}
	}
}

func TestDigest(t *testing.T) {
	// sha256("a.b.c")
	if got := Digest("a.b.c"); got != "0x845e30448809e2bc8958eb025bfc795235d13b077a53d0c3abbd2385170dc9b8" {
		t.Fatalf("digest %q", got)
	}
}
