package api

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/ecochain/backend/internal/model"
	"github.com/ecochain/backend/internal/store"
	"github.com/ecochain/backend/internal/vcjwt"
	"github.com/google/uuid"
)

const issuer = "did:web:api.ecochain.local:v1:entities:maker"

// dppJWT builds an unsigned DPP credential for item, valid from validFrom.
func dppJWT(item uuid.UUID, validFrom string) string {
	enc := base64.RawURLEncoding.EncodeToString
	p, _ := json.Marshal(map[string]any{
		"type": []string{"VerifiableCredential", "DigitalProductPassport"}, "issuer": map[string]any{"id": issuer},
		"validFrom": validFrom,
		"credentialSubject": map[string]any{
			"id": "https://id.ecochain.local/dpp/" + item.String(), "itemNumber": item.String(), "batchNumber": "B1",
		},
	})
	return enc([]byte(`{"alg":"ES256K","typ":"vc+jwt"}`)) + "." + enc(p) + "." + enc([]byte("sig"))
}

func vcReq(method, path, jwt string) *http.Request {
	r := httptest.NewRequest(method, path, strings.NewReader(jwt))
	r.Header.Set("Content-Type", "application/vc+jwt")
	return r
}

// seed stores a DPP in fs as if it had been registered.
func seed(fs *fakeStore, item uuid.UUID, status string, anchor *string) model.DPPRecord {
	jwt := dppJWT(item, "2026-11-01T10:00:00Z")
	c, _ := vcjwt.Parse(jwt)
	d := model.DPPRecord{
		DppID: item, ProductID: c.ProductID, Version: 1, Credential: jwt, CredentialDigest: vcjwt.Digest(jwt),
		Decoded: c.Payload, Status: status, AnchorTxHash: anchor, CreatedAt: time.Now(),
		Issuer: c.Issuer, ValidFrom: c.ValidFrom,
	}
	fs.dpps[item] = d
	return d
}

func pt6(checks string) *httptest.Server {
	return httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte(`{"checks":` + checks + `,"errors":[]}`))
	}))
}

const allTrue = `{"headerValid":true,"didResolved":true,"signatureValid":true,"schemaValid":true,` +
	`"issuerIsManufacturer":true,"massFractionsSumToOne":true,"withinValidity":true,"manufacturerActive":true}`

func TestRegisterDppWrongContentType415(t *testing.T) {
	r := req("POST", "/v1/dpp", `{"x":1}`)
	wantStatus(t, do(t, newTest(nil, "", ""), r), 415)
}

func TestRegisterDppNotJWT400(t *testing.T) {
	rec := do(t, newTest(nil, "", ""), vcReq("POST", "/v1/dpp", "not a jwt"))
	wantStatus(t, rec, 400)
	if rec.Header().Get("Content-Type") != "application/problem+json" {
		t.Fatal("not a problem")
	}
}

func TestRegisterDppNoBackends201(t *testing.T) {
	item := uuid.New()
	jwt := dppJWT(item, "2026-11-01T10:00:00Z")
	s := newTest(nil, "", "")
	rec := do(t, s, vcReq("POST", "/v1/dpp", jwt))
	s.Wait()
	wantStatus(t, rec, 201)
	if loc := rec.Header().Get("Location"); loc != "/v1/dpp/"+item.String() {
		t.Fatalf("location %q", loc)
	}
	var m map[string]any
	json.Unmarshal(rec.Body.Bytes(), &m)
	if m["dppId"] != item.String() || m["version"] != 1.0 || m["credential"] != jwt || m["status"] != "MANUFACTURED" ||
		m["credentialDigest"] != vcjwt.Digest(jwt) || m["productId"] != "https://id.ecochain.local/dpp/"+item.String() {
		t.Fatalf("record %v", m)
	}
	if v, ok := m["anchorTxHash"]; !ok || v != nil {
		t.Fatalf("anchorTxHash %v", v)
	}
	if dec, _ := m["decoded"].(map[string]any); dec["validFrom"] != "2026-11-01T10:00:00Z" {
		t.Fatalf("decoded %v", m["decoded"])
	}
}

func TestRegisterDppAnchorsInBackground(t *testing.T) {
	chainSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte(`{"txHash":"0xtx1"}`))
	}))
	defer chainSrv.Close()
	fs := newFakeStore()
	s := newTest(fs, chainSrv.URL, "")
	item := uuid.New()
	wantStatus(t, do(t, s, vcReq("POST", "/v1/dpp", dppJWT(item, "2026-11-01T10:00:00Z"))), 201)
	s.Wait()
	if got := fs.anchor(item); got != "0xtx1" {
		t.Fatalf("anchor %q", got)
	}
}

func TestRegisterDppConflict409(t *testing.T) {
	fs := newFakeStore()
	item := uuid.New()
	seed(fs, item, "MANUFACTURED", nil)
	wantStatus(t, do(t, newTest(fs, "", ""), vcReq("POST", "/v1/dpp", dppJWT(item, "2026-11-01T10:00:00Z"))), 409)
}

func TestRegisterDppVerifierRejects400(t *testing.T) {
	v := pt6(`{"headerValid":true,"signatureValid":false}`)
	defer v.Close()
	rec := do(t, newTest(nil, "", v.URL), vcReq("POST", "/v1/dpp", dppJWT(uuid.New(), "2026-11-01T10:00:00Z")))
	wantStatus(t, rec, 400)
	if !strings.Contains(rec.Body.String(), "signatureValid") {
		t.Fatalf("detail %s", rec.Body.String())
	}
}

func TestListDppsEmpty(t *testing.T) {
	rec := do(t, newTest(nil, "", ""), req("GET", "/v1/dpp?status=SOLD", ""))
	wantStatus(t, rec, 200)
	if rec.Body.String() != "{\"items\":[],\"nextCursor\":null}\n" {
		t.Fatalf("body %q", rec.Body.String())
	}
}

func TestListDppsBadStatus422(t *testing.T) {
	s := newTest(nil, "", "")
	wantStatus(t, do(t, s, req("GET", "/v1/dpp?status=BROKEN", "")), 422)
	wantStatus(t, do(t, s, req("GET", "/v1/dpp?limit=500", "")), 422)
}

func TestGetDpp404(t *testing.T) {
	s := newTest(nil, "", "")
	wantStatus(t, do(t, s, req("GET", "/v1/dpp/"+uuid.NewString(), "")), 404)
	wantStatus(t, do(t, s, req("GET", "/v1/dpp/nope", "")), 404)
}

func TestGetDppJSON(t *testing.T) {
	fs := newFakeStore()
	d := seed(fs, uuid.New(), "SOLD", nil)
	got := decode[model.DPPRecord](t, do(t, newTest(fs, "", ""), req("GET", "/v1/dpp/"+d.DppID.String(), "")))
	if got.Status != "SOLD" || got.Credential != d.Credential {
		t.Fatalf("record %+v", got)
	}
}

func TestGetDppAcceptJWT(t *testing.T) {
	fs := newFakeStore()
	d := seed(fs, uuid.New(), "MANUFACTURED", nil)
	r := req("GET", "/v1/dpp/"+d.DppID.String(), "")
	r.Header.Set("Accept", "application/vc+jwt")
	rec := do(t, newTest(fs, "", ""), r)
	wantStatus(t, rec, 200)
	if rec.Body.String() != d.Credential || rec.Header().Get("Content-Type") != "application/vc+jwt" {
		t.Fatalf("got %q %q", rec.Header().Get("Content-Type"), rec.Body.String())
	}
}

func TestAddVersionNoDB404(t *testing.T) {
	item := uuid.New()
	rec := do(t, newTest(nil, "", ""), vcReq("POST", "/v1/dpp/"+item.String()+"/versions", dppJWT(item, "2026-11-02T10:00:00Z")))
	wantStatus(t, rec, 404)
}

func TestAddVersionOK(t *testing.T) {
	fs := newFakeStore()
	item := uuid.New()
	seed(fs, item, "MANUFACTURED", nil)
	jwt := dppJWT(item, "2026-11-02T10:00:00Z")
	rec := do(t, newTest(fs, "", ""), vcReq("POST", "/v1/dpp/"+item.String()+"/versions", jwt))
	wantStatus(t, rec, 201)
	got := decode[model.DPPRecord](t, rec)
	if got.Version != 2 || got.Credential != jwt || got.Status != "MANUFACTURED" {
		t.Fatalf("record %+v", got)
	}
	if loc := rec.Header().Get("Location"); loc != "/v1/dpp/"+item.String()+"/versions/2" {
		t.Fatalf("location %q", loc)
	}
}

func TestAddVersionRecycled409(t *testing.T) {
	fs := newFakeStore()
	item := uuid.New()
	seed(fs, item, "RECYCLED", nil)
	rec := do(t, newTest(fs, "", ""), vcReq("POST", "/v1/dpp/"+item.String()+"/versions", dppJWT(item, "2026-11-02T10:00:00Z")))
	wantStatus(t, rec, 409)
}

func TestAddVersionOlderValidFrom400(t *testing.T) {
	fs := newFakeStore()
	item := uuid.New()
	seed(fs, item, "MANUFACTURED", nil)
	rec := do(t, newTest(fs, "", ""), vcReq("POST", "/v1/dpp/"+item.String()+"/versions", dppJWT(item, "2026-10-01T10:00:00Z")))
	wantStatus(t, rec, 400)
}

func TestAddVersionOtherProduct400(t *testing.T) {
	fs := newFakeStore()
	item := uuid.New()
	seed(fs, item, "MANUFACTURED", nil)
	rec := do(t, newTest(fs, "", ""), vcReq("POST", "/v1/dpp/"+item.String()+"/versions", dppJWT(uuid.New(), "2026-11-02T10:00:00Z")))
	wantStatus(t, rec, 400)
}

func TestListDppVersionsNoDB404(t *testing.T) {
	wantStatus(t, do(t, newTest(nil, "", ""), req("GET", "/v1/dpp/"+uuid.NewString()+"/versions", "")), 404)
}

func TestGetDppVersionBadNumber404(t *testing.T) {
	s := newTest(nil, "", "")
	id := uuid.NewString()
	for _, v := range []string{"0", "-1", "abc", "1"} {
		if rec := do(t, s, req("GET", "/v1/dpp/"+id+"/versions/"+v, "")); rec.Code != 404 {
			t.Errorf("version %s → %d", v, rec.Code)
		}
	}
}

func TestVerifyNoBackends(t *testing.T) {
	fs := newFakeStore()
	d := seed(fs, uuid.New(), "MANUFACTURED", nil)
	rec := do(t, newTest(fs, "", ""), req("POST", "/v1/dpp/"+d.DppID.String()+"/verify", ""))
	wantStatus(t, rec, 200)
	var m struct {
		DppID  string         `json:"dppId"`
		Valid  bool           `json:"valid"`
		Checks map[string]any `json:"checks"`
		Errors []string       `json:"errors"`
	}
	json.Unmarshal(rec.Body.Bytes(), &m)
	if m.Valid || m.DppID != d.DppID.String() || len(m.Errors) == 0 {
		t.Fatalf("result %+v", m)
	}
	for _, k := range []string{"headerValid", "didResolved", "signatureValid", "schemaValid", "issuerIsManufacturer",
		"massFractionsSumToOne", "withinValidity", "manufacturerActive"} {
		if m.Checks[k] != false {
			t.Errorf("%s = %v", k, m.Checks[k])
		}
	}
	if v, ok := m.Checks["onChainAnchorMatches"]; !ok || v != nil {
		t.Errorf("onChainAnchorMatches = %v", v)
	}
}

func TestVerifyAllGood(t *testing.T) {
	v := pt6(allTrue)
	defer v.Close()
	chainSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte(`{"txHash":"0xtx1"}`))
	}))
	defer chainSrv.Close()
	fs := newFakeStore()
	tx := "0xtx1"
	d := seed(fs, uuid.New(), "MANUFACTURED", &tx)
	rec := do(t, newTest(fs, chainSrv.URL, v.URL), req("POST", "/v1/dpp/"+d.DppID.String()+"/verify", ""))
	wantStatus(t, rec, 200)
	var m struct {
		Valid  bool           `json:"valid"`
		Checks map[string]any `json:"checks"`
	}
	json.Unmarshal(rec.Body.Bytes(), &m)
	if !m.Valid || m.Checks["onChainAnchorMatches"] != true {
		t.Fatalf("result %s", rec.Body.String())
	}
}

func TestVerifyAnchorMismatchInvalid(t *testing.T) {
	v := pt6(allTrue)
	defer v.Close()
	chainSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte(`{"txHash":"0xother"}`))
	}))
	defer chainSrv.Close()
	fs := newFakeStore()
	tx := "0xtx1"
	d := seed(fs, uuid.New(), "MANUFACTURED", &tx)
	rec := do(t, newTest(fs, chainSrv.URL, v.URL), req("POST", "/v1/dpp/"+d.DppID.String()+"/verify", ""))
	if strings.Contains(rec.Body.String(), `"valid":true`) {
		t.Fatalf("result %s", rec.Body.String())
	}
}

func TestWaitAfterClose(t *testing.T) {
	chainSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		<-r.Context().Done()
	}))
	defer chainSrv.Close()
	s := New(Deps{Store: newFakeStore(), Chain: newTest(nil, chainSrv.URL, "").Chain,
		Verifier: newTest(nil, "", "").Verifier, UpstreamTimeout: time.Minute})
	wantStatus(t, do(t, s, vcReq("POST", "/v1/dpp", dppJWT(uuid.New(), "2026-11-01T10:00:00Z"))), 201)
	s.Close()
	done := make(chan struct{})
	go func() { s.Wait(); close(done) }()
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("Wait did not return after Close")
	}
}

// versionErrStore loads a DPP fine but fails AddDppVersion with err.
type versionErrStore struct {
	*fakeStore
	err error
}

func (v versionErrStore) AddDppVersion(context.Context, model.DPPRecord, time.Time) error {
	return v.err
}

func TestAddVersionRaceAnswers409Or404(t *testing.T) {
	for err, want := range map[error]int{store.ErrNotFound: 409, store.ErrConflict: 409, store.ErrUnavailable: 404} {
		fs := newFakeStore()
		item := uuid.New()
		seed(fs, item, "MANUFACTURED", nil)
		rec := do(t, newTest(versionErrStore{fs, err}, "", ""),
			vcReq("POST", "/v1/dpp/"+item.String()+"/versions", dppJWT(item, "2026-11-02T10:00:00Z")))
		if rec.Code != want {
			t.Errorf("%v → %d, want %d", err, rec.Code, want)
		}
	}
}

func TestRegisterDppIgnoresAnchorAndRevocationChecks(t *testing.T) {
	v := pt6(strings.TrimSuffix(allTrue, "}") + `,"onChainAnchorMatches":false,"notRevoked":null}`)
	defer v.Close()
	wantStatus(t, do(t, newTest(nil, "", v.URL), vcReq("POST", "/v1/dpp", dppJWT(uuid.New(), "2026-11-01T10:00:00Z"))), 201)
}

func TestInvalidStoreInput422(t *testing.T) {
	s := newTest(invalidStore{}, "", "")
	wantStatus(t, do(t, s, req("PATCH", "/v1/users/me", `{"displayName":"a\u0000b"}`)), 422)
	wantStatus(t, do(t, s, vcReq("POST", "/v1/dpp", dppJWT(uuid.New(), "2026-11-01T10:00:00Z"))), 400)
}

// invalidStore rejects every write as the database does for a NUL byte.
type invalidStore struct{ store.Null }

func (invalidStore) UpdateUser(context.Context, uuid.UUID, store.UserPatch) (model.User, error) {
	return model.User{}, store.ErrInvalid
}
func (invalidStore) CreateDpp(context.Context, model.DPPRecord, time.Time) error {
	return store.ErrInvalid
}

func TestDrainLetsAnchoringFinish(t *testing.T) {
	chainSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		time.Sleep(100 * time.Millisecond)
		w.Write([]byte(`{"txHash":"0xlate"}`))
	}))
	defer chainSrv.Close()
	fs := newFakeStore()
	s := newTest(fs, chainSrv.URL, "")
	item := uuid.New()
	wantStatus(t, do(t, s, vcReq("POST", "/v1/dpp", dppJWT(item, "2026-11-01T10:00:00Z"))), 201)
	s.Drain(time.Second)
	if got := fs.anchor(item); got != "0xlate" {
		t.Fatalf("anchor %q: shutdown cancelled it", got)
	}
}
