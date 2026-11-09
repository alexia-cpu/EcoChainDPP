# EcoChainDPP: citizen web app

Recycling app for the UPC PTI EcoChain project. A citizen scans the QR code on a recycling
point to open a session and drops items into the machine. Each accepted item earns **ECO** tokens.
The app also shows the citizen's deposit history and the nearest recycling points.

- **API contract:** [`api/openapi.yaml`](api/openapi.yaml): the PT2 team's *EcoChain DPP API*
  (OpenAPI 3.1, aligned with UNTP), with its JSON Schemas in [`schemas/`](schemas). These files
  are kept exactly as PT2 publishes them. Replace them when a new version comes out.
- **Frontend:** React + TypeScript + Vite + Tailwind CSS (`frontend/`). The API types are
  generated from the contract.
- **Mock API:** [Stoplight Prism](https://stoplight.io/open-source/prism) serves the contract
  with the demo data in [`frontend/mock/examples.yaml`](frontend/mock/examples.yaml).

Demo login: **`demo@upc.edu` / `demo1234`**. With the mock, any credentials work.

## Run locally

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

### Against the Go backend

```bash
cd backend && go run ./cmd/server   # terminal 1: API on http://localhost:8000/v1
cd frontend && npm run dev:api      # terminal 2: proxies /v1 to http://localhost:8000
```

Requires Go 1.26+. Nothing it depends on exists yet (database, blockchain, verifier), so it
answers with zero values: any login works, the balance is 0 and the history is empty. See
[`backend/README.md`](backend/README.md).

Use `API_TARGET=http://host:port npm run dev:api` for another address.

## Updating the contract

1. Replace `api/openapi.yaml` and `schemas/*.json` with PT2's new version.
2. `npm run gen:api` regenerates `src/api/schema.d.ts`. Then run `npm run build` and fix any
   type errors it reports.
3. `npm run mock` rebuilds the mock spec. If an operation in `mock/examples.yaml` was renamed
   or removed, the build tells you which one.

## Scripts (`frontend/`)

| Script | What it does |
|---|---|
| `npm run dev` | Vite dev server against the Prism mock (`/v1` is proxied to `:4010`) |
| `npm run dev:phone` | Same as `dev`, over HTTPS and reachable from other devices on your network |
| `npm run dev:api` | Vite dev server against a real API (`API_TARGET`, default `:8000`) |
| `npm run mock` | Builds `api/openapi.mock.yaml` (contract + demo examples) and starts Prism |
| `npm run gen:api` | Regenerates the TypeScript types from `api/openapi.yaml` |
| `npm run lint:api` | Lints the contract (Redocly) |
| `npm test` | Unit tests (Vitest) |
| `npm run build` | Typecheck + production build into `dist/` |

## Notes and assumptions

- **Token units:** `tokenBalance` and reward amounts are minimal units with **18 decimals**,
  and the app calls the token `ECO`. Both are set in `src/lib/tokens.ts`.
- **Recycling point QR codes:** the contract doesn't fix their format. The app takes the first
  UUID in the QR text, so a bare id, a URL or the point's `did:web` all work.
- **Map:** the contract has no endpoint that lists recycling points with coordinates, so the map
  uses local mock data (`src/features/points/points.ts`).
- **Not in the contract:** change email, change password, and logout (the app logs out by
  deleting its tokens on the device).

## Changing the logo

Replace `frontend/public/logo.svg` (and `favicon.svg`) and keep the same names.

## Project layout

```
api/openapi.yaml        PT2 API contract (do not edit)
schemas/                UNTP DPP / DTE JSON Schemas referenced by the contract (do not edit)
frontend/
  mock/examples.yaml    demo data for the Prism mock
  scripts/              builds the mock spec from contract + examples
  src/api/              generated types, HTTP client (tokens, refresh, errors), endpoints
  src/auth/             session state
  src/components/       top bar, wallet, account menu, deposit rows
  src/features/scan/    camera, QR scanner, session countdown
  src/features/points/  recycling points map (Leaflet + OpenStreetMap)
  src/pages/            login, register, dashboard, scan, history
docs/                   design spec, plans, architecture diagram, tech stack image, demo QR
```
