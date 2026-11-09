package api

import (
	"context"
	"errors"
	"fmt"
	"io"
	"mime"
	"net/http"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/ecochain/backend/internal/model"
	"github.com/ecochain/backend/internal/store"
	"github.com/ecochain/backend/internal/upstream"
	"github.com/ecochain/backend/internal/vcjwt"
	"github.com/ecochain/backend/internal/verify"
)

const vcJWT = "application/vc+jwt"

// readCredential reads a VC-JWT request body. It answers 415/400 itself and returns false.
func readCredential(w http.ResponseWriter, r *http.Request) (vcjwt.Credential, bool) {
	if mt, _, _ := mime.ParseMediaType(r.Header.Get("Content-Type")); mt != vcJWT {
		writeProblem(w, http.StatusUnsupportedMediaType, "Unsupported Media Type", "Content-Type must be "+vcJWT)
		return vcjwt.Credential{}, false
	}
	body, err := io.ReadAll(http.MaxBytesReader(w, r.Body, maxBody))
	if err != nil {
		writeProblem(w, http.StatusBadRequest, "Invalid credential", err.Error())
		return vcjwt.Credential{}, false
	}
	c, err := vcjwt.Parse(strings.TrimSpace(string(body)))
	if err != nil {
		writeProblem(w, http.StatusBadRequest, "Invalid credential", err.Error())
		return vcjwt.Credential{}, false
	}
	return c, true
}

// checkCredential asks PT6. With no verifier the credential is accepted unverified;
// a verifier that says no → 400 with the failed checks.
func (s *Server) checkCredential(w http.ResponseWriter, r *http.Request, c vcjwt.Credential) bool {
	res, err := s.Verifier.Verify(r.Context(), c.Raw)
	if errors.Is(err, upstream.ErrUnavailable) {
		s.Log.Debug("verifier unavailable, credential accepted unverified", "err", err)
		return true
	}
	// A new credential cannot be anchored yet, and revocation is not implemented.
	res.Checks.OnChainAnchorMatches, res.Checks.NotRevoked = nil, nil
	if failed := failedChecks(res.Checks); len(failed) > 0 {
		writeProblem(w, http.StatusBadRequest, "Invalid credential", "failed checks: "+strings.Join(failed, ", "))
		return false
	}
	return true
}

func failedChecks(c verify.Checks) []string {
	var failed []string
	for name, ok := range map[string]bool{
		"headerValid": c.HeaderValid, "didResolved": c.DidResolved, "signatureValid": c.SignatureValid,
		"schemaValid": c.SchemaValid, "issuerIsManufacturer": c.IssuerIsManufacturer,
		"massFractionsSumToOne": c.MassFractionsSumToOne, "withinValidity": c.WithinValidity,
		"manufacturerActive": c.ManufacturerActive,
	} {
		if !ok {
			failed = append(failed, name)
		}
	}
	for name, v := range map[string]*bool{"notRevoked": c.NotRevoked, "onChainAnchorMatches": c.OnChainAnchorMatches} {
		if v != nil && !*v {
			failed = append(failed, name)
		}
	}
	slices.Sort(failed)
	return failed
}

func record(c vcjwt.Credential, version int, status string) model.DPPRecord {
	return model.DPPRecord{
		DppID: c.ItemNumber, ProductID: c.ProductID, Version: version, Credential: c.Raw,
		CredentialDigest: vcjwt.Digest(c.Raw), Decoded: c.Payload, Status: status,
		CreatedAt: time.Now().UTC(), Issuer: c.Issuer, ValidFrom: c.ValidFrom,
	}
}

// anchor asks PT5, in the background, to anchor the version's digest and stores the
// transaction hash. Failures are only logged: the DPP stays unanchored (anchorTxHash null).
func (s *Server) anchor(d model.DPPRecord) {
	s.goBackground(func(ctx context.Context) {
		tx, err := s.Chain.Anchor(ctx, d.CredentialDigest)
		if err != nil {
			s.Log.Debug("anchor", "dppId", d.DppID, "err", err)
			return
		}
		if err := s.Store.SetAnchor(ctx, d.DppID, d.Version, tx); err != nil {
			s.Log.Debug("store anchor", "dppId", d.DppID, "err", err)
		}
	})
}

// goBackground runs fn after the request has been answered. Close cancels it and
// Wait waits for it.
func (s *Server) goBackground(fn func(ctx context.Context)) {
	s.bg.Add(1)
	go func() {
		defer s.bg.Done()
		ctx, cancel := context.WithTimeout(s.ctx, s.UpstreamTimeout)
		defer cancel()
		fn(ctx)
	}()
}

func (s *Server) registerDpp(w http.ResponseWriter, r *http.Request) {
	c, ok := readCredential(w, r)
	if !ok || !s.checkCredential(w, r, c) {
		return
	}
	d := record(c, 1, "MANUFACTURED")
	err := s.Store.CreateDpp(r.Context(), d, c.ValidFrom)
	switch {
	case errors.Is(err, store.ErrConflict):
		writeProblem(w, http.StatusConflict, "Conflict", "a DPP for this product already exists")
		return
	case errors.Is(err, store.ErrInvalid):
		writeProblem(w, http.StatusBadRequest, "Invalid credential", "the credential contains data that cannot be stored")
		return
	case err != nil && !errors.Is(err, store.ErrUnavailable):
		s.fail(w, err)
		return
	}
	w.Header().Set("Location", "/v1/dpp/"+d.DppID.String())
	writeJSON(w, http.StatusCreated, d)
	s.anchor(d)
}

func (s *Server) listDpps(w http.ResponseWriter, r *http.Request) {
	limit, ok := parseLimit(r)
	if !ok {
		invalid(w, "limit must be 1 to 100")
		return
	}
	q := r.URL.Query()
	status := q.Get("status")
	if status != "" && !slices.Contains(model.LifecycleStatuses, status) {
		invalid(w, "status is not a lifecycle status")
		return
	}
	items, next, err := s.Store.ListDpps(r.Context(), store.DppFilter{
		BatchNumber: q.Get("batchNumber"), Status: status, Limit: limit, Cursor: q.Get("cursor"),
	})
	if errors.Is(err, store.ErrUnavailable) {
		items, next, err = nil, nil, nil
	}
	if errors.Is(err, store.ErrBadCursor) {
		invalid(w, "cursor is not valid")
		return
	}
	if err != nil {
		s.fail(w, err)
		return
	}
	writeJSON(w, http.StatusOK, model.NewPage(items, next))
}

// loadDpp reads {dppId}; a missing DPP or no database → 404 (answered here).
func (s *Server) loadDpp(w http.ResponseWriter, r *http.Request) (model.DPPRecord, bool) {
	id, ok := pathUUID(r, "dppId")
	if !ok {
		notFound(w)
		return model.DPPRecord{}, false
	}
	d, err := s.Store.GetDpp(r.Context(), id)
	if errors.Is(err, store.ErrNotFound) || errors.Is(err, store.ErrUnavailable) {
		notFound(w)
		return model.DPPRecord{}, false
	}
	if err != nil {
		s.fail(w, err)
		return model.DPPRecord{}, false
	}
	return d, true
}

func writeVC(w http.ResponseWriter, jwt string) {
	w.Header().Set("Content-Type", vcJWT)
	io.WriteString(w, jwt)
}

func (s *Server) getDpp(w http.ResponseWriter, r *http.Request) {
	d, ok := s.loadDpp(w, r)
	if !ok {
		return
	}
	if strings.Contains(r.Header.Get("Accept"), vcJWT) {
		writeVC(w, d.Credential)
		return
	}
	writeJSON(w, http.StatusOK, d)
}

func (s *Server) addDppVersion(w http.ResponseWriter, r *http.Request) {
	c, ok := readCredential(w, r)
	if !ok {
		return
	}
	cur, ok := s.loadDpp(w, r)
	if !ok {
		return
	}
	switch {
	case cur.Status == "RECYCLED":
		writeProblem(w, http.StatusConflict, "Conflict", "a recycled DPP takes no new versions")
		return
	case c.ProductID != cur.ProductID || c.ItemNumber != cur.DppID:
		writeProblem(w, http.StatusBadRequest, "Invalid credential", "credentialSubject.id does not match this DPP")
		return
	case c.Issuer != cur.Issuer:
		writeProblem(w, http.StatusBadRequest, "Invalid credential", "issuer does not match this DPP's manufacturer")
		return
	case !c.ValidFrom.After(cur.ValidFrom):
		writeProblem(w, http.StatusBadRequest, "Invalid credential", "validFrom must be after the current version's")
		return
	}
	if !s.checkCredential(w, r, c) {
		return
	}
	d := record(c, cur.Version+1, cur.Status)
	d.CreatedAt = cur.CreatedAt
	now := time.Now().UTC()
	d.UpdatedAt = &now
	switch err := s.Store.AddDppVersion(r.Context(), d, c.ValidFrom); {
	case errors.Is(err, store.ErrNotFound), errors.Is(err, store.ErrConflict):
		// Another version was added between reading the DPP and storing this one.
		writeProblem(w, http.StatusConflict, "Conflict", "the DPP changed meanwhile; retry with the current version")
		return
	case errors.Is(err, store.ErrUnavailable):
		notFound(w)
		return
	case errors.Is(err, store.ErrInvalid):
		writeProblem(w, http.StatusBadRequest, "Invalid credential", "the credential contains data that cannot be stored")
		return
	case err != nil:
		s.fail(w, err)
		return
	}
	w.Header().Set("Location", fmt.Sprintf("/v1/dpp/%s/versions/%d", d.DppID, d.Version))
	writeJSON(w, http.StatusCreated, d)
	s.anchor(d)
}

func (s *Server) listDppVersions(w http.ResponseWriter, r *http.Request) {
	id, ok := pathUUID(r, "dppId")
	if !ok {
		notFound(w)
		return
	}
	versions, err := s.Store.ListDppVersions(r.Context(), id)
	if errors.Is(err, store.ErrNotFound) || errors.Is(err, store.ErrUnavailable) {
		notFound(w)
		return
	}
	if err != nil {
		s.fail(w, err)
		return
	}
	writeJSON(w, http.StatusOK, versions)
}

func (s *Server) getDppVersion(w http.ResponseWriter, r *http.Request) {
	id, ok := pathUUID(r, "dppId")
	version, err := strconv.Atoi(r.PathValue("version"))
	if !ok || err != nil || version < 1 {
		notFound(w)
		return
	}
	jwt, err := s.Store.GetDppVersion(r.Context(), id, version)
	if errors.Is(err, store.ErrNotFound) || errors.Is(err, store.ErrUnavailable) {
		notFound(w)
		return
	}
	if err != nil {
		s.fail(w, err)
		return
	}
	writeVC(w, jwt)
}

func (s *Server) verifyDpp(w http.ResponseWriter, r *http.Request) {
	d, ok := s.loadDpp(w, r)
	if !ok {
		return
	}

	// PT6 and PT5 are independent: ask both at once.
	var (
		wg        sync.WaitGroup
		res       verify.Result
		verifyErr error
		onChainTx string
		chainErr  error
	)
	wg.Go(func() { res, verifyErr = s.Verifier.Verify(r.Context(), d.Credential) })
	if d.AnchorTxHash != nil {
		wg.Go(func() { onChainTx, chainErr = s.Chain.AnchorTx(r.Context(), d.CredentialDigest) })
	}
	wg.Wait()

	if verifyErr != nil {
		s.Log.Debug("verify", "dppId", d.DppID, "err", verifyErr)
		res = verify.Result{Errors: []string{"verifier unavailable"}}
	}
	checks := res.Checks
	checks.NotRevoked = nil // Bitstring Status List is not implemented yet
	checks.OnChainAnchorMatches = nil
	if d.AnchorTxHash != nil {
		matches := chainErr == nil && onChainTx == *d.AnchorTxHash
		checks.OnChainAnchorMatches = &matches
		if chainErr != nil {
			res.Errors = append(res.Errors, "blockchain unavailable")
		}
	}
	errs := res.Errors
	if errs == nil {
		errs = []string{}
	}
	writeJSON(w, http.StatusOK, model.VerificationResult{
		DppID: d.DppID, Valid: len(failedChecks(checks)) == 0, Checks: checks, Errors: errs,
	})
}

// dppRoutes registers the DPP operations.
func (s *Server) dppRoutes() {
	s.mux.HandleFunc("POST /v1/dpp", s.registerDpp)
	s.mux.HandleFunc("GET /v1/dpp", s.listDpps)
	s.mux.HandleFunc("GET /v1/dpp/{dppId}", s.getDpp)
	s.mux.HandleFunc("POST /v1/dpp/{dppId}/versions", s.addDppVersion)
	s.mux.HandleFunc("GET /v1/dpp/{dppId}/versions", s.listDppVersions)
	s.mux.HandleFunc("GET /v1/dpp/{dppId}/versions/{version}", s.getDppVersion)
	s.mux.HandleFunc("POST /v1/dpp/{dppId}/verify", s.verifyDpp)
}
