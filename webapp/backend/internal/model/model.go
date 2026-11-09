// Package model has the contract's JSON shapes (components.schemas in api/openapi.yaml).
// Nullable fields are pointers without omitempty, so they serialise as null.
package model

import (
	"encoding/json"
	"time"

	"github.com/google/uuid"
)

type User struct {
	UserID        uuid.UUID  `json:"userId"`
	Email         string     `json:"email"`
	DisplayName   string     `json:"displayName"`
	AccountType   string     `json:"accountType"`
	Roles         []string   `json:"roles"`
	EntityID      *uuid.UUID `json:"entityId"`
	WalletAddress *string    `json:"walletAddress"`
	TokenBalance  *string    `json:"tokenBalance"`
}

type RegisterRequest struct {
	Email         string  `json:"email"`
	Password      string  `json:"password"`
	DisplayName   string  `json:"displayName"`
	WalletAddress *string `json:"walletAddress,omitempty"`
}

type LoginRequest struct {
	Email    string `json:"email"`
	Password string `json:"password"`
}

type TokenPair struct {
	AccessToken  string `json:"accessToken"`
	RefreshToken string `json:"refreshToken"`
	ExpiresIn    int    `json:"expiresIn"`
	TokenType    string `json:"tokenType"`
}

type Entity struct {
	EntityID     uuid.UUID `json:"entityId"`
	Name         string    `json:"name"`
	Roles        []string  `json:"roles"`
	RegisteredID string    `json:"registeredId,omitempty"`
	Did          string    `json:"did"`
	EthAddress   string    `json:"ethAddress"`
	Location     string    `json:"location,omitempty"`
	Active       bool      `json:"active"`
	CreatedAt    time.Time `json:"createdAt"`
}

type RecyclingSession struct {
	SessionID uuid.UUID `json:"sessionId"`
	PointID   uuid.UUID `json:"pointId"`
	ExpiresAt time.Time `json:"expiresAt"`
}

type MLClassification struct {
	MaterialCategory string  `json:"materialCategory"`
	Confidence       float64 `json:"confidence"`
	ModelVersion     string  `json:"modelVersion"`
}

type Reward struct {
	Status string  `json:"status"`
	Amount string  `json:"amount"`
	TxHash *string `json:"txHash"`
}

type Deposit struct {
	DepositID      uuid.UUID         `json:"depositId"`
	ProductID      string            `json:"productId"`
	DppID          *uuid.UUID        `json:"dppId"`
	CitizenID      uuid.UUID         `json:"citizenId"`
	PointID        uuid.UUID         `json:"pointId"`
	Result         string            `json:"result"`
	Reasons        []string          `json:"reasons"`
	Classification *MLClassification `json:"classification,omitempty"`
	Reward         *Reward           `json:"reward"`
	CreatedAt      time.Time         `json:"createdAt"`
}

type DPPRecord struct {
	DppID            uuid.UUID       `json:"dppId"`
	ProductID        string          `json:"productId"`
	Version          int             `json:"version"`
	Credential       string          `json:"credential"`
	CredentialDigest string          `json:"credentialDigest"`
	Decoded          json.RawMessage `json:"decoded"`
	Status           string          `json:"status"`
	AnchorTxHash     *string         `json:"anchorTxHash"`
	CreatedAt        time.Time       `json:"createdAt"`
	UpdatedAt        *time.Time      `json:"updatedAt,omitempty"`
	// Not in the JSON: needed to check new versions against the current one.
	Issuer    string    `json:"-"`
	ValidFrom time.Time `json:"-"`
}

type DPPVersionSummary struct {
	Version          int        `json:"version"`
	CredentialDigest string     `json:"credentialDigest"`
	ValidFrom        time.Time  `json:"validFrom"`
	CreatedAt        time.Time  `json:"createdAt"`
	SupersededAt     *time.Time `json:"supersededAt"`
	AnchorTxHash     *string    `json:"anchorTxHash"`
}

type VerificationResult struct {
	DppID  uuid.UUID `json:"dppId"`
	Valid  bool      `json:"valid"`
	Checks any       `json:"checks"`
	Errors []string  `json:"errors"`
}

// Page is a cursor-paginated list ({items, nextCursor}).
type Page[T any] struct {
	Items      []T     `json:"items"`
	NextCursor *string `json:"nextCursor"`
}

// NewPage never leaves Items nil, so an empty page is "items": [].
func NewPage[T any](items []T, next *string) Page[T] {
	if items == nil {
		items = []T{}
	}
	return Page[T]{Items: items, NextCursor: next}
}

// Lifecycle states (LifecycleStatus).
var LifecycleStatuses = []string{"MANUFACTURED", "IN_TRANSIT", "IN_STORE", "SOLD", "REUSED", "RECYCLED"}
