# EcoChainDPP: citizen web app

Recycling app for the UPC PTI EcoChain project. A citizen scans the QR code on a recycling
point to open a session and drops items into the machine. Each accepted item earns **ECO** tokens.
The app also shows the citizen's deposit history and the nearest recycling points. Supply-chain
companies use it too: manufacturers register product passports (DPP), and manufacturers,
logistics and retailers update a package's status.

- **API contract:** [`pt2-dpp-api/api/openapi.yaml`](../pt2-dpp-api/api/openapi.yaml), the PT2
  team's *EcoChain DPP API* (OpenAPI 3.1, aligned with UNTP). The webapp reads it in place and
  keeps no copy.
- **Backend:** a Go bridge (`backend/`) between the app and
  [`pt2-dpp-api`](../pt2-dpp-api/backend). It forwards every operation the app uses to PT2,
  unchanged.
- **ML:** the PT1 material classifier (YOLO, `yolo26s-cls_v1.5.onnx`) runs in the browser with
  ONNX Runtime Web.
- **Frontend:** React + TypeScript + Vite + Tailwind CSS (`frontend/`). The API types are
  generated from the contract.
- **Mock API:** [Stoplight Prism](https://stoplight.io/open-source/prism) serves the contract
  with the demo data in [`frontend/mock/examples.yaml`](frontend/mock/examples.yaml).

Demo logins with `./deploy.sh` (PT2's demo users; all of them are in
[PT2's README](../pt2-dpp-api/backend/README.md#usuarios-de-prueba)):
- citizen: **`calvocalvet@ecochain.local` / `CalvoCalvet-Demo-2026`**
- recycling point (Punt Verd Demo): **`puntverd@ecochain.local` / `PuntVerd-Demo-2026`**
- manufacturer and logistics (Hacendado): **`fabricante@ecochain.local` / `Fabricante-Demo-2026`**
- retailer (CalJordi): **`caljordi@ecochain.local` / `CalJordi-Demo-2026`**

With the mock, any credentials work.

**The recycling flow** (as PT2 designed it):
1. At the recycling point, the citizen opens **Start recycling** (`/scan`) and scans the point's QR.
   The point shows it on its dashboard ("Your point's QR", its entity id). This opens a 5-minute
   session.
2. The point scans the item's QR in **Scan an item** (`/identify`), then moves the camera back
   and takes a photo of the whole item. The ML model classifies that photo in the browser, and
   **Mark as recycled** (`/recycle`) sends the only
   `POST /recycling/deposits`: the QR text exactly as read, plus the classification. PT2 knows the
   point from its login and answers with the DPP.
3. PT2 gives the deposit and its ECO to the citizen whose session is open at that point. The
   reward depends on the material in the DPP (battery 20, clothes 15, metal and glass 10,
   plastic 5, cardboard 3). The citizen sees it in **History**.

## Run everything with Docker (one command)

Requires Docker with Docker Compose 2.20 or later (`docker compose version`): `docker-compose.yml`
uses `include` to pull in PT2's compose file, and older versions reject it. `deploy.sh` also
needs `curl`, to wait until the services answer. From `webapp/`:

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
history. To open a session you need an entity with the `RECYCLING_POINT` role: PT2's migrations
create Punt Verd Demo (see "Recycling point user" below). The balance shows "—" when PT2 can't
read it from the blockchain: the user has no wallet, or PT2 runs without a network (as
`./deploy.sh` does).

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

### On your phone, against the real API

`./deploy.sh` serves the app on plain HTTP (`:8081`), so a phone opening it from another device
gets no camera. Keep the Docker stack running and put the HTTPS dev server in front of it:

```bash
cd webapp && ./deploy.sh                              # PT2, bridge and web on :8081
cd frontend && npm install && npm run dev:phone:api   # prints a "Network" URL like https://192.168.1.131:5173
```

Open the **Network** URL on your phone and accept the certificate (see *On your phone* above).
`/v1` goes to the nginx on `:8081`, which forwards it to the bridge. `dev:api` doesn't work here
because `deploy.sh` doesn't publish the bridge's port 8080.

## Products and passports

- **`/identify`, recycling point staff** (`RECYCLING_POINT` role): in two steps. The camera reads
  the item's QR, then the staff member moves back and takes a photo of the whole item, which goes
  to the ML classifier (see "ML classifier"). Then comes `/recycle`.
- **`/identify`, citizens:** the camera reads the QR on the package and opens its passport
  (`/dpp/:dppId`). `/scan` does the same when the QR it reads belongs to a package and not to a
  recycling point.
- **`/register-dpp`** (`MANUFACTURER`): the manufacturer uploads a signed DPP credential
  (`vc+jwt`) and gets the QR to print on the package, plus the list of its DPPs.
- **`/update-status`** (`MANUFACTURER`, `LOGISTICS`, `RETAILER`): changes a package's status by
  uploading the signed event (DTE, a `vc+jwt`). The package comes from the DTE itself, and PT2
  checks the rest. Demo chain: Hacendado creates and ships, CalJordi receives and sells, the
  recycling point recycles. On iPhone/iPad the file picker accepts any file, because iOS doesn't
  know `.jwt`.
- **`/dpp/:dppId`** (public, no sign-in): the passport, readable. It shows recycling, product,
  manufacturer, packaging and materials, carbon footprint, verification, the journey (lifecycle
  events) and every field under "All data". **Recycle** says which container the item goes in
  and sends the citizen to scan a recycling point's QR to earn ECO. PT2's resolver sends browsers
  that open the item's QR here when it runs with `WEBAPP_URL=https://<web app>`.
- **`/recycle`** (recycling point staff): shows the QR read and the detected material.
  **Mark as recycled** registers the deposit with PT2 (`productId` = the QR text, never parsed),
  with a single idempotency key per scan, and then shows the result and the DPP. PT2 sets the DPP
  to `RECYCLED` and rewards the citizen who has a session open at that point.

**ML classifier (PT1).** The model runs in the browser with ONNX Runtime Web
(`onnxruntime-web`). It uses WebGPU when the device supports it and WASM (CPU) otherwise.
[`frontend/src/features/identify/classifier.ts`](frontend/src/features/identify/classifier.ts)
exposes `classify(frame: ImageData) → Promise<{ materialCategory, confidence, modelVersion }>`. It
calls `features/scan/useYoloClassifier.ts`, which loads `frontend/public/models/yolo26s-cls_v1.5.onnx`.
`YoloModelPreloader` starts loading the model as soon as a `RECYCLING_POINT` user signs in, so it
is usually ready by the first scan; on a slow connection or device the first scan may still wait
for it to finish. To change the model, put the `.onnx` in `public/models/` under a **new file
name** and update `MODEL_PATH` in `useYoloClassifier.ts` and `modelVersion` in `classifier.ts`.
nginx tells browsers to cache `/models/` for a year, so a file replaced under the same name
would keep loading the old model. The classifier must **not** call the
API: `/recycle` sends the only deposit.

The bridge still has `POST /v1/ml/identify` (503 without `ML_API_URL`), but the app no longer
uses it.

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
| `npm run dev:phone:api` | HTTPS and reachable on your network, against the Docker stack from `./deploy.sh` (`:8081`) |
| `npm run mock` | Builds `mock/openapi.mock.yaml` (PT2 contract + demo examples) and starts Prism |
| `npm run gen:api` | Regenerates the TypeScript types from `pt2-dpp-api/api/openapi.yaml` |
| `npm run lint:api` | Lints the contract (Redocly) |
| `npm run lint` | Lints the code (oxlint) |
| `npm test` | Unit tests (Vitest) |
| `npm run build` | Typecheck + production build into `dist/` |

## Notes and assumptions

- **Token units:** `tokenBalance` and reward amounts are minimal units. The `ECO` token has
  **0 decimals** (PT5's `EcoChainRegistry`), so `"10"` is 10 ECO. Both are set in `src/lib/tokens.ts`.
- **Recycling point QR codes:** the contract doesn't fix their format. The app takes the first
  UUID in the QR text, so a bare id, a URL or the point's `did:web` all work.
- **Map:** the contract has no endpoint that lists recycling points with coordinates, so the map
  uses a static list (`src/features/points/points.ts`): the 7 Punts Verds de Zona (deixalleries)
  of Barcelona from the Ajuntament's open data
  ([Punts verds de la ciutat de Barcelona](https://opendata-ajuntament.barcelona.cat/data/dataset/punts-verds),
  CC BY 4.0, cited on the map). The dataset doesn't list accepted materials, so every point takes
  all categories. Punt Verd Les Corts-Pedralbes keeps the id of the demo point in `mock/examples.yaml`.
  The map is shown to citizens and admins only.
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
  public/models/        ML models (.onnx); the app loads yolo26s-cls_v1.5, the yolo26n ones are
                        earlier versions
  src/auth/             session state, routes protected by role
  src/components/       top bar, wallet, account menu, deposit rows
  src/features/scan/    camera, QR scanner, session countdown, YOLO classifier and preloader
  src/features/identify/  recycling point scanner (QR + photo), classifier.ts
  src/features/dpp/     passport view, recycle panel, status panel, DPP list
  src/features/points/  recycling points map (Leaflet + OpenStreetMap), point QR card
  src/lib/              QR, DPP, DTE, tokens, wallet and geo helpers
  src/pages/            login, register, dashboard, scan, history, identify, recycle, dpp,
                        register-dpp, update-status
docs/                   architecture.md, demo-point-qr.png, superpowers/ (design specs and plans)
```
