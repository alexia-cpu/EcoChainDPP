# Go Backend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Go server in `backend/` implementing 16 operations of the PT2 contract, with the user DB, blockchain (PT5) and verifier (PT6) connections prepared behind interfaces that yield zero values when the system is absent.

**Architecture:** `cmd/server` wires config → connectors → `internal/api` (stdlib `net/http` mux, one file per contract tag). Connectors live in `internal/store` (Postgres + `Null`), `internal/chain` and `internal/verify` (HTTP clients). Each connector returns the sentinel `ErrUnavailable` when its system is not configured or does not answer; handlers turn that into the zero value the spec defines. Slow outside calls (anchoring) run in background goroutines tracked by the server; independent lookups (verifyDpp) run concurrently.

**Tech Stack:** Go 1.26, `net/http`, `log/slog`, `github.com/jackc/pgx/v5`, `github.com/google/uuid`.

**Spec:** `docs/superpowers/specs/2026-11-09-go-backend-design.md`

## Global Constraints

- Never edit `api/openapi.yaml` or `schemas/*.json`.
- Routes are mounted under `/v1` (the Vite `dev:api` proxy does not strip it), port from `PORT`, default `8000`.
- Env: `PORT`, `DATABASE_URL`, `BLOCKCHAIN_URL`, `VERIFIER_URL`, `UPSTREAM_TIMEOUT` (Go duration, default `5s`).
- Errors are RFC 9457 `application/problem+json` with `type`, `title`, `status`, `detail`.
- No real auth: no endpoint checks the bearer token. The current user id is `uuid.Nil` until auth exists (one function, `currentUser(r)`).
- An absent system never produces a 5xx. Zero values: balance `"0"`, empty lists with `nextCursor: null`, `null` hashes, `false` checks.
- Single lookups that can't be served (missing item **or** no DB) → 404 Problem.
- JSON field names exactly as the contract; nullable fields serialise as `null`, not omitted.
- Git commits: no `Co-Authored-By` trailer.

## Review Focus

- Frontend sends `PATCH /users/me` with an unknown field or a bad wallet address → 422, not a silent 200 (test in Task 4).
- `registerDpp` with `Content-Type: application/json` or a non-JWT body → 415 / 400, never 500 (Task 5).
- `GET /dpp/{id}` with `Accept: application/vc+jwt` returns the stored JWT byte-exact with that content type (Task 5).
- PT5 hangs: a slow blockchain must not block `getMe` beyond `UPSTREAM_TIMEOUT`; balance falls back to `"0"` (Task 2).
- Server shutdown while an anchoring goroutine is running: `Server.Wait()` returns after it finishes or its context is cancelled (Task 5).

---

### Task 1: Module, config, problem responses, server skeleton

**Files:**
- Create: `backend/go.mod` (module `github.com/ecochain/backend`), `backend/cmd/server/main.go`, `backend/internal/config/config.go`, `backend/internal/api/server.go`, `backend/internal/api/problem.go`, `backend/internal/api/json.go`
- Test: `backend/internal/config/config_test.go`, `backend/internal/api/server_test.go`

**Interfaces:**
- Produces:
  - `config.Config{Port string; DatabaseURL, BlockchainURL, VerifierURL string; UpstreamTimeout time.Duration}`, `config.Load() (Config, error)` (reads env; bad duration → error).
  - `api.Deps{Store store.Store; Chain chain.Chain; Verifier verify.Verifier; Log *slog.Logger}` — define the three interfaces as empty-method placeholders in their packages now; later tasks fill them.
  - `api.New(d Deps) *Server`, `(*Server).Handler() http.Handler`, `(*Server).Wait()`, `(*Server).Close()` (cancels the background context).
  - `writeJSON(w, status int, v any)`, `writeProblem(w, status int, title, detail string)`, `decodeJSON(r, dst any) error` (DisallowUnknownFields, 1 MiB limit).
  - Unknown route → 404 Problem; `GET /v1/healthz` → 200 `{"status":"ok"}` (not in the contract; for ops).

- [ ] **Step 1:** Write `TestLoadDefaults` (no env → Port `8000`, timeout `5s`, URLs empty) and `TestLoadBadTimeout` (`UPSTREAM_TIMEOUT=abc` → error); `TestHealthz` and `TestUnknownRouteProblem` (asserts status 404 and `Content-Type: application/problem+json`) using `httptest`.
- [ ] **Step 2:** `cd backend && go test ./...` → FAIL (undefined).
- [ ] **Step 3:** Implement. `main.go`: load config, build connectors (Null store / clients with empty URL until later tasks), `http.Server` with graceful shutdown on SIGINT/SIGTERM calling `srv.Shutdown`, then `api.Close()` + `api.Wait()`. Log the listen address and which connectors are configured.
- [ ] **Step 4:** `go test ./... && go vet ./...` → PASS.
- [ ] **Step 5:** Commit `feat(backend): Go server skeleton with config and problem responses`.

### Task 2: Blockchain and verifier connectors

**Files:**
- Create: `backend/internal/chain/chain.go`, `backend/internal/verify/verify.go`, `backend/internal/upstream/upstream.go`
- Test: `backend/internal/chain/chain_test.go`, `backend/internal/verify/verify_test.go`

**Interfaces:**
- Produces:
  - `upstream.ErrUnavailable` (shared sentinel; `store` re-exports it in Task 3).
  - `chain.Chain` interface: `TokenBalance(ctx, address string) (string, error)`, `Anchor(ctx, digest string) (txHash string, err error)`, `AnchorTx(ctx, digest string) (txHash string, err error)` (empty string + nil error = not anchored).
  - `chain.NewHTTP(baseURL string, timeout time.Duration) chain.Chain`.
  - `verify.Checks` (the 8 contract bools + `NotRevoked, OnChainAnchorMatches *bool`) and `verify.Result{Checks Checks; Errors []string}`.
  - `verify.Verifier` interface: `Verify(ctx, jwt string) (verify.Result, error)`; `verify.NewHTTP(baseURL string, timeout time.Duration)`.
- PT5/PT6 have no contract yet; keep each wire format in one place at the top of its file with a comment saying so:
  - PT5: `GET {base}/balances/{address}` → `{"balance":"<string>"}`; `POST {base}/anchors` `{"digest"}` → `{"txHash"}`; `GET {base}/anchors/{digest}` → 200 `{"txHash"}` / 404 = not anchored.
  - PT6: `POST {base}/verify`, body = JWT, `Content-Type: application/vc+jwt` → `{"checks":{…},"errors":[…]}` using the contract's check names.
- Empty base URL, network error, timeout, or non-2xx (except the 404 above) → `ErrUnavailable` (wrap the cause with `%w`).

- [ ] **Step 1:** Tests with `httptest.Server`: `TestBalanceOK` (`"1500"`), `TestBalanceNoURL` (`errors.Is(err, upstream.ErrUnavailable)`), `TestBalanceTimeout` (server sleeps 200ms, timeout 50ms → `ErrUnavailable`, returns in < 150ms), `TestAnchor`, `TestAnchorTxNotAnchored` (404 → `"", nil`), `TestVerifyOK` (decodes checks), `TestVerifyUnavailable`.
- [ ] **Step 2:** `go test ./internal/chain ./internal/verify` → FAIL.
- [ ] **Step 3:** Implement with one `http.Client{Timeout: timeout}` per client and `http.NewRequestWithContext`.
- [ ] **Step 4:** Tests PASS.
- [ ] **Step 5:** Commit `feat(backend): blockchain and verifier connectors`.

### Task 3: Contract types and store interface with the Null store

**Files:**
- Create: `backend/internal/model/model.go`, `backend/internal/store/store.go`, `backend/internal/store/null.go`
- Test: `backend/internal/store/null_test.go`

**Interfaces:**
- Produces:
  - `model` structs with contract JSON tags: `User`, `TokenPair`, `RegisterRequest`, `LoginRequest`, `Entity`, `RecyclingSession`, `Deposit` (+ `Reward`, `MLClassification`), `DPPRecord` (`Decoded json.RawMessage`, `AnchorTxHash *string`, `UpdatedAt *time.Time`), `DPPVersionSummary`, `VerificationResult`, `Page[T]{Items []T "items"; NextCursor *string "nextCursor"}`. Nullable contract fields are pointers without `omitempty`; `Items` is never nil.
  - `store.ErrUnavailable = upstream.ErrUnavailable`, `store.ErrNotFound`, `store.ErrConflict`.
  - `store.Store` interface:
    - `CreateUser(ctx, u model.User) (model.User, error)` — conflict on email → `ErrConflict`
    - `GetUser(ctx, id uuid.UUID) (model.User, error)`
    - `UpdateUser(ctx, id uuid.UUID, p UserPatch) (model.User, error)`; `UserPatch{DisplayName, WalletAddress *string}`
    - `ListDeposits(ctx, citizenID uuid.UUID, limit int, cursor string) ([]model.Deposit, *string, error)`
    - `GetEntity(ctx, id uuid.UUID) (model.Entity, error)`
    - `CreateSession(ctx, s model.RecyclingSession, citizenID uuid.UUID) error`
    - `CloseSession(ctx, sessionID, citizenID uuid.UUID) error` — not found/not owner → `ErrNotFound`
    - `CreateDpp(ctx, d model.DPPRecord, validFrom time.Time) error` — duplicate dppId/productId → `ErrConflict`
    - `GetDpp(ctx, id uuid.UUID) (model.DPPRecord, error)` — current version
    - `ListDpps(ctx, f DppFilter) ([]model.DPPRecord, *string, error)`; `DppFilter{BatchNumber, Status string; Limit int; Cursor string}`
    - `AddDppVersion(ctx, d model.DPPRecord, validFrom time.Time) error` — marks previous `superseded_at`
    - `ListDppVersions(ctx, id uuid.UUID) ([]model.DPPVersionSummary, error)`
    - `GetDppVersion(ctx, id uuid.UUID, version int) (credential string, err error)`
    - `SetAnchor(ctx, dppID uuid.UUID, version int, txHash string) error`
  - `store.Null{}` — every method returns `ErrUnavailable` (zero values otherwise).

- [ ] **Step 1:** `TestNullUnavailable`: table over every `Null` method asserting `errors.Is(err, store.ErrUnavailable)`. `TestPageJSON`: `model.Page[model.Deposit]{Items: []model.Deposit{}}` marshals to `{"items":[],"nextCursor":null}`. `TestUserJSONNulls`: zero-wallet user marshals `"walletAddress":null,"entityId":null`.
- [ ] **Step 2:** FAIL. **Step 3:** implement. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(backend): contract types and store interface`.

### Task 4: Frontend operations (auth, users, entities, recycling)

**Files:**
- Create: `backend/internal/api/auth.go`, `users.go`, `entities.go`, `recycling.go`, `validate.go`
- Modify: `backend/internal/api/server.go` (register routes)
- Test: `backend/internal/api/frontend_test.go` (with a fake `store.Store` in `fake_test.go` for the non-Null paths)

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces: `currentUser(r *http.Request) uuid.UUID` (returns `uuid.Nil`; the auth hook), `zeroUser() model.User` (`uuid.Nil`, `""` email/name, `CITIZEN`, `[CITIZEN]`, `tokenBalance "0"`).

Behaviour (spec "Behaviour with nothing connected"):
- `POST /v1/auth/login` → validate `LoginRequest` (422 on bad JSON/missing fields) → 200 `TokenPair{accessToken, refreshToken: random 32-byte base64url, expiresIn: 900, tokenType: "Bearer"}`.
- `POST /v1/auth/refresh` → require `refreshToken` (422) → 200 new pair.
- `POST /v1/auth/register` → validate (email `net/mail`, password 10–128, displayName 1–100, wallet `^0x[0-9a-fA-F]{40}$`) → 422; build user (`uuid.New()`, CITIZEN); `CreateUser`: `ErrConflict` → 409, `ErrUnavailable` → still 201 with the built user but `userId` = `uuid.Nil`.
- `GET /v1/users/me` → `GetUser(currentUser)`; `ErrUnavailable`/`ErrNotFound` → `zeroUser()`. Then balance: wallet set → `Chain.TokenBalance`, any error → `"0"`; no wallet → `"0"`.
- `PATCH /v1/users/me` → validate (unknown field, name > 100, bad wallet → 422) → `UpdateUser`; unavailable/not found → `zeroUser()` with the patch applied; balance as above.
- `GET /v1/users/me/deposits` → `limit` 1–100 default 20 (else 422) → `ListDeposits`; unavailable → `{"items":[],"nextCursor":null}`.
- `GET /v1/entities/{entityId}` → bad uuid → 404; `GetEntity`; not found/unavailable → 404.
- `POST /v1/recycling/sessions` → `pointId` uuid (422) → `GetEntity`: `ErrUnavailable` → skip check; not found or no `RECYCLING_POINT` role → 404 → `CreateSession` (unavailable ignored) → 201 `{sessionId: uuid.New(), pointId, expiresAt: now+5m}`.
- `DELETE /v1/recycling/sessions/{sessionId}` → `CloseSession`; `ErrNotFound` → 404; unavailable → 204.

- [ ] **Step 1:** Write table tests against `api.New(Deps{Store: store.Null{}, Chain: chain.NewHTTP("",…), Verifier: verify.NewHTTP("",…)})`: `TestLoginReturnsTokenPair`, `TestLoginBadBody422`, `TestRegisterNoDB201`, `TestRegisterValidation422` (short password), `TestGetMeZeroUser` (`tokenBalance == "0"`, `roles == ["CITIZEN"]`), `TestUpdateMeEchoes`, `TestUpdateMeUnknownField422`, `TestUpdateMeBadWallet422`, `TestMyDepositsEmpty` (body exactly `{"items":[],"nextCursor":null}`), `TestMyDepositsLimit422` (`limit=0`), `TestGetEntity404`, `TestOpenSessionNoDB201` (expiry within 5m±5s), `TestCloseSession204`. With the fake store: `TestRegisterConflict409`, `TestOpenSessionNotARecyclingPoint404`, `TestGetMeBalanceFromChain` (httptest PT5 returns `"1500"`).
- [ ] **Step 2:** `go test ./internal/api` → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(backend): auth, users, entities and recycling session endpoints`.

### Task 5: DPP operations

**Files:**
- Create: `backend/internal/vcjwt/vcjwt.go`, `backend/internal/api/dpp.go`
- Modify: `backend/internal/api/server.go`
- Test: `backend/internal/vcjwt/vcjwt_test.go`, `backend/internal/api/dpp_test.go`

**Interfaces:**
- Consumes: Tasks 1–4 (the fake store from Task 4).
- Produces:
  - `vcjwt.Parse(jwt string) (vcjwt.Credential, error)` — checks the compact-JWS pattern `^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$`, base64url-decodes the payload, unmarshals it. `Credential{Raw string; Payload json.RawMessage; ProductID string /*credentialSubject.id*/; ItemNumber uuid.UUID /*credentialSubject.itemNumber*/; BatchNumber string; ValidFrom time.Time; Issuer string /*issuer.id*/}`. No signature check (that's PT6).
  - `vcjwt.Digest(jwt string) string` → `"0x" + lowercase hex sha256`.
  - `(*Server).goBackground(fn func(ctx context.Context))` — runs `fn` in a goroutine tracked by the server's `sync.WaitGroup`, with the server's cancellable context plus `UPSTREAM_TIMEOUT`.

Behaviour:
- `POST /v1/dpp` → `Content-Type` media type not `application/vc+jwt` → 415; `vcjwt.Parse` error → 400 (detail = parse error). `Verifier.Verify`: available and any check false → 400 with the failed check names in `detail`; `ErrUnavailable` → continue (no verifier to ask). Build `DPPRecord{dppId: ItemNumber, productId, version: 1, credential, credentialDigest, decoded: Payload, status: "MANUFACTURED", anchorTxHash: nil, createdAt: now}`. `CreateDpp`: conflict → 409, unavailable → continue. `Location: /v1/dpp/{dppId}`, 201. Then `goBackground`: `Chain.Anchor(digest)` → on success `Store.SetAnchor`; errors logged at debug, never surfaced.
- `GET /v1/dpp` → `limit` 1–100 (422), `status` must be a `LifecycleStatus` (422) → `ListDpps`; unavailable → `{"items":[],"nextCursor":null}`.
- `GET /v1/dpp/{dppId}` → `GetDpp`; not found/unavailable → 404. `Accept` includes `application/vc+jwt` → raw `credential` with that content type; else JSON record.
- `POST /v1/dpp/{dppId}/versions` → same 415/400 checks → `GetDpp` (not found/unavailable → 404) → status `RECYCLED` → 409; `ProductID` or `Issuer` differs from current version → 400; `ValidFrom` not after current → 400 → verify as for register → `AddDppVersion` → 201 record with `version+1`, `Location: /v1/dpp/{dppId}/versions/{n}`, background anchor.
- `GET /v1/dpp/{dppId}/versions` → `ListDppVersions`; not found/unavailable → 404.
- `GET /v1/dpp/{dppId}/versions/{version}` → version not an integer ≥ 1 → 404; `GetDppVersion` → raw JWT, `application/vc+jwt`; not found/unavailable → 404.
- `POST /v1/dpp/{dppId}/verify` → `GetDpp` (404s) → run **concurrently**: `Verifier.Verify(credential)` and, if `anchorTxHash != nil`, `Chain.AnchorTx(digest)`. Verifier unavailable → all 8 checks `false`, error `"verifier unavailable"`. `onChainAnchorMatches`: not anchored → `null`; chain answers → `txHash == *anchorTxHash`; chain unavailable → `false`. `notRevoked`: `null`. `valid` = all 8 true and no non-null `false`. 200.

- [ ] **Step 1:** `vcjwt` tests: `TestParseOK` (build a JWT in-test: `base64url(header).base64url(payload).sig` with `credentialSubject.id`, `itemNumber`, `validFrom`, `issuer.id`), `TestParseNotJWT`, `TestParseBadPayload`, `TestDigest` (known sha256 of `"a.b.c"`).
- [ ] **Step 2:** API tests: `TestRegisterDppWrongContentType415`, `TestRegisterDppNotJWT400`, `TestRegisterDppNoBackends201` (record fields, `anchorTxHash: null`, `Location`), `TestRegisterDppAnchorsInBackground` (fake store + PT5 httptest; after `srv.Wait()` the fake recorded `SetAnchor` with the PT5 tx hash), `TestRegisterDppVerifierRejects400`, `TestListDppsEmpty`, `TestListDppsBadStatus422`, `TestGetDpp404`, `TestGetDppAcceptJWT` (fake store; body byte-exact, content type), `TestAddVersionRecycled409`, `TestAddVersionOlderValidFrom400`, `TestGetDppVersionBadNumber404`, `TestVerifyNoBackends` (fake store has the DPP, verifier/chain absent → `valid:false`, all checks false, `onChainAnchorMatches:null`), `TestVerifyAllGood` (httptest PT6 all true + PT5 matching tx → `valid:true`), `TestWaitAfterClose` (PT5 handler blocks until request ctx done; `Close()` then `Wait()` returns within 1s).
- [ ] **Step 3:** FAIL. **Step 4:** implement. **Step 5:** `go test -race ./...` PASS.
- [ ] **Step 6:** Commit `feat(backend): DPP endpoints with background anchoring`.

### Task 6: PostgreSQL store

**Files:**
- Create: `backend/internal/store/postgres.go`, `backend/internal/store/schema.sql` (embedded), `backend/internal/store/cursor.go`
- Modify: `backend/cmd/server/main.go` (use Postgres when `DATABASE_URL` set)
- Test: `backend/internal/store/postgres_test.go` (skips unless `TEST_DATABASE_URL` is set)

**Interfaces:**
- Consumes: `store.Store`, `model` (Task 3).
- Produces: `store.NewPostgres(ctx, url string) (*Postgres, error)` (pgxpool, applies `schema.sql` with `CREATE TABLE IF NOT EXISTS`), `(*Postgres).Close()`.
- Tables: `users` (email unique, display_name, account_type, roles text[], entity_id, wallet_address, created_at), `entities` (roles text[], did, eth_address, active, …), `recycling_sessions` (citizen_id, point_id, expires_at, closed_at), `deposits` (per the `Deposit` schema; reward columns), `dpps` (dpp_id pk, product_id unique, batch_number, status, created_at, updated_at), `dpp_versions` (dpp_id, version, credential, credential_digest, decoded jsonb, valid_from, created_at, superseded_at, anchor_tx_hash; pk (dpp_id, version)).
- Cursor: opaque base64url of the last row's `(created_at, id)`; keyset pagination, newest first.
- Error mapping: `pgx.ErrNoRows` → `ErrNotFound`; unique violation `23505` → `ErrConflict`; connection errors → wrap `ErrUnavailable`. Startup: if the DB can't be reached, log a warning and fall back to `store.Null{}` (the server must still start).

- [ ] **Step 1:** Integration tests: `TestPgUserRoundTrip`, `TestPgEmailConflict`, `TestPgDepositsPagination` (25 rows, limit 20 → 20 + cursor → 5 + `nil`), `TestPgDppVersions` (create, add version, list shows v1 superseded, `GetDpp` returns v2), `TestPgSetAnchor`, `TestPgCloseSessionWrongOwner` (`ErrNotFound`).
- [ ] **Step 2:** Start a throwaway DB: `podman run --rm -d --name ecochain-pg -e POSTGRES_PASSWORD=pg -p 5433:5432 postgres:17` ; `TEST_DATABASE_URL=postgres://postgres:pg@localhost:5433/postgres go test ./internal/store` → FAIL.
- [ ] **Step 3:** Implement. **Step 4:** PASS; also `go test ./...` without the env var → store tests SKIP, rest PASS. Stop the container.
- [ ] **Step 5:** Commit `feat(backend): PostgreSQL store`.

### Task 7: Run it with the frontend, docs

**Files:**
- Create: `backend/README.md` (run, env vars, what returns zeros, where PT5/PT6 wire formats live, how to plug in auth)
- Modify: `README.md` ("Against a real API" → `cd backend && go run ./cmd/server`), `docs/architecture.md` (Go backend box between app and PT5/PT6/DB; ops list), `.gitignore` if needed

- [ ] **Step 1:** `cd backend && go build ./... && go run ./cmd/server` (background); smoke with curl: `POST /v1/auth/login` 200, `GET /v1/users/me` `tokenBalance "0"`, `GET /v1/users/me/deposits` empty page, `POST /v1/recycling/sessions` 201, `GET /v1/dpp/<uuid>` 404 problem+json.
- [ ] **Step 2:** `cd frontend && npm run dev:api`; open the app (run skill / browser): log in with any credentials, dashboard shows 0 balance and empty history, scan → manual code opens a session with a countdown. Report what was seen.
- [ ] **Step 3:** Write docs. Commit `docs: Go backend`.
