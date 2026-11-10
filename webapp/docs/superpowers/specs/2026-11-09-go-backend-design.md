# Go backend: design

Date: 2026-11-09. Status: approved in chat.

## Intent

The citizen app (PT4, `frontend/`) runs against a Prism mock today. We want a real Go server
implementing the PT2 contract (`api/openapi.yaml`) so the frontend connects to an actual backend
(`npm run dev:api`, which proxies `/v1` to `http://localhost:8000`).

The outside systems it depends on — the user database, the blockchain (PT5) and credential
verification (PT6) — do not exist yet. The backend **prepares the connections** (queries and
calls written, behind interfaces) and, when a system is missing or does not answer, returns
**zero values** instead of failing: balance `"0"`, empty lists, `null` hashes, `false` checks.
No demo data.

## Goals

- Go server in `backend/`, serving `/v1` on `:8000`, responses shaped exactly as the contract.
- 16 operations:
  - Frontend (9): `register`, `login`, `refreshToken`, `getMe`, `updateMe`, `listMyDeposits`,
    `getEntity`, `openRecyclingSession`, `closeRecyclingSession`.
  - DPP (7): `registerDpp`, `listDpps`, `getDpp`, `addDppVersion`, `listDppVersions`,
    `getDppVersion`, `verifyDpp`.
- Connectors behind Go interfaces, each with a real implementation and a zero-value behaviour:
  - **User DB:** PostgreSQL queries (users, entities, sessions, deposits, DPPs, versions).
    Without `DATABASE_URL`, reads return zero/empty and writes are no-ops.
  - **Blockchain (PT5):** HTTP client (token balance, anchor digest, read anchor). Calls run in
    background goroutines with timeouts (e.g. anchoring after `registerDpp` / `addDppVersion`);
    unreachable → zero/empty.
  - **Verification (PT6):** HTTP client verifying a VC-JWT; unreachable → all checks `false`,
    `valid: false`.
- All connection settings from environment variables.
- The frontend works against it with no frontend changes.

## Non-goals

- Real authentication. Register/login/refresh accept anything and return a placeholder
  `TokenPair`; no endpoint checks the token. Auth is a single middleware hook to fill in later.
- The other 8 operations (entities admin, DID documents, lifecycle events, deposits).
- Running a database, the blockchain, or real cryptographic verification.

## Anti-goals

- Editing `api/openapi.yaml` or `schemas/*.json` (they belong to PT2, kept byte-exact).
- Crashing or 500-ing because an outside system is absent.
- Inventing data that looks real.

## Behaviour with nothing connected (builder's calls, approved)

- `login` / `refreshToken` → 200 placeholder `TokenPair` (`expiresIn: 900`, `tokenType: Bearer`).
- `register` → 201 `User` built from the request, nil-UUID id, `roles: [CITIZEN]`.
- `getMe` / `updateMe` → `User` with nil-UUID id, empty strings, `accountType: CITIZEN`,
  `roles: [CITIZEN]`, `tokenBalance: "0"` (patched fields echoed back on `updateMe`).
- Lists (`listMyDeposits`, `listDpps`, `listDppVersions`) → `{items: [], nextCursor: null}` / `[]`.
- Single lookups (`getEntity`, `getDpp`, `getDppVersion`, `verifyDpp`) → 404 Problem, as the
  contract says for missing items (the app already tolerates a 404 on `getEntity`).
- `openRecyclingSession` → 201 with a new session id, the given `pointId`, expiry in 5 minutes
  (the point is only validated when a DB is configured). `closeRecyclingSession` → 204.
- `registerDpp` → contract input checks (content type `application/vc+jwt` → else 415, JWT
  shape → else 400); then a `DPPRecord` computed from the JWT (sha256 digest, decoded payload,
  `status: MANUFACTURED`, `anchorTxHash: null`), anchoring fired in the background. With no
  verifier configured the credential is accepted unverified.
- `addDppVersion` → same input checks, but it needs the existing DPP: with no DB → 404.
- Errors are RFC 9457 `application/problem+json`.

## Constraints and decisions

- Go 1.26, standard library `net/http` routing (method + path patterns); minimal dependencies
  (`pgx` for PostgreSQL). Types written by hand from the contract (oapi-codegen v2 handles
  OpenAPI 3.1 poorly).
- Config: `PORT` (8000), `DATABASE_URL`, `BLOCKCHAIN_URL`, `VERIFIER_URL`, `UPSTREAM_TIMEOUT`.
- Left to the builder: package layout, PT5/PT6 request shapes (no contract exists yet —
  keep them in one file each so they are easy to change), SQL schema details.
