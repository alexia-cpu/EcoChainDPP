// Package verify is the connection to the credential verification module (PT6).
package verify

import (
	"context"
	"strings"
	"time"

	"github.com/ecochain/backend/internal/upstream"
)

// Checks uses the contract's names (VerificationResult.checks).
type Checks struct {
	HeaderValid           bool  `json:"headerValid"`
	DidResolved           bool  `json:"didResolved"`
	SignatureValid        bool  `json:"signatureValid"`
	SchemaValid           bool  `json:"schemaValid"`
	IssuerIsManufacturer  bool  `json:"issuerIsManufacturer"`
	MassFractionsSumToOne bool  `json:"massFractionsSumToOne"`
	WithinValidity        bool  `json:"withinValidity"`
	ManufacturerActive    bool  `json:"manufacturerActive"`
	NotRevoked            *bool `json:"notRevoked"`
	OnChainAnchorMatches  *bool `json:"onChainAnchorMatches"`
}

type Result struct {
	Checks Checks   `json:"checks"`
	Errors []string `json:"errors"`
}

// Verifier is PT6. Verify returns upstream.ErrUnavailable when PT6 is not configured
// or does not answer.
type Verifier interface {
	Verify(ctx context.Context, jwt string) (Result, error)
}

// PT6 has not published an API yet. Assumed wire format:
//
//	POST {base}/verify, body = the VC-JWT, Content-Type application/vc+jwt
//	→ {"checks": {…contract check names…}, "errors": [...]}
const verifyPath = "/verify"

type httpVerifier struct{ c upstream.Client }

func NewHTTP(baseURL string, timeout time.Duration) Verifier {
	return httpVerifier{upstream.NewClient(baseURL, timeout)}
}

func (h httpVerifier) Verify(ctx context.Context, jwt string) (Result, error) {
	var out Result
	err := h.c.Do(ctx, "POST", verifyPath, "application/vc+jwt", strings.NewReader(jwt), &out)
	return out, err
}
