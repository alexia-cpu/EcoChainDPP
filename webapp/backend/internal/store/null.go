package store

import (
	"context"
	"time"

	"github.com/ecochain/backend/internal/model"
	"github.com/google/uuid"
)

// Null is the store used while there is no database: every call reports ErrUnavailable.
type Null struct{}

var _ Store = Null{}

func (Null) CreateUser(context.Context, model.User) (model.User, error) {
	return model.User{}, ErrUnavailable
}
func (Null) GetUser(context.Context, uuid.UUID) (model.User, error) {
	return model.User{}, ErrUnavailable
}
func (Null) UpdateUser(context.Context, uuid.UUID, UserPatch) (model.User, error) {
	return model.User{}, ErrUnavailable
}
func (Null) ListDeposits(context.Context, uuid.UUID, int, string) ([]model.Deposit, *string, error) {
	return nil, nil, ErrUnavailable
}
func (Null) GetEntity(context.Context, uuid.UUID) (model.Entity, error) {
	return model.Entity{}, ErrUnavailable
}
func (Null) CreateSession(context.Context, model.RecyclingSession, uuid.UUID) error {
	return ErrUnavailable
}
func (Null) CloseSession(context.Context, uuid.UUID, uuid.UUID) error { return ErrUnavailable }
func (Null) CreateDpp(context.Context, model.DPPRecord, time.Time) error {
	return ErrUnavailable
}
func (Null) GetDpp(context.Context, uuid.UUID) (model.DPPRecord, error) {
	return model.DPPRecord{}, ErrUnavailable
}
func (Null) ListDpps(context.Context, DppFilter) ([]model.DPPRecord, *string, error) {
	return nil, nil, ErrUnavailable
}
func (Null) AddDppVersion(context.Context, model.DPPRecord, time.Time) error {
	return ErrUnavailable
}
func (Null) ListDppVersions(context.Context, uuid.UUID) ([]model.DPPVersionSummary, error) {
	return nil, ErrUnavailable
}
func (Null) GetDppVersion(context.Context, uuid.UUID, int) (string, error) {
	return "", ErrUnavailable
}
func (Null) SetAnchor(context.Context, uuid.UUID, int, string) error { return ErrUnavailable }
