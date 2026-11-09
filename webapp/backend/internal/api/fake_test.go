package api

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/ecochain/backend/internal/chain"
	"github.com/ecochain/backend/internal/model"
	"github.com/ecochain/backend/internal/store"
	"github.com/ecochain/backend/internal/verify"
	"github.com/google/uuid"
)

// fakeStore is an in-memory store for the paths where a database is present.
// Anything not set up falls through to store.Null.
type fakeStore struct {
	store.Null
	mu       sync.Mutex
	users    map[uuid.UUID]model.User
	emails   map[string]bool
	entities map[uuid.UUID]model.Entity
	dpps     map[uuid.UUID]model.DPPRecord
	anchors  map[uuid.UUID]string
}

func newFakeStore() *fakeStore {
	return &fakeStore{
		users: map[uuid.UUID]model.User{}, emails: map[string]bool{},
		entities: map[uuid.UUID]model.Entity{}, dpps: map[uuid.UUID]model.DPPRecord{},
		anchors: map[uuid.UUID]string{},
	}
}

func (f *fakeStore) CreateUser(_ context.Context, u model.User) (model.User, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	if f.emails[u.Email] {
		return model.User{}, store.ErrConflict
	}
	f.emails[u.Email], f.users[u.UserID] = true, u
	return u, nil
}

func (f *fakeStore) GetUser(_ context.Context, id uuid.UUID) (model.User, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	u, ok := f.users[id]
	if !ok {
		return model.User{}, store.ErrNotFound
	}
	return u, nil
}

func (f *fakeStore) GetEntity(_ context.Context, id uuid.UUID) (model.Entity, error) {
	e, ok := f.entities[id]
	if !ok {
		return model.Entity{}, store.ErrNotFound
	}
	return e, nil
}

func (f *fakeStore) CreateSession(context.Context, model.RecyclingSession, uuid.UUID) error {
	return nil
}

func (f *fakeStore) CreateDpp(_ context.Context, d model.DPPRecord, _ time.Time) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	if _, ok := f.dpps[d.DppID]; ok {
		return store.ErrConflict
	}
	f.dpps[d.DppID] = d
	return nil
}

func (f *fakeStore) GetDpp(_ context.Context, id uuid.UUID) (model.DPPRecord, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	d, ok := f.dpps[id]
	if !ok {
		return model.DPPRecord{}, store.ErrNotFound
	}
	return d, nil
}

func (f *fakeStore) AddDppVersion(_ context.Context, d model.DPPRecord, _ time.Time) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.dpps[d.DppID] = d
	return nil
}

func (f *fakeStore) SetAnchor(_ context.Context, id uuid.UUID, _ int, tx string) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.anchors[id] = tx
	return nil
}

func (f *fakeStore) anchor(id uuid.UUID) string {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.anchors[id]
}

// newTest builds a server. st nil → store.Null; empty URLs → PT5/PT6 not configured.
func newTest(st store.Store, chainURL, verifierURL string) *Server {
	if st == nil {
		st = store.Null{}
	}
	return New(Deps{
		Store:           st,
		Chain:           chain.NewHTTP(chainURL, time.Second),
		Verifier:        verify.NewHTTP(verifierURL, time.Second),
		UpstreamTimeout: time.Second,
	})
}

func req(method, path, body string) *http.Request {
	var r io.Reader
	if body != "" {
		r = strings.NewReader(body)
	}
	q := httptest.NewRequest(method, path, r)
	if body != "" {
		q.Header.Set("Content-Type", "application/json")
	}
	return q
}

func decode[T any](t *testing.T, rec *httptest.ResponseRecorder) T {
	t.Helper()
	var v T
	if err := json.Unmarshal(rec.Body.Bytes(), &v); err != nil {
		t.Fatalf("decode %q: %v", rec.Body.String(), err)
	}
	return v
}

func wantStatus(t *testing.T, rec *httptest.ResponseRecorder, code int) {
	t.Helper()
	if rec.Code != code {
		t.Fatalf("status %d, want %d: %s", rec.Code, code, rec.Body.String())
	}
}
