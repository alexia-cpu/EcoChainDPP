package api

import (
	"testing"
	"time"

	"github.com/ecochain/backend/internal/model"
	"github.com/google/uuid"
)

// These operations are not in pt2-dpp-api yet: the bridge answers them itself.

func TestDepositsStayLocal(t *testing.T) {
	rec := do(t, newTest(t, unusedPT2(t).URL), req("GET", "/v1/users/me/deposits?limit=20", ""))
	wantStatus(t, rec, 200)
	if rec.Body.String() != "{\"items\":[],\"nextCursor\":null}\n" {
		t.Fatalf("body %q", rec.Body.String())
	}
}

func TestDepositsLimit422(t *testing.T) {
	s := newTest(t, unusedPT2(t).URL)
	for _, q := range []string{"limit=0", "limit=101", "limit=abc"} {
		if rec := do(t, s, req("GET", "/v1/users/me/deposits?"+q, "")); rec.Code != 422 {
			t.Errorf("%s → %d", q, rec.Code)
		}
	}
}

func TestOpenSession201(t *testing.T) {
	point := uuid.New()
	rec := do(t, newTest(t, unusedPT2(t).URL), req("POST", "/v1/recycling/sessions", `{"pointId":"`+point.String()+`"}`))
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
	wantStatus(t, do(t, newTest(t, unusedPT2(t).URL), req("POST", "/v1/recycling/sessions", `{"pointId":"x"}`)), 422)
}

func TestCloseSession204(t *testing.T) {
	wantStatus(t, do(t, newTest(t, unusedPT2(t).URL), req("DELETE", "/v1/recycling/sessions/"+uuid.NewString(), "")), 204)
}
