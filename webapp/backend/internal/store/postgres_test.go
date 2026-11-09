package store

import (
	"context"
	"errors"
	"os"
	"testing"
	"time"

	"github.com/ecochain/backend/internal/model"
	"github.com/google/uuid"
)

// Integration tests: they run only when TEST_DATABASE_URL points at a disposable database.
func testPG(t *testing.T) *Postgres {
	t.Helper()
	url := os.Getenv("TEST_DATABASE_URL")
	if url == "" {
		t.Skip("TEST_DATABASE_URL not set")
	}
	pg, err := NewPostgres(context.Background(), url)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(pg.Close)
	return pg
}

func citizen() model.User {
	return model.User{UserID: uuid.New(), Email: uuid.NewString() + "@upc.edu", DisplayName: "Ana",
		AccountType: "CITIZEN", Roles: []string{"CITIZEN"}}
}

func TestPgUserRoundTrip(t *testing.T) {
	pg, ctx := testPG(t), context.Background()
	u := citizen()
	if _, err := pg.CreateUser(ctx, u); err != nil {
		t.Fatal(err)
	}
	wallet, name := "0x1111111111111111111111111111111111111111", "Bea"
	got, err := pg.UpdateUser(ctx, u.UserID, UserPatch{DisplayName: &name, WalletAddress: &wallet})
	if err != nil || got.DisplayName != "Bea" || *got.WalletAddress != wallet || got.Email != u.Email || got.Roles[0] != "CITIZEN" {
		t.Fatalf("%+v %v", got, err)
	}
	got, err = pg.GetUser(ctx, u.UserID)
	if err != nil || got.DisplayName != "Bea" {
		t.Fatalf("%+v %v", got, err)
	}
	if _, err := pg.GetUser(ctx, uuid.New()); !errors.Is(err, ErrNotFound) {
		t.Fatalf("err %v", err)
	}
}

func TestPgEmailConflict(t *testing.T) {
	pg, ctx := testPG(t), context.Background()
	u := citizen()
	pg.CreateUser(ctx, u)
	u.UserID = uuid.New()
	if _, err := pg.CreateUser(ctx, u); !errors.Is(err, ErrConflict) {
		t.Fatalf("err %v", err)
	}
}

func TestPgEntity(t *testing.T) {
	pg, ctx := testPG(t), context.Background()
	id := uuid.New()
	_, err := pg.pool.Exec(ctx, `INSERT INTO entities (entity_id, name, roles, did, eth_address, active)
		VALUES ($1, 'Punt Net', '{RECYCLING_POINT}', 'did:web:x', '0x1111111111111111111111111111111111111111', true)`, id)
	if err != nil {
		t.Fatal(err)
	}
	e, err := pg.GetEntity(ctx, id)
	if err != nil || e.Name != "Punt Net" || e.Roles[0] != "RECYCLING_POINT" || !e.Active {
		t.Fatalf("%+v %v", e, err)
	}
}

func TestPgDepositsPagination(t *testing.T) {
	pg, ctx := testPG(t), context.Background()
	u := citizen()
	pg.CreateUser(ctx, u)
	point := uuid.New()
	base := time.Now().Add(-time.Hour)
	for i := range 25 {
		_, err := pg.pool.Exec(ctx, `INSERT INTO deposits (deposit_id, product_id, citizen_id, point_id, result, reasons,
			reward_status, reward_amount, created_at) VALUES ($1, 'https://x', $2, $3, 'ACCEPTED', '{}', 'PENDING', '10', $4)`,
			uuid.New(), u.UserID, point, base.Add(time.Duration(i)*time.Minute))
		if err != nil {
			t.Fatal(err)
		}
	}
	first, next, err := pg.ListDeposits(ctx, u.UserID, 20, "")
	if err != nil || len(first) != 20 || next == nil {
		t.Fatalf("first page %d %v %v", len(first), next, err)
	}
	if !first[0].CreatedAt.After(first[19].CreatedAt) || first[0].Reward == nil || first[0].Reward.Amount != "10" {
		t.Fatalf("order or reward wrong: %+v", first[0])
	}
	second, next, err := pg.ListDeposits(ctx, u.UserID, 20, *next)
	if err != nil || len(second) != 5 || next != nil {
		t.Fatalf("second page %d %v %v", len(second), next, err)
	}
	if _, _, err := pg.ListDeposits(ctx, u.UserID, 20, "garbage"); err == nil {
		t.Fatal("bad cursor accepted")
	}
}

func TestPgSessions(t *testing.T) {
	pg, ctx := testPG(t), context.Background()
	owner := uuid.New()
	s := model.RecyclingSession{SessionID: uuid.New(), PointID: uuid.New(), ExpiresAt: time.Now().Add(5 * time.Minute)}
	if err := pg.CreateSession(ctx, s, owner); err != nil {
		t.Fatal(err)
	}
	if err := pg.CloseSession(ctx, s.SessionID, uuid.New()); !errors.Is(err, ErrNotFound) {
		t.Fatalf("wrong owner: %v", err)
	}
	if err := pg.CloseSession(ctx, s.SessionID, owner); err != nil {
		t.Fatal(err)
	}
}

func dpp(version int, validFrom time.Time) model.DPPRecord {
	return model.DPPRecord{Version: version, Credential: "a.b.c", CredentialDigest: "0xd" + string(rune('0'+version)),
		Decoded: []byte(`{"credentialSubject":{"batchNumber":"B1"}}`), Status: "MANUFACTURED",
		CreatedAt: time.Now(), Issuer: "did:web:maker", ValidFrom: validFrom}
}

func TestPgDppVersions(t *testing.T) {
	pg, ctx := testPG(t), context.Background()
	id := uuid.New()
	v1 := dpp(1, time.Date(2026, 11, 1, 0, 0, 0, 0, time.UTC))
	v1.DppID, v1.ProductID = id, "https://id.ecochain.local/dpp/"+id.String()
	if err := pg.CreateDpp(ctx, v1, v1.ValidFrom); err != nil {
		t.Fatal(err)
	}
	if err := pg.CreateDpp(ctx, v1, v1.ValidFrom); !errors.Is(err, ErrConflict) {
		t.Fatalf("duplicate: %v", err)
	}
	v2 := v1
	v2.Version, v2.Credential, v2.CredentialDigest, v2.ValidFrom = 2, "d.e.f", "0xd2", v1.ValidFrom.Add(24*time.Hour)
	if err := pg.AddDppVersion(ctx, v2, v2.ValidFrom); err != nil {
		t.Fatal(err)
	}
	got, err := pg.GetDpp(ctx, id)
	if err != nil || got.Version != 2 || got.Credential != "d.e.f" || got.Issuer != "did:web:maker" || !got.ValidFrom.Equal(v2.ValidFrom) {
		t.Fatalf("%+v %v", got, err)
	}
	versions, err := pg.ListDppVersions(ctx, id)
	if err != nil || len(versions) != 2 || versions[0].SupersededAt == nil || versions[1].SupersededAt != nil {
		t.Fatalf("%+v %v", versions, err)
	}
	if jwt, err := pg.GetDppVersion(ctx, id, 1); err != nil || jwt != "a.b.c" {
		t.Fatalf("%q %v", jwt, err)
	}
	if _, err := pg.GetDppVersion(ctx, id, 3); !errors.Is(err, ErrNotFound) {
		t.Fatalf("err %v", err)
	}
	if _, err := pg.ListDppVersions(ctx, uuid.New()); !errors.Is(err, ErrNotFound) {
		t.Fatalf("err %v", err)
	}
	items, _, err := pg.ListDpps(ctx, DppFilter{BatchNumber: "B1", Status: "MANUFACTURED", Limit: 100})
	if err != nil || len(items) == 0 {
		t.Fatalf("list %d %v", len(items), err)
	}
}

func TestPgSetAnchor(t *testing.T) {
	pg, ctx := testPG(t), context.Background()
	id := uuid.New()
	d := dpp(1, time.Now())
	d.DppID, d.ProductID = id, "https://id.ecochain.local/dpp/"+id.String()
	pg.CreateDpp(ctx, d, d.ValidFrom)
	if err := pg.SetAnchor(ctx, id, 1, "0xtx"); err != nil {
		t.Fatal(err)
	}
	got, _ := pg.GetDpp(ctx, id)
	if got.AnchorTxHash == nil || *got.AnchorTxHash != "0xtx" {
		t.Fatalf("anchor %v", got.AnchorTxHash)
	}
}

func TestPgNulIsInvalid(t *testing.T) {
	pg, ctx := testPG(t), context.Background()
	u := citizen()
	pg.CreateUser(ctx, u)
	name := "a\x00b"
	if _, err := pg.UpdateUser(ctx, u.UserID, UserPatch{DisplayName: &name}); !errors.Is(err, ErrInvalid) {
		t.Fatalf("err %v", err)
	}
}
