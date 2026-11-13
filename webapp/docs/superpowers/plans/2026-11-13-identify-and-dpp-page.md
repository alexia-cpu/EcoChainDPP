# Identify a product, DPP page and close-as-recycled: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A photo goes to ML through the bridge. Then the app shows the product's passport,
readable and public, or, for recycling point staff, a screen that closes it as recycled.

**Architecture:** The Go bridge gets a second upstream (ML) next to PT2, with one route. The React
app gets three pages: `/identify`, `/dpp/:dppId` (public) and `/dpp/:dppId/close`. Pure helpers in
`src/lib/` do the formatting, flattening and outcome texts, and are unit-tested. The pages are
thin.

**Tech Stack:** Go 1.26 (`net/http`, `httputil.ReverseProxy`); React 19, react-router, TypeScript,
Tailwind, Vitest (jsdom, `react-dom/client` + `act`, no testing-library).

**Spec:** `webapp/docs/superpowers/specs/2026-11-13-identify-and-dpp-page-design.md`

## Global Constraints

- Only create or change files inside `webapp/`. Nothing in `pt2-dpp-api/`, `ML/` or the repo root.
- Commit messages in Catalan with the `webapp:` prefix, and no Co-Authored-By line. Don't push.
- UI copy in English. Style follows the existing pages (Tailwind, `brand-*` colours, rounded-2xl
  cards).
- PT2 types come from `src/api/schema.d.ts` (`components['schemas']`). Never hand-write a type
  that the contract has.
- ML route: `POST /v1/ml/identify`, multipart field `image`. The response is
  `{ dppId, classification: { materialCategory, confidence, modelVersion } }`.
- Bridge env vars: `ML_API_URL` (optional, `http(s)://host[:port]` with no path) and `ML_TIMEOUT`
  (default `15s`).
- Images: longest side at most 1280 px, JPEG, quality 0.85. `nginx.conf` is not changed.
- Scratchpad helpers for the end-to-end test (fake ML, point user SQL) are never committed.

## Review Focus

1. **A DPP missing optional fields** (no `performanceClaim`, no `packaging.materialUsed`, no
   `anchorTxHash`): the page must render the other sections, and skip empty rows instead of
   showing "undefined". Test in Task 3.
2. **A `dppId` that isn't a UUID, or doesn't exist:** "No passport with this id", not a crash or
   a blank page. Test in Task 4.
3. **Reloading `/dpp/:id/close`** (no classification in router state): it shows "Take the photo
   again" and never calls `createDeposit`. Test in Task 6.
4. **A double click or a retry on "Mark as recycled":** the same `Idempotency-Key` is sent both
   times. Test in Task 6.
5. **An ML answer without `dppId`** (malformed 200): treated as an error, with no navigation to
   `/dpp/undefined`. Test in Task 2.

---

### Task 0: Commit the pending PT2-feedback work

The tree already has the reviewed bridge and app changes from PT2's feedback. Commit them first so
this feature starts clean.

- [ ] **Step 1:** `cd webapp/backend && go test ./... && cd ../frontend && npm test`. Expected:
  all pass.
- [ ] **Step 2:** Commit everything under `webapp/` except the new spec and plan:
  `webapp: el pont reenvia el reciclatge a PT2, FORWARDED_ALLOW_IPS i usuaris de demo de PT2`.
- [ ] **Step 3:** Commit the spec and this plan:
  `webapp: disseny i pla per identificar productes i mostrar el DPP`.

### Task 1: Bridge: ML upstream

**Files:**
- Modify: `webapp/backend/internal/config/config.go`, `config_test.go`
- Modify: `webapp/backend/internal/api/server.go`, `proxy_test.go`
- Modify: `webapp/backend/cmd/server/main.go`
- Modify: `webapp/docker-compose.yml` (bridge env `ML_API_URL: ${ML_API_URL:-}`)
- Modify: `webapp/backend/README.md` (route list, variables table, the ML section of "Changing
  what goes where")

**Interfaces:**
- Produces: `config.Config.MLURL *url.URL` (nil when unset) and `config.Config.MLTimeout
  time.Duration`; `api.Deps.ML *url.URL` and `api.Deps.MLTimeout time.Duration` (zero → 15s).
- Factor the URL check that `PT2_API_URL` uses into `parseBaseURL(name, value string) (*url.URL,
  error)`, and use it for both variables.

- [ ] **Step 1: Failing tests.**
  - `config_test.go`:
    - `TestLoadMLDefaults`: `ML_API_URL` empty → `c.MLURL == nil`, `c.MLTimeout == 15*time.Second`.
    - `TestLoadMLURL`: `http://ml:9000` → `c.MLURL.String() == "http://ml:9000"`.
    - `TestLoadBadMLURL`: the same bad values as `TestLoadBadPT2URL` → error.
  - `proxy_test.go`:
    - `TestMLIdentifyForwarded`: a fake ML gets `POST /v1/ml/identify` with the multipart body
      byte for byte and with `Authorization`, and its `200` body comes back unchanged.
    - `TestMLIdentifyWithoutML503`: `Deps.ML == nil` → `503`, `application/problem+json`, with
      title `Service Unavailable` and detail `ML not available`.
    - `TestMLOtherPaths404`: `GET /v1/ml/identify` and `POST /v1/ml/other` → `404` (ML set up and
      never called).
- [ ] **Step 2:** `go test ./...`. Expected: FAIL (fields undefined).
- [ ] **Step 3:** Implement the config fields (`ML_TIMEOUT` parsed like `UPSTREAM_TIMEOUT`).
  In `routes()`, register `POST /v1/ml/identify` to `newProxy(s.ML, s.MLTimeout, s.Log)` when
  `s.ML != nil`, or else to a handler that writes the 503 problem. Pass both fields from
  `main.go`.
- [ ] **Step 4:** `go vet ./... && go test ./...`. Expected: PASS.
- [ ] **Step 5:** Commit: `webapp: el pont reenvia POST /v1/ml/identify al servei d'ML (503 sense ML_API_URL)`.

### Task 2: API client and pure helpers

**Files:**
- Modify: `webapp/frontend/src/api/endpoints.ts`
- Create: `webapp/frontend/src/lib/dpp.ts`, `src/lib/dpp.test.ts`
- Create: `webapp/frontend/src/lib/image.ts`, `src/lib/image.test.ts`
- Test: `webapp/frontend/src/api/endpoints.test.ts` (create)

**Interfaces (produced):**
```ts
// endpoints.ts
export type DppRecord = Schemas['DPPRecord']
export type DppEvent = Schemas['LifecycleEvent']
export type DepositCreate = Schemas['DepositCreate']
export type LifecycleStatus = Schemas['LifecycleStatus']
export type Classification = Schemas['MLClassification']
export interface IdentifyResult { dppId: string; classification: Classification }
export const getDpp: (dppId: string) => Promise<DppRecord>          // Accept: application/json
export const listDppEvents: (dppId: string) => Promise<DppEvent[]>
export const createDeposit: (body: DepositCreate, idempotencyKey: string) => Promise<Deposit>
export const identifyProduct: (image: Blob) => Promise<IdentifyResult>  // FormData field "image", file name "photo.jpg"

// lib/dpp.ts
export interface Row { label: string; value: string }
export function rows(pairs: [string, unknown][]): Row[]   // drops null/undefined/'' values, stringifies the rest
export function flattenLeaves(value: unknown, prefix?: string): Row[]  // path → leaf, arrays as [i]
export function statusLabel(s: LifecycleStatus): string
export const WASTE_STREAMS: Record<WasteStream, { label: string; className: string }>
export function unitLabel(code: string): string           // GRM→g, MLT→ml, KGM→kg, else the code
export function percent(fraction: number): string         // 0.25 → "25 %"

// lib/image.ts
export function fitWithin(w: number, h: number, max?: number): { width: number; height: number } // max 1280, never upscales
export function toJpeg(source: CanvasImageSource, w: number, h: number): Promise<Blob>             // canvas → JPEG 0.85
```
`WasteStream` is `Schemas['WasteStream']`; export it from `endpoints.ts` with the other types.

Labels, which the spec fixes:
- `wasteStream`:
  - `YELLOW` → "Yellow bin (plastics and cans)"
  - `GREEN` → "Green bin (glass)"
  - `BLUE` → "Blue bin (paper and cardboard)"
  - `BROWN` → "Brown bin (organic)"
  - `GREY` → "Grey bin (general waste)"
  - `CLEAN_POINT` → "Recycling point"
- Status:
  - `MANUFACTURED` → "Manufactured"
  - `IN_TRANSIT` → "In transit"
  - `IN_STORE` → "In store"
  - `SOLD` → "Sold"
  - `REUSED` → "Reused"
  - `RECYCLED` → "Recycled"

- [ ] **Step 1: Failing tests.**
  - `dpp.test.ts`:
    - `flattenLeaves({a:{b:[{c:1},{c:2}]},d:'x'})` →
      `[{label:'a.b[0].c',value:'1'},{label:'a.b[1].c',value:'2'},{label:'d',value:'x'}]`;
    - `rows([['A',null],['B',''],['C',0],['D','y']])` → `[{label:'C',value:'0'},{label:'D',value:'y'}]`;
    - `unitLabel('GRM')==='g'`, `unitLabel('XYZ')==='XYZ'`;
    - `percent(0.25)==='25 %'`;
    - `statusLabel('IN_STORE')==='In store'`;
    - `WASTE_STREAMS.YELLOW.label==='Yellow bin (plastics and cans)'`.
  - `image.test.ts`:
    - `fitWithin(4000,3000)` → `{width:1280,height:960}`;
    - `fitWithin(3000,4000)` → `{width:960,height:1280}`;
    - `fitWithin(800,600)` → `{width:800,height:600}`.
  - `endpoints.test.ts` (stub `fetch` as in `client.test.ts`):
    - `identifyProduct(new Blob(['x']))` posts to `/v1/ml/identify` with a `FormData` body that
      has `image`;
    - `createDeposit(body,'k1')` sends the header `Idempotency-Key: k1`;
    - `getDpp('id')` sends `Accept: application/json`;
    - **Review Focus 5:** if `identifyProduct` gets a `200` with `{}`, it rejects with an
      `ApiError` (status 502, message `ML returned no product`).
- [ ] **Step 2:** `npx vitest run src/lib src/api`. Expected: FAIL.
- [ ] **Step 3:** Implement. `identifyProduct` checks `typeof result.dppId === 'string'` and a
  `classification` object; otherwise it throws `new ApiError(502, 'Bad Gateway', 'ML returned no
  product')`. Make sure `send` in `client.ts` doesn't set `Content-Type` for `FormData`: it
  already doesn't, so don't change it.
- [ ] **Step 4:** `npm test && npm run build`. Expected: PASS.
- [ ] **Step 5:** Commit: `webapp: client per a DPP, esdeveniments, dipòsits i identificació, i helpers de format`.

### Task 3: DPP view components

**Files:**
- Create: `webapp/frontend/src/features/dpp/DppView.tsx`: header, sections, materials table,
  journey and "All data", from a `DppRecord` and `DppEvent[] | null`.
- Create: `webapp/frontend/src/features/dpp/KeyValueTable.tsx`: `KeyValueTable({ rows }: { rows: Row[] })`,
  a two-column table that renders nothing when `rows` is empty.
- Create: `webapp/frontend/src/features/dpp/RecyclePanel.tsx`: `RecyclePanel({ dpp, user }: { dpp: DppRecord; user: User | null })`.
- Test: `webapp/frontend/src/features/dpp/DppView.test.tsx`

**Interfaces:**
- Consumes: Task 2 helpers and types.
- Produces: `DppView({ dpp, events }: { dpp: DppRecord; events: DppEvent[] | null })` and
  `RecyclePanel` as above.

Sections and their fields are listed in the spec under "`/dpp/:dppId` (public)". Follow it
exactly. The JWT (`credential`) is left out of "All data". In Verification, `credentialDigest` is
shown as its first 10 and last 6 characters, with a copy button.

- [ ] **Step 1: Failing tests.** Render with `createRoot` + `act`, as `AuthContext.test.tsx` does,
  using the record built from `pt2-dpp-api/examples/dpp-example.vc.json`. Copy it into
  `src/features/dpp/fixtures.ts` as `DEMO_DPP: DppRecord`, with `dppId`
  `6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12`, `status` `SOLD`, `anchorTxHash` `null` and `version` 1.
  - `shows the product, the container and the materials`: the text contains `Agua mineral 500 ml`,
    `Yellow bin (plastics and cans)`, `Polietileno tereftalato` and `90 %`.
  - `keeps raw JSON out of the main view`: the visible text outside `<details>` has no `{"`.
  - `All data lists leaves by path`: `<details>` contains
    `credentialSubject.packaging.materialUsed[0].name` and doesn't contain the JWT.
  - **Review Focus 1, `renders a DPP without optional parts`:** delete `performanceClaim` and
    `packaging.materialUsed`, and keep `anchorTxHash: null`. It renders "Pending" for anchoring,
    has no "Carbon footprint" heading, and contains no `undefined` or `null` anywhere.
  - `RecyclePanel`:
    - with a citizen user, it shows the instructions and a link to `/scan`;
    - with `user=null`, it shows a link to `/login`;
    - with `status: 'RECYCLED'`, it renders nothing.
- [ ] **Step 2:** `npx vitest run src/features/dpp`. Expected: FAIL.
- [ ] **Step 3:** Implement the three components.
- [ ] **Step 4:** `npm test && npm run lint`. Expected: PASS, with no new lint warnings.
- [ ] **Step 5:** Commit: `webapp: vista llegible del DPP (seccions, recorregut, totes les dades i reciclar)`.

### Task 4: Public route `/dpp/:dppId`

**Files:**
- Create: `webapp/frontend/src/components/PublicLayout.tsx`: logo, and "Back to app" (logged in)
  or "Sign in" (logged out), with an `<Outlet/>`.
- Create: `webapp/frontend/src/pages/DppPage.tsx`
- Modify: `webapp/frontend/src/App.tsx`: add `<Route element={<PublicLayout/>}><Route path="/dpp/:dppId" …/></Route>`
  outside `ProtectedRoute`, before the `*` route.
- Test: `webapp/frontend/src/pages/DppPage.test.tsx`

**Interfaces:** consumes `getDpp`, `listDppEvents`, `DppView`, `RecyclePanel` and `useAuth`.
`useAuth().user` may be null here, and the page must not redirect.

- [ ] **Step 1: Failing tests.** Wrap the page in `MemoryRouter` and `AuthProvider`, with `fetch`
  stubbed.
  - `loads the DPP and its events in parallel`: both URLs are requested before either resolves.
  - `still shows the DPP when events fail`: a 500 on `/events` still renders the product name.
  - **Review Focus 2, `unknown or invalid id`:** a 404 on `/dpp/nope` renders "No passport with
    this id".
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement. **Step 4:** `npm test`, expect PASS.
- [ ] **Step 5:** Commit: `webapp: pàgina pública /dpp/:dppId`.

### Task 5: `/identify` and the dashboard card

**Files:**
- Create: `webapp/frontend/src/pages/IdentifyPage.tsx`
- Create: `webapp/frontend/src/features/identify/identifyError.ts`:
  `identifyErrorMessage(err: unknown): string`
- Test: `webapp/frontend/src/features/identify/identifyError.test.ts`
- Modify: `webapp/frontend/src/App.tsx` (`/identify` inside `ProtectedRoute`)
- Modify: `webapp/frontend/src/pages/DashboardPage.tsx`: an "Identify a product" card for
  citizens and for users with `RECYCLING_POINT`. Recycling point users stop getting the
  "not a citizen" notice.
- Modify: `webapp/frontend/src/components/icons.tsx` if a camera icon is needed.

**Interfaces:**
- Consumes: `useCamera` (`videoRef`, `start`, `stop`, `status`), `fitWithin`, `toJpeg`,
  `identifyProduct`.
- Produces: navigation with router state `{ classification: Classification }` to
  `/dpp/:id/close`.

Flow:
- On "Take photo", draw the `<video>` with `fitWithin(video.videoWidth, video.videoHeight)` and
  call `toJpeg`.
- The file input uses `createImageBitmap(file)` and then the same resize.
- `RECYCLING_POINT` in `user.roles` → `navigate('/dpp/'+id+'/close', { state: { classification } })`.
  Anyone else → `/dpp/`+id.

- [ ] **Step 1: Failing tests** for `identifyErrorMessage`:
  - `ApiError` 503 → `"Product recognition isn't available yet."`
  - `ApiError` 413 → `"The photo is too large."`
  - `ApiError` 422 with message `X` → `X`
  - a non-`ApiError` → `"Could not reach the server. Check your connection and try again."`
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement the helper, the page and the dashboard
  card.
- [ ] **Step 4:** `npm test && npm run build && npm run lint`. Expected: PASS.
- [ ] **Step 5:** Commit: `webapp: pantalla per fer la foto i identificar el producte amb ML`.

### Task 6: `/dpp/:dppId/close` for recycling points

**Files:**
- Create: `webapp/frontend/src/pages/ClosePage.tsx`
- Create: `webapp/frontend/src/features/dpp/closeOutcome.ts`:
  `closeOutcome(result: Deposit | unknown): { tone: 'ok' | 'warn' | 'error'; text: string; reasons?: string[] }`
- Test: `webapp/frontend/src/features/dpp/closeOutcome.test.ts`,
  `webapp/frontend/src/pages/ClosePage.test.tsx`
- Modify: `webapp/frontend/src/App.tsx` (`/dpp/:dppId/close` inside `ProtectedRoute`)

**Interfaces:** consumes `getDpp`, `createDeposit`, `reasonLabel` (`src/lib/deposits.ts`) and
`Classification` from router state. Users without `RECYCLING_POINT` get
`<Navigate to={'/dpp/'+id} replace/>`.

- [ ] **Step 1: Failing tests.**
  - `closeOutcome`:
    - `ACCEPTED` → `ok`, "Recycled. The citizen gets their ECO";
    - `REJECTED` with `['TYPE_MISMATCH']` → `warn`, with reasons
      `["Material didn't match the product passport"]`;
    - `ApiError` 409 `problem.code='NO_OPEN_SESSION'` → "No citizen has a session at this point.
      Ask them to scan the point's QR first.";
    - `MULTIPLE_OPEN_SESSIONS` → "More than one citizen has a session open here. Wait until only
      one does.";
    - 503 → "The platform can't sign right now. Try again.";
    - any other `ApiError` → its message.
  - `ClosePage`:
    - **Review Focus 3:** with no router state, it shows "Take the photo again" with a link to
      `/identify`, and `fetch` is never called with `/recycling/deposits`;
    - **Review Focus 4:** a first click that fails with a network error, then a second click,
      sends the same `Idempotency-Key` both times, and the button is disabled while sending;
    - with the DPP `RECYCLED`, there is no button and the page says "Already recycled".
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement. Create the key once with
  `useState(() => crypto.randomUUID())`. Send `productId: dpp.productId` and the classification
  from state.
- [ ] **Step 4:** `npm test && npm run build && npm run lint`. Expected: PASS.
- [ ] **Step 5:** Commit: `webapp: pantalla del punt net per donar el DPP per reciclat`.

### Task 7: Mock mode and docs

**Files:**
- Modify: `webapp/frontend/mock/examples.yaml`: `getDpp` `200` (the `DEMO_DPP` record) and
  `listDppEvents` `200` (two events: `MANUFACTURED` on 2026-10-10 and `SOLD` on 2026-10-12).
- Modify: `webapp/frontend/vite.config.ts`: in mock mode, `POST /v1/ml/identify` is answered by a
  small Vite middleware before the proxy. It returns
  `{ dppId: '6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12', classification: { materialCategory: 'plastic', confidence: 0.93, modelVersion: 'mock' } }`.
- Modify: `webapp/README.md`:
  - a "Products and passports" section covering `/identify`, `/dpp/:id`, the close screen, the
    ML contract (copied from the spec), `ML_API_URL`, and that the recycling point user is
    added to the DB by hand;
  - the scripts table if it changes.

- [ ] **Step 1:** `npm run mock:build`. Expected: "Mock spec written". If an example doesn't match
  the contract, the build says which.
- [ ] **Step 2:** `npm run mock` + `npm run dev`, then `curl -s -X POST -F image=@docs/demo-point-qr.png localhost:5173/v1/ml/identify`
  returns the mock JSON, and `curl -s localhost:5173/v1/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12`
  returns the example.
- [ ] **Step 3:** Commit: `webapp: dades de mock del DPP, ML simulat en mode mock i documentació`.

### Task 8: End-to-end check against PT2 (no commit)

Everything here lives in the scratchpad, and nothing is committed.

- [ ] **Step 1:** Write a fake ML in the scratchpad: Python `http.server` on `0.0.0.0:9000`. On
  `POST /v1/ml/identify`, it answers the agreed JSON with the DPP id from step 3 and
  `materialCategory: 'plastic'`, `confidence: 0.93`.
- [ ] **Step 2:** `ML_API_URL=http://host.docker.internal:9000 ./deploy.sh` (add
  `extra_hosts: ["host.docker.internal:host-gateway"]` to the bridge in `webapp/docker-compose.yml`
  only if Linux needs it; that file is inside `webapp/`).
- [ ] **Step 3:** As Hacendado, `POST /v1/dpp` with `pt2-dpp-api/examples/dpp-example.vc.jwt`
  (`Content-Type: application/vc+jwt`). Expected: `201`; note the `dppId`. As La_Coordi, create a
  `RECYCLING_POINT` entity. Insert a user for it with psql, using PT2's `hash_password` the way the
  old `seed_demo_user` did, from a scratchpad script.
- [ ] **Step 4:** Without logging in, open `http://localhost:8081/dpp/<dppId>`. Expected: the
  readable page, no JSON.
- [ ] **Step 5:**
  - As CalvoCalvet, open a session at the point (`/scan`, entering the code).
  - As the point user, go to `/identify` and upload any image. Expected: you land on the close
    screen with "plastic 93 %".
  - Click "Mark as recycled". Expected: "Recycled" (or `REJECTED` with reasons, if PT2's DPP
    checks fail; report which).
- [ ] **Step 6:** As CalvoCalvet, `/history` shows the deposit, and `/dpp/<dppId>` shows status
  "Recycled" with no Recycle button.
- [ ] **Step 7:** Without `ML_API_URL`, `/identify` shows "Product recognition isn't available
  yet."
