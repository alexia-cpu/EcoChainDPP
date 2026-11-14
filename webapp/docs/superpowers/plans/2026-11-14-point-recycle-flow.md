# Recycling point: scan the item's QR and register it: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A recycling point reads the item's QR in `/identify`, its frame goes to an empty
classifier spot for Jordi, and `/recycle` registers the deposit with the QR text as `productId`.

**Architecture:** One module (`classifier.ts`) is the only place that knows about the model, and
it is `null` for now. The point's part of `/identify` reuses `useCamera` and `useQrScanner`.
`/recycle` replaces `/dpp/:dppId/close`, because the `dppId` now comes from PT2's answer.

**Tech Stack:** React 19, react-router, TypeScript, Vitest (jsdom, `createRoot` + `act`).

**Spec:** `webapp/docs/superpowers/specs/2026-11-14-point-recycle-flow-design.md`

## Global Constraints

- Only files inside `webapp/`. Commits in Catalan with the `webapp:` prefix and no Co-Authored-By
  line. Push to `origin/cristian` at the end (the user asked for commits and pushes on their
  branch).
- `productId` = the QR text exactly as `jsQR` returns it. No trimming or parsing.
- `classify` stays `null`. No mock classifier anywhere in app code (tests may mock the module).
- The citizen's `/identify` path, `/scan` and the bridge don't change.
- UI copy in English.

## Review Focus

1. **The QR text has spaces or odd characters:** `productId` is sent byte for byte. Test in Task 1.
2. **A reload of `/recycle` after a rejection:** the state still has the key, and the screen shows
   "Scan the item again" only once the outcome is known. Retries reuse the key. This is covered by
   the reused-key test in Task 1.
3. **A user who isn't a recycling point opens `/recycle`:** they are redirected to `/`. Test in
   Task 1.
4. **`classify` throws or rejects:** the error shows and scanning goes on, with no navigation.
   Test in Task 2.
5. **The same QR stays in view after an error:** it isn't retried in a loop (`rejectedQr`, as in
   `ScanPage`). Test in Task 2.

---

### Task 1: `/recycle` replaces `/dpp/:dppId/close`

**Files:**
- Create: `webapp/frontend/src/pages/RecyclePage.tsx` and `RecyclePage.test.tsx`
- Delete: `webapp/frontend/src/pages/ClosePage.tsx` and `ClosePage.test.tsx`
- Modify: `webapp/frontend/src/App.tsx` (route `/recycle` inside `ProtectedRoute`; remove
  `/dpp/:dppId/close`)

**Interfaces:**
- Consumes: `createDeposit`, `getDpp`, `closeOutcome`, `DppHeader`, `KeyValueTable`, `rows`,
  `percent`, `CATEGORY_STYLES`.
- Produces: `RecycleState = { productId: string; classification: Classification; idempotencyKey: string }`,
  exported from `RecyclePage.tsx`. Task 2 navigates with it.

- [ ] **Step 1: Failing tests** (helpers as in the old `ClosePage.test.tsx`; the user is PuntVerd):
  - `sends the QR text unchanged as productId, with the classification and the state's key`: with
    state `{ productId: 'https://id.ecochain.local/dpp/6f1c… x', … }`, the body's `productId` is
    equal to it and `Idempotency-Key` is the state's key.
  - `shows the DPP from the dppId in the answer`: the deposit answers `{ result: 'ACCEPTED',
    dppId: DEMO_DPP.dppId }` and `GET /v1/dpp/{id}` gives `DEMO_DPP`. The text contains
    `Recycled. The citizen gets their ECO` and `Agua mineral 500 ml`.
  - `without state asks to scan the item again and calls nothing`.
  - `after a rejection offers to scan again; after a 409 keeps the button`.
  - `redirects users who aren't a recycling point to /`.
- [ ] **Step 2:** `npx vitest run src/pages/RecyclePage.test.tsx`. Expected: FAIL (missing module).
- [ ] **Step 3:** Implement `RecyclePage`, move the route and delete `ClosePage` and its test.
- [ ] **Step 4:** `npm test && npm run build && npm run lint`. Expected: all pass, no new lint warnings.
- [ ] **Step 5:** Commit: `webapp: /recycle registra el dipòsit amb el text del QR tal qual (substitueix /dpp/:id/close)`.

### Task 2: the point reads the item's QR in `/identify`

**Files:**
- Create: `webapp/frontend/src/features/identify/classifier.ts`
- Create: `webapp/frontend/src/features/identify/PointScanner.tsx` and `PointScanner.test.tsx`
- Modify: `webapp/frontend/src/pages/IdentifyPage.tsx`. A `RECYCLING_POINT` user renders
  `<PointScanner />`; everyone else keeps the current photo path, unchanged. Remove the point
  branch of `send()`.

**Interfaces:**
- Produces: `classifier.ts`: `export const classify: ((frame: ImageData) => Promise<Classification>) | null = null`,
  with a comment for Jordi. The contract is `{ materialCategory, confidence, modelVersion }` and
  the module must not call the API. Load the `.tflite` from `public/`.
- Consumes: `useCamera`, `useQrScanner`, `RecycleState` (Task 1).

Flow: `useQrScanner(camera, active, onCode)`.
- In `onCode(text)`, use `camera.grabFrame()` (it is the frame the code was read from, give or
  take a 250 ms tick).
- If `classify` is `null`, set the message `"Product recognition isn't available yet."` and show
  the read text.
- Otherwise `await classify(frame)` and then `navigate('/recycle', { state })`.
- On a rejection, show the error and set `rejectedQr`.

- [ ] **Step 1: Failing tests** (`vi.mock('./classifier', …)` per test; stub `useCamera` with
  `status: 'live'` and `grabFrame` returning a 2×2 `ImageData`; stub `useQrScanner` to call
  `onCode` once):
  - `with no classifier, a QR shows "not available" and does not navigate`.
  - `with a classifier, a QR goes to /recycle with the QR text, the classification and a key`.
    Assert this on a `/recycle` test route that prints `location.state`.
  - `a failing classifier shows the error and stays`.
  - `the same QR is not retried after an error`: `onCode` is called twice with the same text and
    `classify` runs once.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** `npm test && npm run build && npm run lint`. Expected: pass.
- [ ] **Step 5:** Commit: `webapp: el punt net llegeix el QR de l'envàs a /identify i deixa el lloc del classificador per a l'ML`.

### Task 3: Docs, end-to-end check, push

- [ ] **Step 1:** Update `webapp/README.md` ("Products and passports" and "The recycling flow"):
  - step 2 is now `/identify` (point) → `/recycle`;
  - add a "For the ML module" note with the `classifier.ts` contract;
  - the citizen's path is unchanged.

  In `webapp/backend/README.md`, say that `/v1/ml/identify` is used only by the citizen's path for
  now.
- [ ] **Step 2: Against PT2** (scratchpad script; no commit): as on 2026-11-14 with PuntVerd,
  register with `productId` = the example QR text exactly (`https://id.ecochain.local/dpp/6f1c…`).
  Expected: `201`, and the citizen's history grows by one.
- [ ] **Step 3:** Commit: `webapp: documentat el flux del punt net amb el QR de l'envàs i el lloc del classificador`.
  Then `git push origin cristian`. Expected: `origin/cristian` equals local.
