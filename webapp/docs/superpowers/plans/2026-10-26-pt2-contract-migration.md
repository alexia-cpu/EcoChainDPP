# PT2 Contract Migration Plan

> Executed inline (superpowers:executing-plans). Steps use checkbox syntax.

**Goal:** Move the citizen web app from our own API to the PT2 contract (`api/openapi.yaml` v0.4.0) while keeping a screenshot-ready Prism demo.

**Spec:** `docs/superpowers/specs/2026-10-26-ecochaindpp-demo-design.md` (Revision 2)

## Global Constraints
- Never edit `api/openapi.yaml` or `schemas/*.json`.
- No Claude attribution in commits.
- Token decimals 18, symbol `ECO`; materials `plastic, glass, cardboard, metal, battery, clothes`.

## Review Focus
1. Access token expires mid-session → one refresh + retry, no logout loop; concurrent 401s share one refresh.
2. `tokenBalance` / `walletAddress` null → "—" balance and "Add wallet address" prompt, no crash.
3. Camera denied or QR without a UUID → manual code entry and a clear message.
4. Session expires while on screen → "Session expired" + "Scan again".
5. Problem response without a body (415, network) → generic message, not `undefined`.

### Task 1: Contract files + mock overlay
- `api/openapi.yaml`, `schemas/*` (verbatim); delete old `openapi.yaml`.
- `frontend/mock/examples.yaml` (operationId → status → example) + `frontend/scripts/build-mock-spec.mjs` → `api/openapi.mock.yaml` (gitignored). Test: `build-mock-spec.test.mjs` injects an example and refuses unknown operationIds.
- Scripts: `mock` (build + prism), `gen:api` (→ `src/api/schema.d.ts`), `lint:api`.
- Verify: curl `/users/me` through Prism returns the demo user.

### Task 2: API client
- `client.ts`: base `/v1`; `ApiError(status, title, message)` from problem+json; token pair storage; single-flight refresh on 401 + one retry; unauthorized handler when refresh fails. Tests first.
- `endpoints.ts`: typed functions for login, register, refresh, getMe, updateMe, listMyDeposits(cursor), openRecyclingSession, closeRecyclingSession, getEntity.
- `vite.config.ts`: `/v1` proxy; mock mode strips `/v1` and rewrites `expiresAt`.

### Task 3: Domain helpers (tests first)
- `lib/tokens.ts`: `formatTokenAmount(raw: string | null, decimals = 18): string`.
- `lib/wallet.ts`: `isEthAddress(s): boolean`.
- `lib/points.ts`: `parsePointId(qrText): string | null`.
- `lib/deposits.ts`: `reasonLabel(reason)`, `earnedTotal(deposits)`.

### Task 4: Screens
- Auth (TokenPair, register → login, 10-char passwords), account menu (Edit profile), wallet popup (balance + add/change address), dashboard (scan-point card, recent deposits, non-citizen note), scan page (QR via jsQR + manual entry → session screen), history (deposits + Load more), category styles for the new materials, map types.

### Task 5: Docs + verification
- README, architecture doc + published diagram updated. Playwright run of all screens at 1440/390 with zero console errors.
