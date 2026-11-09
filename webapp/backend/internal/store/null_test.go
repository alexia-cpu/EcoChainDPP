package store

import (
	"context"
	"encoding/json"
	"errors"
	"testing"
	"time"

	"github.com/ecochain/backend/internal/model"
	"github.com/google/uuid"
)

func TestNullUnavailable(t *testing.T) {
	ctx, n, id := context.Background(), Null{}, uuid.New()
	calls := map[string]func() error{
		"CreateUser": func() error { _, err := n.CreateUser(ctx, model.User{}); return err },
		"GetUser":    func() error { _, err := n.GetUser(ctx, id); return err },
		"UpdateUser": func() error { _, err := n.UpdateUser(ctx, id, UserPatch{}); return err },
		"ListDeposits": func() error {
			_, _, err := n.ListDeposits(ctx, id, 20, "")
			return err
		},
		"GetEntity":       func() error { _, err := n.GetEntity(ctx, id); return err },
		"CreateSession":   func() error { return n.CreateSession(ctx, model.RecyclingSession{}, id) },
		"CloseSession":    func() error { return n.CloseSession(ctx, id, id) },
		"CreateDpp":       func() error { return n.CreateDpp(ctx, model.DPPRecord{}, time.Now()) },
		"GetDpp":          func() error { _, err := n.GetDpp(ctx, id); return err },
		"ListDpps":        func() error { _, _, err := n.ListDpps(ctx, DppFilter{}); return err },
		"AddDppVersion":   func() error { return n.AddDppVersion(ctx, model.DPPRecord{}, time.Now()) },
		"ListDppVersions": func() error { _, err := n.ListDppVersions(ctx, id); return err },
		"GetDppVersion":   func() error { _, err := n.GetDppVersion(ctx, id, 1); return err },
		"SetAnchor":       func() error { return n.SetAnchor(ctx, id, 1, "0x") },
	}
	for name, call := range calls {
		if err := call(); !errors.Is(err, ErrUnavailable) {
			t.Errorf("%s: err = %v", name, err)
		}
	}
}

func TestPageJSON(t *testing.T) {
	b, _ := json.Marshal(model.NewPage([]model.Deposit(nil), nil))
	if string(b) != `{"items":[],"nextCursor":null}` {
		t.Fatalf("got %s", b)
	}
}

func TestUserJSONNulls(t *testing.T) {
	b, _ := json.Marshal(model.User{Roles: []string{"CITIZEN"}})
	var m map[string]any
	json.Unmarshal(b, &m)
	for _, k := range []string{"walletAddress", "entityId", "tokenBalance"} {
		if v, ok := m[k]; !ok || v != nil {
			t.Errorf("%s = %v (present %v), want null", k, v, ok)
		}
	}
}
