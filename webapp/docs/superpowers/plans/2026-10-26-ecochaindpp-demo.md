# EcoChainDPP Demo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A screenshot-ready recycling web app (login, wallet, account menu, camera scan, history, recycling-point map) driven by an OpenAPI contract, first against a Prism mock, then against a Go mock backend packaged in Docker.

**Architecture:** `openapi.yaml` at the repo root is the single source of truth. Phase 1: React frontend (types generated with openapi-typescript) talks to `prism mock` through the Vite dev proxy. Phase 2: Go server whose handler interface is generated with oapi-codegen (strict std-http server), backed by in-memory stores behind interfaces; Go also serves the built frontend; one Docker image.

**Tech Stack:** OpenAPI 3.0.3, @stoplight/prism-cli, @redocly/cli, React 19 + TypeScript + Vite + Tailwind CSS v4 (`@tailwindcss/vite`), react-router 7, leaflet + react-leaflet, vitest; Go 1.26, oapi-codegen v2 (as `go tool`), golang.org/x/crypto/bcrypt; Docker multi-stage.

**Spec:** `docs/superpowers/specs/2026-10-26-ecochaindpp-demo-design.md`

## Global Constraints

- App name exactly `EcoChainDPP`; UI copy in English; strings kept in components (no i18n lib yet).
- Logo slot: `frontend/public/logo.svg` rendered by `Logo` component; replacing the file rebrands the app.
- Token symbol `ECO`; balances are integers.
- Demo user: `demo@upc.edu` / `demo1234`, name `Demo User`, balance `120`, 8 history entries.
- All API paths are prefixed `/api` inside `openapi.yaml` (servers url `/`). Uploaded images are served as static files at `/uploads/{file}` (not part of the API contract).
- Auth: `Authorization: Bearer <token>` on every endpoint except register/login.
- Ports: Prism mock/proxy `4010`, Go `8080`, Vite `5173`. Vite proxies `/api` and `/uploads` to `API_TARGET` (default `http://localhost:4010`).
- Mock map points: around UPC Campus Nord, center `41.3890, 2.1130`.
- No paid API keys. No global npm installs — tools are devDependencies run via npm scripts.
- Phase 1 (Tasks 1–7) must be complete and usable before Phase 2 (Tasks 8–11) starts.
- Version control: local git repo initialised in Task 1; commit after each task.

## Review Focus

1. Camera permission denied or no camera / insecure context → Scan page shows a message and the "Choose / take photo" file-input fallback still works. (Task 5)
2. Geolocation denied or times out (5 s) → map centers on Campus Nord and the nearest point is computed from campus center, labeled "from campus". (Task 6)
3. Stored token no longer valid (Go restarted, sessions wiped) → any 401 clears the token and redirects to `/login`. (Task 2 test, Task 9 test)
4. Upload of a non-image or a file > 10 MB → 400 / 413 with an `Error` body, shown as an inline error on the Scan page. (Task 9 test, Task 5 UI)
5. Register with an existing email (409) or password < 8 chars (400; client-side `minLength=8` too) → inline error in the form, no navigation. (Task 8/9 tests, Task 3 UI)

---

## Phase 1 — Contract + frontend on Prism

### Task 1: Repo scaffold and OpenAPI contract

**Files:**
- Create: `.gitignore`, `openapi.yaml`, `redocly.yaml`, `frontend/` (Vite react-ts template), `frontend/package.json` scripts

**Interfaces:**
- Produces: the contract below; npm scripts `mock`, `lint:api`, `gen:api` in `frontend/package.json`.

Contract (`openapi.yaml`, OpenAPI 3.0.3, `info.title: EcoChainDPP API`, `servers: [{url: /}]`, global `security: [{bearerAuth: []}]`, `bearerAuth` = http bearer):

| operationId | Method + path | Request | Success | Errors |
|---|---|---|---|---|
| register | POST /api/auth/register (security: []) | RegisterRequest | 201 AuthResponse | 400, 409 |
| login | POST /api/auth/login (security: []) | LoginRequest | 200 AuthResponse | 400, 401 |
| logout | POST /api/auth/logout | – | 204 | 401 |
| getMe | GET /api/me | – | 200 User | 401 |
| changeEmail | PUT /api/me/email | ChangeEmailRequest | 200 User | 400, 401, 403, 409 |
| changePassword | PUT /api/me/password | ChangePasswordRequest | 204 | 400, 401, 403 |
| getWallet | GET /api/wallet | – | 200 Wallet | 401 |
| listHistory | GET /api/history | – | 200 HistoryList | 401 |
| createScan | POST /api/scans | multipart/form-data `{image: binary}` required | 201 HistoryEntry | 400, 401, 413 |
| listRecyclingPoints | GET /api/recycling-points (security: []) | – | 200 `{items: RecyclingPoint[]}` | – |

Schemas (all listed properties required unless marked optional):
- `User {id: string, name: string, email: string(email), createdAt: date-time}`
- `RegisterRequest {name: string minLength 1, email: string(email), password: string minLength 8}`
- `LoginRequest {email: string(email), password: string minLength 1}`
- `AuthResponse {token: string, user: User}`
- `ChangeEmailRequest {newEmail: string(email), currentPassword: string}`
- `ChangePasswordRequest {currentPassword: string, newPassword: string minLength 8}`
- `Wallet {balance: integer, symbol: string enum [ECO], address: string}`
- `Category`: string enum `[plastic, glass, paper, metal, organic]`
- `HistoryEntry {id: string, createdAt: date-time, category: Category, tokens: integer, imageUrl: string nullable, txHash: string, status: enum [confirmed, pending]}`
- `HistoryList {items: HistoryEntry[], total: integer}`
- `RecyclingPoint {id, name, address: string, lat, lng: number, types: Category[]}`
- `Error {code: string, message: string}` — every error response uses it.

Examples (Prism returns these, so they must look real): demo user; wallet `{balance: 120, symbol: ECO, address: "0x7a3f…"}` (full 42-char hex); history example with 8 entries over the last 3 weeks of Oct 2026 mixing all categories, tokens per category plastic 10, glass 12, paper 6, metal 15, organic 5, `imageUrl: null`, 64-hex `txHash`, the newest one `pending`; createScan example = a new plastic entry, 10 tokens, `pending`; 7 recycling points with real Barcelona addresses within ~1.5 km of Campus Nord, e.g. "Punt Verd de Barri Les Corts", street containers on Av. Diagonal / C. Jordi Girona, each with 1–3 types.

- [ ] **Step 1:** `git init`; create `.gitignore` (node_modules, dist, backend/uploads, backend/bin, *.local). Scaffold `npm create vite@latest frontend -- --template react-ts`, then `npm i -D @stoplight/prism-cli @redocly/cli openapi-typescript`.
- [ ] **Step 2:** Add scripts: `"mock": "prism mock ../openapi.yaml -p 4010"`, `"lint:api": "redocly lint ../openapi.yaml"`, `"gen:api": "openapi-typescript ../openapi.yaml -o src/api/schema.d.ts"`. Add `redocly.yaml` `extends: [recommended]`.
- [ ] **Step 3: Write `openapi.yaml`** per the table above.
- [ ] **Step 4: Verify** — `npm run lint:api` → 0 errors (warnings acceptable). Start `npm run mock`, then:
  - `curl -s -X POST localhost:4010/api/auth/login -H 'content-type: application/json' -d '{"email":"demo@upc.edu","password":"demo1234"}'` → AuthResponse JSON
  - `curl -s -o /dev/null -w '%{http_code}' localhost:4010/api/wallet` → `401`
  - `curl -s localhost:4010/api/wallet -H 'Authorization: Bearer x'` → balance 120
- [ ] **Step 5:** `npm run gen:api` → `src/api/schema.d.ts` exists. Commit `feat: openapi contract and prism mock`.

### Task 2: Frontend foundation (Tailwind, routing, API client, auth state)

**Files:**
- Modify: `frontend/vite.config.ts`, `frontend/src/index.css`, `frontend/src/main.tsx`, `frontend/src/App.tsx`
- Create: `frontend/src/api/client.ts`, `frontend/src/api/endpoints.ts`, `frontend/src/auth/AuthContext.tsx`, `frontend/src/auth/ProtectedRoute.tsx`, `frontend/src/wallet/WalletContext.tsx`, `frontend/public/logo.svg`, `frontend/src/components/Logo.tsx`
- Test: `frontend/src/api/client.test.ts`

**Interfaces:**
- Consumes: `components["schemas"]` from `src/api/schema.d.ts`.
- Produces:
  - `client.ts`: `class ApiError extends Error { status: number; code: string }`; `setToken(t: string | null): void`; `getToken(): string | null` (localStorage key `ecochain.token`, try/catch); `setUnauthorizedHandler(fn: () => void): void`; `request<T>(path: string, init?: RequestInit): Promise<T>` — adds bearer header when token set, JSON content-type unless body is FormData, returns `undefined` for 204, throws `ApiError` from the `Error` body otherwise, calls the unauthorized handler on 401 (except for `/api/auth/login`).
  - `endpoints.ts` typed functions: `login(body)`, `register(body)`, `logout()`, `getMe()`, `changeEmail(body)`, `changePassword(body)`, `getWallet()`, `listHistory()`, `createScan(image: Blob)`, `listRecyclingPoints()`; export type aliases `User, Wallet, HistoryEntry, RecyclingPoint, Category`.
  - `useAuth(): { user: User | null; loading: boolean; login(email, password): Promise<void>; register(name, email, password): Promise<void>; logout(): Promise<void>; setUser(u: User): void }`
  - `useWallet(): { wallet: Wallet | null; refresh(): Promise<void> }`
  - `<ProtectedRoute>` redirects to `/login` when no user after loading.
  - `<Logo className? />` renders `/logo.svg` + "EcoChainDPP" wordmark.
  - Routes: `/login`, `/register`, `/` (dashboard), `/scan`, `/history`; protected ones wrapped.

- [ ] **Step 1:** `npm i react-router tailwindcss @tailwindcss/vite && npm i -D vitest jsdom`; add `test: "vitest run"`, `dev:go: "API_TARGET=http://localhost:8080 vite"` scripts. Vite: tailwind plugin, `server.proxy` for `/api` and `/uploads` → `process.env.API_TARGET ?? 'http://localhost:4010'`, vitest `environment: 'jsdom'`.
- [ ] **Step 2: Write failing tests** `client.test.ts` (mock `fetch` with `vi.fn`):
  - `adds bearer header when token set` → `setToken('abc')`; header `Authorization === 'Bearer abc'`.
  - `throws ApiError with status and code` → 409 `{code:'email_taken',message:'Email already registered'}` → rejects with `status 409`, `code 'email_taken'`.
  - `calls unauthorized handler on 401` → handler called once; not called for `/api/auth/login`.
  - `returns undefined on 204`.
- [ ] **Step 3:** Run `npm test` → FAIL (module missing). Implement `client.ts`, `endpoints.ts`, contexts, routes; `index.css` = `@import "tailwindcss";` plus a green `@theme` (`--color-brand-*` emerald scale). Placeholder `logo.svg` = simple leaf in a circle, with an HTML comment "Replace this file with the EcoChainDPP logo".
- [ ] **Step 4:** `npm test` → PASS; `npm run build` → succeeds. Commit `feat: frontend foundation`.

### Task 3: Login and Register pages

**Files:** Create `frontend/src/pages/LoginPage.tsx`, `frontend/src/pages/RegisterPage.tsx`, `frontend/src/components/AuthLayout.tsx`, `frontend/src/components/FormField.tsx`

**Interfaces:** Consumes `useAuth()`. Produces nothing new.

- [ ] **Step 1:** `AuthLayout`: centered card, `Logo`, tagline "Recycle. Earn. Track every item.", subtle green gradient background. Login form (email, password, "Sign in"), link to Register; Register form (name, email, password `minLength=8`, "Create account"). Pre-fill nothing; show a small hint box "Demo: demo@upc.edu / demo1234" on Login.
- [ ] **Step 2:** Errors from `ApiError.message` shown inline under the form; submit button disabled + spinner while pending; success navigates to `/`.
- [ ] **Step 3: Verify** with Prism + `npm run dev`: login reaches dashboard route; `npm run build` passes. Commit `feat: login and register`.

### Task 4: App shell — top bar, wallet, account menu, dashboard

**Files:** Create `frontend/src/components/TopBar.tsx`, `WalletBadge.tsx`, `AccountMenu.tsx`, `Modal.tsx`, `ChangeEmailDialog.tsx`, `ChangePasswordDialog.tsx`, `CategoryBadge.tsx`, `frontend/src/components/AppLayout.tsx`, `frontend/src/pages/DashboardPage.tsx`

**Interfaces:**
- Consumes `useAuth`, `useWallet`, `listHistory`, `changeEmail`, `changePassword`.
- Produces `<AppLayout>` (TopBar + `<Outlet/>`, max-w-6xl container) used by `/`, `/scan`, `/history`; `<CategoryBadge category />` (icon + color per category: plastic yellow, glass green, paper blue, metal gray, organic brown); `<RecyclingPointsSection />` placeholder slot filled in Task 6.

- [ ] **Step 1:** TopBar: `Logo` left (links to `/`); right: `WalletBadge` (token icon, `120 ECO`, tooltip with shortened address) and `AccountMenu` (avatar initials button → dropdown: name/email header, "Change email", "Change password", divider, "Log out"). Close on outside click and Escape.
- [ ] **Step 2:** Dialogs: Change email (new email, current password) → on success `setUser`, toast-style success line; Change password (current, new `minLength 8`, confirm must match client-side) → success line. API errors inline.
- [ ] **Step 3:** Dashboard: greeting "Hi, {first name}", two large cards side by side (stack on mobile): **Scan item** (camera icon, "Take a photo of what you want to recycle", → `/scan`) and **History** (last 3 entries with `CategoryBadge` + tokens, "View all" → `/history`); below, the recycling-points section.
- [ ] **Step 4: Verify** in browser against Prism: menu opens/closes, both dialogs submit, logout returns to `/login`. `npm run build` passes. Commit `feat: app shell and dashboard`.

### Task 5: Scan page (camera → upload → result)

**Files:** Create `frontend/src/pages/ScanPage.tsx`, `frontend/src/features/scan/useCamera.ts`

**Interfaces:**
- Produces `useCamera(): { videoRef: RefObject<HTMLVideoElement>; status: 'idle'|'starting'|'live'|'error'; error: string | null; start(): Promise<void>; stop(): void; capture(): Promise<Blob> }` — `getUserMedia({video: {facingMode: 'environment'}})`, capture draws video frame to canvas → `toBlob('image/jpeg', 0.85)`; stops tracks on unmount.
- Consumes `createScan`, `useWallet().refresh`.

- [ ] **Step 1:** Page states: *camera* (live preview, round capture button, "Use a photo instead" file input `accept="image/*" capture="environment"`), *review* (captured image, "Retake" / "Send"), *sending*, *done* (image shown from `entry.imageUrl` if non-null, otherwise the local object URL; card "+{tokens} ECO · {category}" with `CategoryBadge`, tx hash shortened, status pill; buttons "Scan another" / "View history").
- [ ] **Step 2:** Errors: camera unavailable → message "Camera not available — you can still upload a photo." with the file input prominent; files > 10 MB rejected client-side with "Photo is too large (max 10 MB)"; API errors inline. After success call `refresh()`.
- [ ] **Step 3: Verify** on `localhost` with Prism: camera opens, capture → send → done screen shows the photo and "+10 ECO". Deny camera permission → fallback works. Commit `feat: scan page`.

### Task 6: History page and recycling-points map

**Files:** Create `frontend/src/pages/HistoryPage.tsx`, `frontend/src/features/points/RecyclingPointsSection.tsx`, `frontend/src/lib/geo.ts`; Test: `frontend/src/lib/geo.test.ts`

**Interfaces:**
- Produces `geo.ts`: `haversineMeters(a: {lat:number,lng:number}, b: {lat:number,lng:number}): number`; `sortByDistance<T extends {lat:number,lng:number}>(origin, points: T[]): (T & {distanceMeters:number})[]`; `formatDistance(m: number): string` (`< 1000` → `"350 m"`, else `"1.2 km"`); `CAMPUS_NORD = {lat: 41.389, lng: 2.113}`.

- [ ] **Step 1: Write failing tests** `geo.test.ts`: Campus Nord → Plaça de Catalunya (41.3870, 2.1700) ≈ 4,760 m (±50); `sortByDistance` puts the closer of two points first; `formatDistance(350) === "350 m"`, `formatDistance(1234) === "1.2 km"`.
- [ ] **Step 2:** Run `npm test` → FAIL. Implement `geo.ts`. Run → PASS.
- [ ] **Step 3:** History page: summary row (total entries, total ECO earned), list/table newest first: date (e.g. "24 Oct 2026, 13:05"), thumbnail or `CategoryBadge` icon, category, `+N ECO`, shortened txHash in monospace with copy button, status pill. Empty state "No scans yet — scan your first item".
- [ ] **Step 4:** `npm i leaflet react-leaflet && npm i -D @types/leaflet`. Section: geolocation (`timeout: 5000`) → origin, else `CAMPUS_NORD` with label "Distances from Campus Nord (location unavailable)". Leaflet map (OSM tiles + attribution, height 380 px), user marker, colored circle markers per point, nearest highlighted and popup opened; side list sorted by distance with `formatDistance` and type badges; "Directions" link to `https://www.openstreetmap.org/directions?to=lat,lng`.
- [ ] **Step 5: Verify** against Prism; `npm test` and `npm run build` pass. Commit `feat: history and recycling points`.

### Task 7: Phase 1 checkpoint

**Files:** Create `README.md` (phase 1 section)

- [ ] **Step 1:** README: prerequisites, `cd frontend && npm install`, run `npm run mock` + `npm run dev`, demo credentials, how to replace the logo, Prism limitations (stateless).
- [ ] **Step 2: Verify** full flow end-to-end in a browser at 1440 px and 390 px widths: login → dashboard → account menu → scan → history → map. No console errors. `npm test && npm run build` pass. Commit `docs: phase 1 readme`. **Report to user: screenshots possible now.**

---

## Phase 2 — Go mock backend + Docker

### Task 8: Go module, generated API, in-memory stores

**Files:**
- Create: `backend/go.mod` (module `ecochaindpp`), `backend/internal/api/oapi-codegen.yaml`, `backend/internal/api/generate.go`, `backend/internal/api/api.gen.go` (generated), `backend/internal/store/store.go`, `backend/internal/store/memory/{users.go,sessions.go,wallets.go,history.go,points.go,seed.go}`
- Test: `backend/internal/store/memory/memory_test.go`

**Interfaces:**
- Produces (`store.go`):
  ```go
  var ErrNotFound, ErrEmailTaken, ErrInvalidCredentials = errors.New(...)
  type User struct{ ID, Name, Email string; CreatedAt time.Time }
  type Wallet struct{ Balance int; Symbol, Address string }
  type Entry struct{ ID, UserID, Category, TxHash, Status string; ImageURL *string; Tokens int; CreatedAt time.Time }
  type Point struct{ ID, Name, Address string; Lat, Lng float64; Types []string }
  type UserStore interface {
      Create(ctx context.Context, name, email, password string) (User, error)
      Authenticate(ctx context.Context, email, password string) (User, error)
      Get(ctx context.Context, id string) (User, error)
      CheckPassword(ctx context.Context, id, password string) error
      UpdateEmail(ctx context.Context, id, email string) (User, error)
      UpdatePassword(ctx context.Context, id, password string) error
  }
  type SessionStore interface { Create(userID string) string; Lookup(token string) (string, bool); Delete(token string) }
  type WalletStore interface { Get(ctx context.Context, userID string) (Wallet, error); Credit(ctx context.Context, userID string, amount int) (Wallet, error) }
  type HistoryStore interface { List(ctx context.Context, userID string) ([]Entry, error); Add(ctx context.Context, e Entry) (Entry, error) }
  type PointStore interface { List(ctx context.Context) ([]Point, error) }
  ```
  `memory.New() *Stores` with fields `Users, Sessions, Wallets, History, Points` (interface-typed) and the demo seed (same data as `openapi.yaml` examples). All memory stores mutex-protected; emails compared case-insensitively; bcrypt for passwords; tokens/IDs from `crypto/rand` hex. New users get a wallet with balance 0 and a random address.
- Generated: `StrictServerInterface`, `NewStrictHandler`, `HandlerFromMux` (oapi-codegen v2, `generate: {std-http-server: true, strict-server: true, models: true}`, package `api`), via `go get -tool github.com/oapi-codegen/oapi-codegen/v2/cmd/oapi-codegen@latest` and `//go:generate go tool oapi-codegen -config oapi-codegen.yaml ../../../openapi.yaml`.

- [ ] **Step 1: Write failing tests** `memory_test.go`: `TestDemoUserLogin` (Authenticate demo creds OK, wrong password → `ErrInvalidCredentials`); `TestCreateDuplicateEmail` (`DEMO@upc.edu` → `ErrEmailTaken`); `TestCreditWallet` (demo 120 + 10 → 130); `TestHistoryNewestFirst` (Add then List → new entry first, 9 entries); `TestSessions` (Create/Lookup/Delete).
- [ ] **Step 2:** `go test ./...` → FAIL. Implement; `go generate ./...` produces `api.gen.go`; `go vet ./... && go test ./...` → PASS. Commit `feat(backend): stores and generated api`.

### Task 9: HTTP handlers

**Files:** Create `backend/internal/api/server.go`, `backend/internal/api/auth.go`; Test `backend/internal/api/server_test.go`

**Interfaces:**
- Produces `type Server struct{ Stores *memory.Stores; UploadDir string }` implementing `StrictServerInterface`; `func NewHandler(s *Server) http.Handler` = generated mux wrapped in `AuthMiddleware` (resolves bearer token → userID into context via `withUserID`/`userIDFrom(ctx) (string, bool)`; protected operations return 401 `Error{code:"unauthorized"}` when absent).
- Error codes: `invalid_request` 400, `unauthorized` 401, `wrong_password` 403, `email_taken` 409, `file_too_large` 413.
- createScan: body limited to 10 MB (`http.MaxBytesReader` in middleware for that path) → 413; part `image` content type must start `image/` → else 400; save as `<id>.jpg|png|webp` in `UploadDir`; random category; tokens per category (plastic 10, glass 12, paper 6, metal 15, organic 5); `imageUrl: "/uploads/<file>"`; status `confirmed`; credit wallet; 201.

- [ ] **Step 1: Write failing tests** (httptest against `NewHandler` with temp UploadDir): `TestLoginAndGetMe`; `TestWalletRequiresAuth` (401, and 401 after logout with same token); `TestRegisterDuplicate409` and `TestRegisterShortPassword400`; `TestChangePasswordWrongCurrent403` then success → login with new password works; `TestCreateScanCreditsWallet` (multipart jpeg → 201, wallet +tokens, history first entry matches, file exists on disk); `TestCreateScanRejectsNonImage400`; `TestCreateScanTooLarge413` (11 MB body).
- [ ] **Step 2:** `go test ./internal/api/` → FAIL. Implement. Run → PASS. Commit `feat(backend): handlers`.

### Task 10: Server main, static serving, contract check

**Files:** Create `backend/cmd/server/main.go`, `backend/internal/api/static.go`; Modify `frontend/package.json` (script `contract`)

**Interfaces:** `func SPAHandler(dir string) http.Handler` — serves files from `dir`, falls back to `index.html` for unknown non-`/api` paths. main: env `PORT` (8080), `UPLOAD_DIR` (`./uploads`), `STATIC_DIR` (empty = don't serve frontend); routes `/api/` → API handler, `/uploads/` → `http.FileServer`, `/` → SPA when `STATIC_DIR` set; request logging.

- [ ] **Step 1:** Add `"contract": "prism proxy ../openapi.yaml http://localhost:8080 -p 4010 --errors"`.
- [ ] **Step 2: Verify** — `go run ./cmd/server` + `npm run contract` + `npm run dev` (default target 4010 now proxies to Go): full browser flow; balance increases after scan, new entry appears in history with the real photo; Prism proxy logs show no violations. Also `npm run dev:go` works directly. Commit `feat(backend): server main and contract check`.

### Task 11: Dockerfile and README

**Files:** Create `Dockerfile`, `.dockerignore`; Modify `README.md`

- [ ] **Step 1:** Multi-stage: `node:22-alpine` → `npm ci && npm run build`; `golang:1.26-alpine` → `CGO_ENABLED=0 go build -o /server ./cmd/server`; runtime `alpine:3.22` (non-root user, `STATIC_DIR=/app/public`, `UPLOAD_DIR=/data/uploads`, `EXPOSE 8080`).
- [ ] **Step 2: Verify** — `docker build -t ecochaindpp . && docker run --rm -p 8080:8080 ecochaindpp`; http://localhost:8080 login + scan works; deep link `/history` reloads fine.
- [ ] **Step 3:** README phase 2 section: run Go locally, contract check, Docker build/run, note that the camera needs HTTPS when accessed from other devices (reverse proxy with TLS on the uni machine). Commit `feat: docker image`.

### Task 12: Architecture diagram

**Files:** Create `docs/architecture.md`

- [ ] **Step 1:** Mermaid diagram + short prose: current (browser React SPA → Go server [API from openapi.yaml, memory stores, uploads disk] ; Prism as mock/contract proxy) and future, dashed (PostgreSQL implementing the store interfaces, blockchain node + ECO token / DPP smart contract via a `WalletStore`/`HistoryStore` adapter, object storage for images, image-classification service called from createScan, real recycling-point source — Barcelona open data / OSM Overpass — behind `PointStore`, HTTPS reverse proxy on the uni machine). Also publish it as a visual page for the user. Commit `docs: architecture diagram`.
