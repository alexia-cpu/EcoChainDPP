# Webapp in EcoChainDPP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `webapp/` fit the EcoChainDPP repo: the Go backend becomes a bridge to `pt2-dpp-api`, and the frontend reads PT2's contract in place.

**Architecture:** `internal/api` keeps a single route table: proxied prefixes go to an `httputil.ReverseProxy` towards `PT2_API_URL`; the three operations PT2 lacks stay as local zero-value handlers. The old store/chain/verify/vcjwt/upstream packages and their handlers are deleted. The frontend's scripts point at `../../pt2-dpp-api/api/openapi.yaml`; the mock builder rebases `$ref`s into `frontend/mock/`.

**Tech Stack:** Go 1.26 `net/http/httputil`; Node scripts (yaml), Vitest.

**Spec:** `webapp/docs/superpowers/specs/2026-11-09-webapp-in-ecochaindpp-design.md`

## Global Constraints

- Work only inside `webapp/`. Never modify `pt2-dpp-api/` or other teams' folders.
- Bridge on `PORT` default `8080`; `PT2_API_URL` default `http://localhost:8000`; `UPSTREAM_TIMEOUT` default `5s`.
- Proxy is transparent: no rewriting of status, headers or bodies; `Authorization` passes through.
- PT2 unreachable → 503 `application/problem+json`.
- Commits in Catalan, prefix `webapp:`, no Co-Authored-By.

## Review Focus

- `GET /v1/users/me/deposits` must stay local even though `/v1/users/me` is proxied (Task 1 test).
- `vc+jwt` bodies and `Accept` negotiation reach PT2 byte-exact (Task 1 test).
- A PT2 404/401/422 problem body reaches the frontend unchanged (Task 1 test).
- Mock spec `$ref`s resolve after the move — Prism starts and serves a DPP schema-backed op (Task 2).
- `gen:api` from PT2's contract produces the same `schema.d.ts` as before (Task 2).

---

### Task 1: Go bridge

**Files:**
- Create: `backend/internal/api/proxy.go`, `backend/internal/api/proxy_test.go`
- Modify: `backend/internal/config/config.go(+_test)`, `backend/internal/api/server.go`, `users.go`, `recycling.go`, `fake_test.go`, `frontend_test.go`, `backend/cmd/server/main.go`, `backend/internal/model/model.go`
- Delete: `backend/internal/{store,chain,verify,vcjwt,upstream}/`, `backend/internal/api/{auth,entities,dpp,dpp_test}.go`, unused validators

**Interfaces:**
- `config.Config{Port, PT2URL string; UpstreamTimeout time.Duration}`; `Load()` errors on a bad duration or a `PT2_API_URL` that isn't an absolute http(s) URL.
- `api.Deps{PT2 *url.URL; UpstreamTimeout time.Duration; Log *slog.Logger}`; `api.New`, `Handler()` unchanged.
- `newProxy(target *url.URL, timeout time.Duration, log *slog.Logger) http.Handler` — `httputil.ReverseProxy` with `Rewrite` (`SetURL`, keep `X-Forwarded-*` via `SetXForwarded`), transport `ResponseHeaderTimeout: timeout`, `ErrorHandler` → 503 problem.
- Route table in `server.go`: proxied patterns `/v1/auth/`, `GET /v1/users/me`, `PATCH /v1/users/me`, `/v1/entities/`, `/v1/platform/`, `/v1/dpp`, `/v1/dpp/`; local `GET /v1/users/me/deposits`, `POST /v1/recycling/sessions`, `DELETE /v1/recycling/sessions/{sessionId}`, `GET /v1/healthz`; `/` → 404.
- Local handlers no longer take a store: deposits → `{"items":[],"nextCursor":null}` (limit validation kept), sessions → 201 new session (pointId validated) / 204.

- [ ] Step 1: tests — `TestProxyForwardsRequest` (fake PT2 records method, path, query, `Authorization`, body; answers 201 + `X-Test` header + body → all reach the client), `TestProxyPassesVcJwt` (`Content-Type: application/vc+jwt` body and `Accept` arrive byte-exact), `TestProxyPassesProblems` (PT2 422 problem → same status, content type, body), `TestProxyDown503` (PT2 URL on a closed port → 503 problem+json), `TestDepositsStayLocal` (fake PT2 fails the test if hit), `TestUnknownRoute404`; config `TestLoadDefaults` (8080, localhost:8000, 5s), `TestLoadBadPT2URL`. Keep the local-session/deposit tests from `frontend_test.go`.
- [ ] Step 2: `go test ./...` → FAIL.
- [ ] Step 3: implement, delete the old packages, `go mod tidy` (pgx and uuid… uuid stays for sessions).
- [ ] Step 4: `go vet ./... && go test -race ./...` → PASS.
- [ ] Step 5: commit `webapp: el backend en Go fa de pont cap a pt2-dpp-api`.

### Task 2: Frontend reads PT2's contract

**Files:**
- Modify: `frontend/package.json` (scripts), `frontend/scripts/build-mock-spec.mjs`, `frontend/scripts/mock-spec.mjs(+test)`, `frontend/vite.config.ts` (comment/default target), `webapp/.gitignore`
- Delete: `webapp/api/`, `webapp/schemas/`, `webapp/redocly.yaml`

**Interfaces:**
- `rebaseRefs(spec, fromDir, toDir)` in `mock-spec.mjs`: returns a copy where every external `$ref` (not starting with `#`) is re-expressed relative to `toDir`, POSIX separators, fragment kept.
- Contract path `../../pt2-dpp-api/api/openapi.yaml` (from `frontend/`); mock output `frontend/mock/openapi.mock.yaml`; `mock` script serves that file.
- `dev:api` → `API_TARGET=http://localhost:8080 vite`; `lint:api` → `redocly lint ../../pt2-dpp-api/api/openapi.yaml`.

- [ ] Step 1: `rebaseRefs` tests: `'../schemas/dpp.schema.json'` from `/r/pt2-dpp-api/api` to `/r/webapp/frontend/mock` → `'../../../pt2-dpp-api/schemas/dpp.schema.json'`; fragment `…#/$defs/PackagingType` kept; `#/components/...` untouched; input not mutated.
- [ ] Step 2: `npx vitest run scripts` → FAIL. Step 3: implement + scripts. Step 4: tests PASS; `npm run gen:api` leaves `src/api/schema.d.ts` unchanged (`git diff --exit-code`); `npm run mock:build`, start Prism, `curl` a deposit list and a DPP op → JSON; `npm test`, `npm run build` PASS.
- [ ] Step 5: delete the contract copy; commit `webapp: el frontend llegeix el contracte de pt2-dpp-api`.

### Task 3: Run it end to end, docs

- [ ] Step 1: start PT2 (`docker compose -f pt2-dpp-api/backend/docker-compose.yml up --build -d`, with the env it needs), start the bridge, then through the bridge: register → login → `GET /v1/users/me` with the token (PT2's user), `GET /v1/users/me/deposits` (local empty page), open a session (201); stop PT2 → login 503. Stop everything.
- [ ] Step 2: rewrite `webapp/README.md` (what's here, run order: PT2 → bridge → `npm run dev:api`; mock mode unchanged), `backend/README.md` (bridge, route table, env, where ML plugs in), `docs/architecture.md` (diagram: app → bridge → PT2; bridge → ML later).
- [ ] Step 3: commit `webapp: documentació del pont i de com arrencar-ho`.
