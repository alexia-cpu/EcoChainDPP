// Package vcjwt reads a Verifiable Credential secured as a compact JWS (VC-JWT).
// It does not check the signature: that is the verifier's job (PT6).
package vcjwt

import (
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"regexp"
	"strings"
	"time"

	"github.com/google/uuid"
)

var compactJWS = regexp.MustCompile(`^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$`)

type Credential struct {
	Raw     string
	Payload json.RawMessage
	// From the DPP payload (schemas/dpp.schema.json).
	ProductID   string // credentialSubject.id, the QR content
	ItemNumber  uuid.UUID
	BatchNumber string
	ValidFrom   time.Time
	Issuer      string // issuer.id
}

func Parse(jwt string) (Credential, error) {
	if !compactJWS.MatchString(jwt) {
		return Credential{}, errors.New("not a compact JWS")
	}
	payload, err := base64.RawURLEncoding.DecodeString(strings.Split(jwt, ".")[1])
	if err != nil {
		return Credential{}, fmt.Errorf("payload is not base64url: %w", err)
	}
	var p struct {
		Issuer            json.RawMessage `json:"issuer"`
		ValidFrom         time.Time       `json:"validFrom"`
		CredentialSubject struct {
			ID          string `json:"id"`
			ItemNumber  string `json:"itemNumber"`
			BatchNumber string `json:"batchNumber"`
		} `json:"credentialSubject"`
	}
	if err := json.Unmarshal(payload, &p); err != nil {
		return Credential{}, fmt.Errorf("payload is not a credential: %w", err)
	}
	item, err := uuid.Parse(p.CredentialSubject.ItemNumber)
	if err != nil {
		return Credential{}, errors.New("credentialSubject.itemNumber must be a UUID")
	}
	return Credential{
		Raw: jwt, Payload: payload, ProductID: p.CredentialSubject.ID, ItemNumber: item,
		BatchNumber: p.CredentialSubject.BatchNumber, ValidFrom: p.ValidFrom, Issuer: issuerID(p.Issuer),
	}, nil
}

// issuerID accepts both forms VCDM allows: "did:…" or {"id": "did:…"}.
func issuerID(raw json.RawMessage) string {
	var s string
	if json.Unmarshal(raw, &s) == nil {
		return s
	}
	var o struct {
		ID string `json:"id"`
	}
	json.Unmarshal(raw, &o)
	return o.ID
}

// Digest is the sha256 of the JWT as the contract's Hash32 ("0x" + 64 lowercase hex).
func Digest(jwt string) string {
	sum := sha256.Sum256([]byte(jwt))
	return "0x" + hex.EncodeToString(sum[:])
}
