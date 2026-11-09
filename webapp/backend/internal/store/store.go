// Package store is the user database: accounts, entities, recycling sessions, deposits
// and DPPs.
package store

import (
	"context"
	"errors"
	"time"

	"github.com/ecochain/backend/internal/model"
	"github.com/ecochain/backend/internal/upstream"
	"github.com/google/uuid"
)

var (
	// ErrUnavailable: there is no database (or it did not answer). Callers use zero values.
	ErrUnavailable = upstream.ErrUnavailable
	ErrNotFound    = errors.New("not found")
	ErrConflict    = errors.New("conflict")
	// ErrInvalid: the database refused the data itself (e.g. a NUL byte in text).
	ErrInvalid = errors.New("invalid data")
)

type UserPatch struct {
	DisplayName   *string
	WalletAddress *string
}

type DppFilter struct {
	BatchNumber string
	Status      string
	Limit       int
	Cursor      string
}

type Store interface {
	// CreateUser fails with ErrConflict if the email is taken.
	CreateUser(ctx context.Context, u model.User) (model.User, error)
	GetUser(ctx context.Context, id uuid.UUID) (model.User, error)
	UpdateUser(ctx context.Context, id uuid.UUID, p UserPatch) (model.User, error)
	// ListDeposits is newest first; the returned cursor is nil on the last page.
	ListDeposits(ctx context.Context, citizenID uuid.UUID, limit int, cursor string) ([]model.Deposit, *string, error)

	GetEntity(ctx context.Context, id uuid.UUID) (model.Entity, error)

	CreateSession(ctx context.Context, s model.RecyclingSession, citizenID uuid.UUID) error
	// CloseSession fails with ErrNotFound if the session is not the citizen's.
	CloseSession(ctx context.Context, sessionID, citizenID uuid.UUID) error

	// CreateDpp stores version 1; ErrConflict if the dppId or productId exists.
	CreateDpp(ctx context.Context, d model.DPPRecord, validFrom time.Time) error
	// GetDpp returns the DPP with its current version.
	GetDpp(ctx context.Context, id uuid.UUID) (model.DPPRecord, error)
	ListDpps(ctx context.Context, f DppFilter) ([]model.DPPRecord, *string, error)
	// AddDppVersion stores d.Version and marks the previous version superseded.
	AddDppVersion(ctx context.Context, d model.DPPRecord, validFrom time.Time) error
	ListDppVersions(ctx context.Context, id uuid.UUID) ([]model.DPPVersionSummary, error)
	GetDppVersion(ctx context.Context, id uuid.UUID, version int) (credential string, err error)
	SetAnchor(ctx context.Context, dppID uuid.UUID, version int, txHash string) error
}
