package api

import (
	"context"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/ecochain/backend/internal/model"
	"github.com/ecochain/backend/internal/store"
	"github.com/google/uuid"
)

func TestLoginReturnsTokenPair(t *testing.T) {
	rec := do(t, newTest(nil, "", ""), req("POST", "/v1/auth/login", `{"email":"demo@upc.edu","password":"x"}`))
	wantStatus(t, rec, 200)
	p := decode[model.TokenPair](t, rec)
	if p.AccessToken == "" || p.RefreshToken == "" || p.ExpiresIn != 900 || p.TokenType != "Bearer" {
		t.Fatalf("pair %+v", p)
	}
}

func TestLoginBadBody422(t *testing.T) {
	rec := do(t, newTest(nil, "", ""), req("POST", "/v1/auth/login", `{"email":"demo@upc.edu"}`))
	wantStatus(t, rec, 422)
}

func TestRefreshReturnsTokenPair(t *testing.T) {
	s := newTest(nil, "", "")
	wantStatus(t, do(t, s, req("POST", "/v1/auth/refresh", `{"refreshToken":"abc"}`)), 200)
	wantStatus(t, do(t, s, req("POST", "/v1/auth/refresh", `{}`)), 422)
}

func TestRegisterNoDB201(t *testing.T) {
	rec := do(t, newTest(nil, "", ""), req("POST", "/v1/auth/register",
		`{"email":"a@upc.edu","password":"0123456789","displayName":"Ana"}`))
	wantStatus(t, rec, 201)
	u := decode[model.User](t, rec)
	if u.UserID != uuid.Nil || u.Email != "a@upc.edu" || u.DisplayName != "Ana" || u.AccountType != "CITIZEN" ||
		len(u.Roles) != 1 || u.Roles[0] != "CITIZEN" {
		t.Fatalf("user %+v", u)
	}
}

func TestRegisterValidation422(t *testing.T) {
	s := newTest(nil, "", "")
	for _, body := range []string{
		`{"email":"a@upc.edu","password":"short","displayName":"Ana"}`,
		`{"email":"not-an-email","password":"0123456789","displayName":"Ana"}`,
		`{"email":"a@upc.edu","password":"0123456789","displayName":""}`,
		`{"email":"a@upc.edu","password":"0123456789","displayName":"Ana","walletAddress":"0x12"}`,
	} {
		rec := do(t, s, req("POST", "/v1/auth/register", body))
		if rec.Code != 422 {
			t.Errorf("%s → %d", body, rec.Code)
		}
	}
}

func TestRegisterConflict409(t *testing.T) {
	s := newTest(newFakeStore(), "", "")
	body := `{"email":"a@upc.edu","password":"0123456789","displayName":"Ana"}`
	wantStatus(t, do(t, s, req("POST", "/v1/auth/register", body)), 201)
	wantStatus(t, do(t, s, req("POST", "/v1/auth/register", body)), 409)
}

func TestGetMeZeroUser(t *testing.T) {
	rec := do(t, newTest(nil, "", ""), req("GET", "/v1/users/me", ""))
	wantStatus(t, rec, 200)
	u := decode[model.User](t, rec)
	if u.TokenBalance == nil || *u.TokenBalance != "0" || len(u.Roles) != 1 || u.Roles[0] != "CITIZEN" || u.AccountType != "CITIZEN" {
		t.Fatalf("user %+v", u)
	}
}

func TestGetMeBalanceFromChain(t *testing.T) {
	pt5 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte(`{"balance":"1500"}`))
	}))
	defer pt5.Close()
	fs := newFakeStore()
	wallet := "0x1111111111111111111111111111111111111111"
	fs.users[uuid.Nil] = model.User{UserID: uuid.Nil, AccountType: "CITIZEN", Roles: []string{"CITIZEN"}, WalletAddress: &wallet}
	u := decode[model.User](t, do(t, newTest(fs, pt5.URL, ""), req("GET", "/v1/users/me", "")))
	if u.TokenBalance == nil || *u.TokenBalance != "1500" {
		t.Fatalf("balance %v", u.TokenBalance)
	}
}

func TestGetMeSlowChainFallsBackToZero(t *testing.T) {
	pt5 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		<-r.Context().Done()
	}))
	defer pt5.Close()
	fs := newFakeStore()
	wallet := "0x1111111111111111111111111111111111111111"
	fs.users[uuid.Nil] = model.User{UserID: uuid.Nil, AccountType: "CITIZEN", Roles: []string{"CITIZEN"}, WalletAddress: &wallet}
	start := time.Now()
	u := decode[model.User](t, do(t, newTest(fs, pt5.URL, ""), req("GET", "/v1/users/me", "")))
	if *u.TokenBalance != "0" || time.Since(start) > 2*time.Second {
		t.Fatalf("balance %v after %v", *u.TokenBalance, time.Since(start))
	}
}

func TestUpdateMeEchoes(t *testing.T) {
	rec := do(t, newTest(nil, "", ""), req("PATCH", "/v1/users/me",
		`{"displayName":"Ana","walletAddress":"0x1111111111111111111111111111111111111111"}`))
	wantStatus(t, rec, 200)
	u := decode[model.User](t, rec)
	if u.DisplayName != "Ana" || u.WalletAddress == nil || *u.TokenBalance != "0" {
		t.Fatalf("user %+v", u)
	}
}

func TestUpdateMeUnknownField422(t *testing.T) {
	wantStatus(t, do(t, newTest(nil, "", ""), req("PATCH", "/v1/users/me", `{"email":"x@y.z"}`)), 422)
}

func TestUpdateMeBadWallet422(t *testing.T) {
	wantStatus(t, do(t, newTest(nil, "", ""), req("PATCH", "/v1/users/me", `{"walletAddress":"nope"}`)), 422)
}

func TestMyDepositsEmpty(t *testing.T) {
	rec := do(t, newTest(nil, "", ""), req("GET", "/v1/users/me/deposits?limit=20", ""))
	wantStatus(t, rec, 200)
	if rec.Body.String() != "{\"items\":[],\"nextCursor\":null}\n" {
		t.Fatalf("body %q", rec.Body.String())
	}
}

func TestMyDepositsLimit422(t *testing.T) {
	s := newTest(nil, "", "")
	for _, q := range []string{"limit=0", "limit=101", "limit=abc"} {
		if rec := do(t, s, req("GET", "/v1/users/me/deposits?"+q, "")); rec.Code != 422 {
			t.Errorf("%s → %d", q, rec.Code)
		}
	}
}

func TestGetEntity404(t *testing.T) {
	s := newTest(nil, "", "")
	wantStatus(t, do(t, s, req("GET", "/v1/entities/"+uuid.NewString(), "")), 404)
	wantStatus(t, do(t, s, req("GET", "/v1/entities/not-a-uuid", "")), 404)
}

func TestGetEntityFound(t *testing.T) {
	fs := newFakeStore()
	id := uuid.New()
	fs.entities[id] = model.Entity{EntityID: id, Name: "Punt Net", Roles: []string{"RECYCLING_POINT"}}
	e := decode[model.Entity](t, do(t, newTest(fs, "", ""), req("GET", "/v1/entities/"+id.String(), "")))
	if e.Name != "Punt Net" {
		t.Fatalf("entity %+v", e)
	}
}

func TestOpenSessionNoDB201(t *testing.T) {
	point := uuid.New()
	rec := do(t, newTest(nil, "", ""), req("POST", "/v1/recycling/sessions", `{"pointId":"`+point.String()+`"}`))
	wantStatus(t, rec, 201)
	sess := decode[model.RecyclingSession](t, rec)
	if sess.PointID != point || sess.SessionID == uuid.Nil {
		t.Fatalf("session %+v", sess)
	}
	if d := time.Until(sess.ExpiresAt); d < 5*time.Minute-5*time.Second || d > 5*time.Minute+5*time.Second {
		t.Fatalf("expires in %v", d)
	}
}

func TestOpenSessionBadPoint422(t *testing.T) {
	wantStatus(t, do(t, newTest(nil, "", ""), req("POST", "/v1/recycling/sessions", `{"pointId":"x"}`)), 422)
}

func TestOpenSessionNotARecyclingPoint404(t *testing.T) {
	fs := newFakeStore()
	maker := uuid.New()
	fs.entities[maker] = model.Entity{EntityID: maker, Roles: []string{"MANUFACTURER"}}
	s := newTest(fs, "", "")
	wantStatus(t, do(t, s, req("POST", "/v1/recycling/sessions", `{"pointId":"`+maker.String()+`"}`)), 404)
	wantStatus(t, do(t, s, req("POST", "/v1/recycling/sessions", `{"pointId":"`+uuid.NewString()+`"}`)), 404)
}

func TestCloseSession204(t *testing.T) {
	wantStatus(t, do(t, newTest(nil, "", ""), req("DELETE", "/v1/recycling/sessions/"+uuid.NewString(), "")), 204)
}

// badCursorStore answers every list with store.ErrBadCursor, as Postgres does for a forged cursor.
type badCursorStore struct{ store.Null }

func (badCursorStore) ListDeposits(context.Context, uuid.UUID, int, string) ([]model.Deposit, *string, error) {
	return nil, nil, store.ErrBadCursor
}

func (badCursorStore) ListDpps(context.Context, store.DppFilter) ([]model.DPPRecord, *string, error) {
	return nil, nil, store.ErrBadCursor
}

func TestBadCursor422(t *testing.T) {
	s := newTest(badCursorStore{}, "", "")
	wantStatus(t, do(t, s, req("GET", "/v1/users/me/deposits?cursor=x", "")), 422)
	wantStatus(t, do(t, s, req("GET", "/v1/dpp?cursor=x", "")), 422)
}
