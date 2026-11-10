# EcoChainDPP — Demo Web App Design

Date: 2026-10-26
Status: approved — two-phase delivery, deadline close

## Delivery phases (approved)

The API contract comes first: **`openapi.yaml` (OpenAPI 3.0) at the repo root is the source of
truth.** Every endpoint, schema and realistic example lives there.

1. **Phase 1 — screenshot-ready (priority, deadline close):** `openapi.yaml` with realistic
   examples + the complete React frontend, running against **Stoplight Prism**
   (`prism mock openapi.yaml`). Prism is stateless: login always succeeds, balance/history do
   not change after a scan, and the scan result image is the locally captured preview. That is
   acceptable for screenshots. Frontend TS types are generated from the spec
   (`openapi-typescript`).
2. **Phase 2 — real mock backend:** Go server whose types/interfaces are generated from the
   same spec (`oapi-codegen`), in-memory stores, uploads stored on disk, Dockerfile. Verified
   against the spec with `prism proxy`. The frontend does not change; only the Vite proxy
   target switches from Prism (port 4010) to Go (port 8080).

Phase 1 must be finished and usable on its own before phase 2 starts.

## Intent

EcoChainDPP is a recycling app for a UPC (PTI) course project. A user photographs an item
they want to recycle and earns tokens for it, stored in a wallet. Recycling history and token
balances will eventually live on a blockchain and/or a database; for now everything behind the
API is mocked.

The immediate goal is a **first-version demo shown via screenshots** taken on the developer's
laptop (`localhost`). Deployment to a university machine comes later, but a Dockerfile must be
ready for it.

## Goals

- Login / Register screen.
- Main page with:
  - Top bar: logo slot + "EcoChainDPP" name, wallet balance (token icon + amount), account menu
    (Change email, Change password, Logout).
  - Two primary cards: **Scan item** (camera) and **History**.
  - **Nearest recycling point** section with a map.
- Camera: open the live camera, capture a photo, upload it to the Go server, display the stored
  image back. A successful scan adds a mock history entry and credits mock tokens, so the demo
  shows the full loop: photo → reward → appears in history.
- History: list of past scans (date, thumbnail if available, item category, tokens earned,
  mock transaction hash).
- Recycling points: map (OpenStreetMap tiles via Leaflet, no API key) with ~6–8 mock points
  around UPC Campus Nord (Barcelona), colored by type (plastic, glass, paper, organic). Uses
  browser geolocation; nearest point highlighted with distance. Falls back to campus center if
  location is denied.
- Local development workflow, then a multi-stage Dockerfile producing a single container.
- After the build: an architecture diagram that includes future connections (DB, blockchain,
  real recycling-point data, image classification).

## Non-goals (for this version)

- Real persistence. Users, history and wallet are in memory; they reset on server restart.
- Real authentication security beyond the basics (no email verification, no password reset by
  email, no rate limiting).
- Image recognition / classification of the item.
- HTTPS. Camera works on `localhost`, which is all the screenshot demo needs.
- Multiple languages (English only; keep strings easy to extract later).
- Real recycling-point data source.

## Anti-goals

- Coupling handlers or frontend to the mock storage. Swapping mocks for a DB/blockchain must
  not require changing HTTP handlers or the React app.
- Needing paid API keys (e.g. Google Maps) to run the demo.

## Constraints

- Backend: Go. Frontend: React + TypeScript + Vite + Tailwind CSS. (User's choice.)
- English UI.
- App name: **EcoChainDPP**. A clearly marked logo slot (placeholder component/image file
  that can be replaced by dropping in a file).
- Must run locally first; Dockerfile for later deployment.
- Toolchain available: Go 1.26, Node 22, npm, Docker, Podman. Prism and codegen tools run via
  npm devDependencies / `go run`, no global installs.
- API must conform to `openapi.yaml`.

## Architecture (decided)

### Repository layout

```
webapp/
  backend/            Go module
    cmd/server/       main.go
    internal/
      api/            HTTP handlers + router + auth middleware
      store/          interfaces (UserStore, HistoryStore, WalletStore, PointStore)
      store/memory/   in-memory mock implementations + seed data
    uploads/          saved photos (gitignored)
  frontend/           Vite + React + TS + Tailwind
    public/logo.svg   placeholder logo — replace to rebrand
  openapi.yaml        API contract (source of truth)
  Dockerfile          multi-stage: build frontend, build Go, slim runtime image
  README.md           how to run locally and with Docker
  docs/
```

### Backend

- Go standard library `net/http` (Go 1.22+ routing patterns), minimal dependencies.
- Storage behind interfaces in `internal/store`; `memory` package implements them. Handlers
  depend only on the interfaces. Future `postgres`/`blockchain` packages implement the same
  interfaces.
- Auth: mock but functional. Passwords hashed with bcrypt in memory; login returns a random
  session token kept in memory, sent by the frontend as `Authorization: Bearer <token>`.
  Seeded demo user: `demo@upc.edu` / `demo1234`, with a starting balance and ~8 history entries.
- In production, Go serves the built frontend (static files + SPA fallback to `index.html`) and
  `/api/*` on one port (default 8080, configurable via `PORT`).

### API (all JSON, under `/api`)

| Method | Path | Purpose |
|---|---|---|
| POST | /api/auth/register | create user, returns token + user |
| POST | /api/auth/login | returns token + user |
| POST | /api/auth/logout | invalidates token |
| GET | /api/me | current user |
| PUT | /api/me/email | change email (requires current password) |
| PUT | /api/me/password | change password (requires current password) |
| GET | /api/wallet | balance + token symbol |
| GET | /api/history | list of scans, newest first |
| POST | /api/scans | multipart image upload → saves file, creates history entry, credits tokens; returns entry |
| GET | /api/recycling-points | list of points; the client computes distances from its location |

Uploaded images are served as static files at `/uploads/{file}` (outside the API contract).

### Frontend

- React Router: `/login`, `/register`, `/` (dashboard), `/scan`, `/history`.
- Auth token kept in `localStorage`; protected routes redirect to `/login`.
- Vite dev server proxies `/api` to `localhost:8080`.
- Camera via `getUserMedia` (rear camera preferred), capture to canvas → JPEG blob → upload.
  Fallback: `<input type="file" accept="image/*" capture="environment">` when live camera is
  unavailable (no permission, insecure context).
- Map: Leaflet + react-leaflet with OpenStreetMap tiles.
- Visual style: clean, green "eco" palette, mobile-friendly but looks good on laptop for
  screenshots.

### Local workflow

- Phase 1: `cd frontend && npm run mock` (Prism on :4010) and `npm run dev` → http://localhost:5173
- Phase 2: `cd backend && go run ./cmd/server` (:8080) and `cd frontend && npm run dev:go`
- Contract check: `npm run contract` (Prism proxy on :4010 in front of Go, validating traffic)
- Docker: `docker build -t ecochaindpp . && docker run -p 8080:8080 ecochaindpp`

## Builder's calls (decided by Claude, open to change)

- Token symbol: **ECO**; each scan credits a mock 5–15 ECO depending on a randomly assigned
  category (plastic, glass, paper, metal, organic).
- Mock transaction hash shown in history (`0x…` random hex) to hint at the blockchain future.
- Session tokens instead of JWT (simpler; easy to replace).
- Uploaded images stored on local disk under `backend/uploads` (or `/data/uploads` in the
  container).
- Tests (kept lean given the deadline): spec lint (`prism`/`redocly lint`), frontend typecheck +
  build in phase 1; Go unit tests for memory stores and key handlers (auth, scan upload) plus a
  Prism proxy contract run in phase 2. No E2E tests.

## Deliverables after build

1. Running app locally (backend + frontend).
2. Dockerfile verified with a local build and run.
3. Architecture diagram (current mock architecture + future connections: database, blockchain /
   smart contract for tokens and DPP records, real recycling-point source such as Barcelona
   open data or OSM Overpass, image classification service, HTTPS reverse proxy on the uni
   machine).

---

## Revision 2 (2026-10-26): adopt the PT2 team contract

The team's API contract (PT2, `EcoChain DPP API` v0.4.0, OpenAPI 3.1, UNTP-aligned) replaces our
own `openapi.yaml`. This app is the citizen web app (PT4). Decisions agreed with the user:

- **Contract files are kept byte-exact**: `api/openapi.yaml`, `schemas/dpp.schema.json`,
  `schemas/dte.schema.json` (layout matches the spec's `../schemas/...` refs). We never edit them.
- **Demo examples live outside the contract** in `frontend/mock/examples.yaml`. A script merges
  them into `api/openapi.mock.yaml` (generated, gitignored) which Prism serves. A new spec
  version from PT2 drops in without merge work.
- **Base path `/v1`**. Prism serves routes without it, so the Vite proxy strips `/v1` only in mock
  mode. `npm run dev:api` targets a real backend at `http://localhost:8000` unchanged.
- **Auth**: `TokenPair` (access + refresh). Client refreshes once on 401 and retries; failed
  refresh logs out. Register returns a `User` (no token) → app logs in right after. Passwords ≥ 10.
- **Errors**: RFC 9457 `problem+json`; the message shown is `detail`, else `title`.
- **Wallet**: from `User.walletAddress` / `User.tokenBalance` (string, minimal units, **18
  decimals assumed**, symbol `ECO` is an app constant). Wallet popup lets the user add/change the
  address via `PATCH /users/me` (`^0x[0-9a-fA-F]{40}$`).
- **Scan**: camera reads the **recycling point's QR** → `POST /recycling/sessions {pointId}` →
  session screen with point name (`GET /entities/{id}`), countdown to `expiresAt`, "Close
  session" (`DELETE`). Manual code entry when the camera is unavailable. The point id is the first
  UUID found in the QR text (works for raw UUID, URL or `did:web`), an assumption to confirm with
  PT2. In mock mode the dev proxy rewrites `expiresAt` to now + 5 min because Prism is static.
- **History**: `GET /users/me/deposits` (cursor pagination, "Load more"). Accepted deposits show
  reward amount/status/tx hash; rejected ones show reasons in plain English.
- **Account menu**: "Edit profile" (display name) + "Log out". Change email/password removed: no
  endpoint in the contract.
- **Materials**: `plastic, glass, cardboard, metal, battery, clothes` (PT1 model classes).
- **Recycling-point map**: still local mock data (the contract has no endpoint to list points or
  coordinates).
- **Non-citizen accounts** (ENTITY/ADMIN) can log in; the dashboard says recycling is for citizen
  accounts and hides the scan card.
- The Go backend under `backend/` was written for the old contract and is now stale. The API
  belongs to PT2; whether this repo keeps a Go server is an open question for the user.

**Update (2026-10-26):** the outdated Go prototype under `backend/` was removed at the user's
request, to revisit later. It can be restored with `git checkout 66d5763 -- backend`.
