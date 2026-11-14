package api

import (
	"bytes"
	"io"
	"mime/multipart"
	"net/http"
	"net/http/httptest"
	"net/url"
	"testing"
	"time"
)

// newTestML builds a bridge with an ML upstream (ml == "" means ML is not configured).
func newTestML(t *testing.T, ml string) *Server {
	t.Helper()
	pt2, _ := url.Parse(unusedPT2(t).URL)
	d := Deps{PT2: pt2, UpstreamTimeout: time.Second}
	if ml != "" {
		u, err := url.Parse(ml)
		if err != nil {
			t.Fatal(err)
		}
		d.ML = u
	}
	return New(d)
}

func photoBody(t *testing.T) (*bytes.Buffer, string) {
	t.Helper()
	var b bytes.Buffer
	mw := multipart.NewWriter(&b)
	fw, _ := mw.CreateFormFile("image", "photo.jpg")
	fw.Write([]byte{0xff, 0xd8, 0xff, 0x00, 0x01})
	mw.Close()
	return &b, mw.FormDataContentType()
}

func TestMLIdentifyForwarded(t *testing.T) {
	body, ctype := photoBody(t)
	sent := body.String()
	var gotPath, gotType, gotAuth, gotBody string
	ml := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		b, _ := io.ReadAll(r.Body)
		gotPath, gotType, gotAuth, gotBody = r.Method+" "+r.URL.Path, r.Header.Get("Content-Type"), r.Header.Get("Authorization"), string(b)
		w.Header().Set("Content-Type", "application/json")
		io.WriteString(w, `{"dppId":"x"}`)
	}))
	defer ml.Close()

	r := httptest.NewRequest("POST", "/v1/ml/identify", body)
	r.Header.Set("Content-Type", ctype)
	r.Header.Set("Authorization", "Bearer tok")
	rec := do(t, newTestML(t, ml.URL), r)

	wantStatus(t, rec, 200)
	if rec.Body.String() != `{"dppId":"x"}` {
		t.Fatalf("body %q", rec.Body.String())
	}
	// The user's PT2 token stays in the bridge: ML doesn't need it and must not be able to replay it.
	if gotPath != "POST /v1/ml/identify" || gotType != ctype || gotAuth != "" || gotBody != sent {
		t.Fatalf("ML saw %q %q %q (body equal: %v)", gotPath, gotType, gotAuth, gotBody == sent)
	}
}

func TestMLIdentifyWithoutML503(t *testing.T) {
	body, ctype := photoBody(t)
	r := httptest.NewRequest("POST", "/v1/ml/identify", body)
	r.Header.Set("Content-Type", ctype)
	rec := do(t, newTestML(t, ""), r)
	wantStatus(t, rec, 503)
	if rec.Header().Get("Content-Type") != "application/problem+json" ||
		!bytes.Contains(rec.Body.Bytes(), []byte(`"title":"Service Unavailable"`)) ||
		!bytes.Contains(rec.Body.Bytes(), []byte(`"detail":"ML not available"`)) {
		t.Fatalf("got %q %s", rec.Header().Get("Content-Type"), rec.Body.String())
	}
}

func TestMLOtherPaths404(t *testing.T) {
	ml := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		t.Errorf("unexpected call to ML: %s %s", r.Method, r.URL)
	}))
	defer ml.Close()
	s := newTestML(t, ml.URL)
	for _, mp := range [][2]string{{"GET", "/v1/ml/identify"}, {"POST", "/v1/ml/other"}} {
		if rec := do(t, s, req(mp[0], mp[1], "")); rec.Code != 404 {
			t.Errorf("%s %s → %d", mp[0], mp[1], rec.Code)
		}
	}
}
