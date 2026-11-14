# EcoChainDPP: citizen web app

Recycling app for the UPC PTI EcoChain project. A citizen scans the QR code on a recycling
point to open a session and drops items into the machine. Each accepted item earns **ECO** tokens.
The app also shows the citizen's deposit history and the nearest recycling points.

- **API contract:** [`pt2-dpp-api/api/openapi.yaml`](../pt2-dpp-api/api/openapi.yaml), the PT2
  team's *EcoChain DPP API* (OpenAPI 3.1, aligned with UNTP). The webapp reads it in place and
  keeps no copy.
- **Backend:** a Go bridge (`backend/`) between the app and
  [`pt2-dpp-api`](../pt2-dpp-api/backend). It forwards every operation the app uses to PT2,
  unchanged. The ML module will plug in here later.
- **Frontend:** React + TypeScript + Vite + Tailwind CSS (`frontend/`). The API types are
  generated from the contract.
- **Mock API:** [Stoplight Prism](https://stoplight.io/open-source/prism) serves the contract
  with the demo data in [`frontend/mock/examples.yaml`](frontend/mock/examples.yaml).

Demo logins with `./deploy.sh` (PT2's demo users; all of them are in
[PT2's README](../pt2-dpp-api/backend/README.md#usuarios-de-prueba)):
- citizen: **`calvocalvet@ecochain.local` / `CalvoCalvet-Demo-2026`**
- recycling point (Punt Verd Demo): **`puntverd@ecochain.local` / `PuntVerd-Demo-2026`**

With the mock, any credentials work.

**The recycling flow** (as PT2 designed it):
1. At the recycling point, the citizen opens **Start recycling** (`/scan`) and scans the point's QR.
   The point shows it on its dashboard ("Your point's QR", its entity id). This opens a 5-minute
   session.
2. The point identifies the item and taps **Mark as recycled** (`/identify` → close screen). Only
   the item and the ML classification are sent; PT2 knows the point from its login.
3. PT2 gives the deposit and its ECO to the citizen whose session is open at that point. The
   reward depends on the material in the DPP (battery 20, clothes 15, metal and glass 10,
   plastic 5, cardboard 3). The citizen sees it in **History**.

## Run everything with Docker (one command)

Requires Docker. From `webapp/`:

```bash
./deploy.sh          # builds and starts PT2 (database + API), the bridge and the app
                     # → http://localhost:8081
./deploy.sh logs     # follow the logs (or: ./deploy.sh logs api)
./deploy.sh status   # list the containers
./deploy.sh down     # stop everything (PT2's database stays in the pgdata volume)
```

It uses PT2's own `pt2-dpp-api/backend/docker-compose.yml` unchanged. `pt2-api.override.yml`
gives their database more time to start, restarts their API if it starts too early, and sets
`FORWARDED_ALLOW_IPS` so PT2 sees each citizen's IP behind the bridge. It also publishes PT2's
ports 5432 and 8000, so stop anything else using them first.

PT2's migrations create the demo users, and the database is kept between runs (volume
`pgdata`). To start from an empty database: `docker compose -f docker-compose.yml down -v`.

Everything goes to PT2: register, log in, profile and wallet, recycling sessions and the deposit
history. To open a session you need an entity with the `RECYCLING_POINT` role; PT2's demo data
doesn't create one, so an admin (La_Coordi) has to register it with `POST /v1/entities`. The
balance shows "—" until PT5 issues the rewards.

## Run locally (for development)

Requires Node 22+.

```bash
cd frontend
npm install
npm run mock     # terminal 1: Prism mock API on http://localhost:4010
npm run dev      # terminal 2: app on http://localhost:5173
```

To try the recycling flow, open **Start recycling** and either:
- show [`docs/demo-point-qr.png`](docs/demo-point-qr.png) to the camera (for example on your
  phone screen), or
- choose "Enter the code instead" and type `731721ef-ec73-4ade-b48d-74f8afa4a6af`.

The camera works on `localhost` without HTTPS.

**Mock limitations:** Prism only replays the examples, so it doesn't keep state. Profile and
wallet edits don't persist, and the history doesn't change. The dev proxy gives each new
recycling session a fresh 5-minute expiry so the countdown works.

### On your phone

Your phone and laptop must be on the same Wi-Fi.

```bash
npm run mock        # terminal 1
npm run dev:phone   # terminal 2: prints a "Network" URL like https://192.168.1.131:5173
```

Open the **Network** URL on your phone. It uses HTTPS because phones only allow the camera and
location on secure pages. The certificate is self-signed, so the browser shows a warning the
first time. Choose *Advanced → Proceed* (Chrome) or *Show details → visit this website*
(Safari). If the page doesn't load, the laptop's firewall may be blocking port 5173.

### Against the real API (PT2, through the Go bridge)

Requires Docker and Go 1.26+. From the repo root:

```bash
docker compose -f pt2-dpp-api/backend/docker-compose.yml up --build   # terminal 1: PT2 on :8000
cd webapp/backend && go run ./cmd/server                              # terminal 2: bridge on :8080
cd webapp/frontend && npm run dev:api                                 # terminal 3: app on :5173
```

Log in with PT2's demo citizen (see above) or register a user in the app. See
[`backend/README.md`](backend/README.md).

Use `API_TARGET=http://host:port npm run dev:api` to point the app at another address.

## Products and passports

- **`/identify`** (signed in): take a photo of a product, or upload one. The app shrinks it to
  1280 px JPEG and sends it to `POST /v1/ml/identify`. ML answers with the product's DPP id.
  - Citizens go to the passport page.
  - Recycling point staff (`RECYCLING_POINT` role) go to the close screen.
- **`/dpp/:dppId`** (public, no sign-in): the passport, readable. It shows recycling, product,
  manufacturer, packaging and materials, carbon footprint, verification, the journey (lifecycle
  events) and every field under "All data". **Recycle** says which container the item goes in
  and sends the citizen to scan a recycling point's QR to earn ECO. PT2's resolver can send
  browsers here: `https://<web app>/dpp/<dppId>`.
- **`/dpp/:dppId/close`** (recycling point staff): **Mark as recycled** registers the deposit
  with PT2 (`POST /v1/recycling/deposits`) and uses the ML classification. PT2 sets the DPP to
  `RECYCLED` and rewards the citizen who has a session open at that point.

**ML is not built yet (PT1).** Without `ML_API_URL` the bridge answers `503` and the app says
"Product recognition isn't available yet". Run `ML_API_URL=http://host:port ./deploy.sh` to use
it. The proposed contract is in [`backend/README.md`](backend/README.md). With the mock
(`npm run dev`), the dev server answers ML itself with the demo product.

**Recycling point user:** PT2's migrations create the demo point, Punt Verd Demo
(`1b6f675f-765b-4971-b8d4-bc8fe279d84d`), with the user `puntverd@ecochain.local`. Other points are
created by an admin (`POST /v1/entities` as La_Coordi), and their users are added to the database.
An accepted deposit needs PT2's platform key, to sign the recycling DTE. Locally, start with
`PLATFORM_PRIVATE_JWK="$(cat ../pt2-dpp-api/examples/demo-keys/platform.private.jwk)" ./deploy.sh`.

## Updating the contract

1. Pull the branch with PT2's change. The webapp reads `pt2-dpp-api/api/openapi.yaml` directly.
2. `npm run gen:api` regenerates `src/api/schema.d.ts`. Then run `npm run build` and fix any
   type errors it reports.
3. `npm run mock` rebuilds the mock spec. If an operation in `mock/examples.yaml` was renamed
   or removed, the build tells you which one.

## Scripts (`frontend/`)

| Script | What it does |
|---|---|
| `npm run dev` | Vite dev server against the Prism mock (`/v1` is proxied to `:4010`) |
| `npm run dev:phone` | Same as `dev`, over HTTPS and reachable from other devices on your network |
| `npm run dev:api` | Vite dev server against the Go bridge (`API_TARGET`, default `:8080`) |
| `npm run mock` | Builds `mock/openapi.mock.yaml` (PT2 contract + demo examples) and starts Prism |
| `npm run gen:api` | Regenerates the TypeScript types from `pt2-dpp-api/api/openapi.yaml` |
| `npm run lint:api` | Lints the contract (Redocly) |
| `npm test` | Unit tests (Vitest) |
| `npm run build` | Typecheck + production build into `dist/` |

## Notes and assumptions

- **Token units:** `tokenBalance` and reward amounts are minimal units. The `ECO` token has
  **0 decimals** (PT5's `EcoChainRegistry`), so `"10"` is 10 ECO. Both are set in `src/lib/tokens.ts`.
- **Recycling point QR codes:** the contract doesn't fix their format. The app takes the first
  UUID in the QR text, so a bare id, a URL or the point's `did:web` all work.
- **Map:** the contract has no endpoint that lists recycling points with coordinates, so the map
  uses local mock data (`src/features/points/points.ts`).
- **Not in the contract:** change email, change password, and logout (the app logs out by
  deleting its tokens on the device).
- **Login limit behind the bridge:** PT2 allows 5 logins per minute per IP. Every request reaches
  PT2 from the bridge, so PT2 has to trust the bridge's `X-Forwarded-For`
  (`FORWARDED_ALLOW_IPS`, see `backend/README.md`) or the limit is shared by all users.

## Changing the logo

Replace `frontend/public/logo.svg` (and `favicon.svg`) and keep the same names.

## Project layout

```
deploy.sh               runs everything locally with Docker
docker-compose.yml      PT2 (included from pt2-dpp-api) + bridge + web app
pt2-api.override.yml    startup fixes applied on top of PT2's compose file
backend/                Go bridge to pt2-dpp-api (see backend/README.md), with its Dockerfile
frontend/               with its Dockerfile and nginx.conf (serves the app, forwards /v1)
  mock/examples.yaml    demo data for the Prism mock
  scripts/              builds the mock spec from the PT2 contract + examples
  src/api/              generated types, HTTP client (tokens, refresh, errors), endpoints
  src/auth/             session state
  src/components/       top bar, wallet, account menu, deposit rows
  src/features/scan/    camera, QR scanner, session countdown
  src/features/points/  recycling points map (Leaflet + OpenStreetMap)
  src/pages/            login, register, dashboard, scan, history
docs/                   design specs, plans, architecture diagram, demo QR
```
