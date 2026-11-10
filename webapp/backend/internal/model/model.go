// Package model has the JSON shapes of the operations the bridge answers itself
// (components.schemas in pt2-dpp-api/api/openapi.yaml).
// Nullable fields are pointers without omitempty, so they serialise as null.
package model

import (
	"time"

	"github.com/google/uuid"
)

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
