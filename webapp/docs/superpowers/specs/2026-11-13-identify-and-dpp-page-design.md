# Identify a product, show its DPP, close it as recycled: design

Date: 2026-11-13. Status: approved in chat. Branch: `cristian` of the EcoChainDPP repo.

## Intent

A product's passport (DPP) is public, but today nobody can read it. The QR leads to PT2's
resolver, which redirects to the API's JSON. Nothing in the web app fetches or shows a DPP.

The team's idea is that the product is recognised **from a photo**: the web app sends the image to
the ML module (PT1), and ML answers with the DPP id if the product is valid, or with an error. Then:

- a **citizen** (or anyone) reads the passport and learns how to recycle the item;
- **staff at a recycling point** (an entity with the `RECYCLING_POINT` role) receive the item from
  a citizen and **close** the passport: the item counts as recycled and the citizen earns ECO.

In PT2, closing is `POST /recycling/deposits`. PT2 checks the item, sets the DPP to `RECYCLED`,
signs the recycling DTE and gives the reward to the citizen who has a session open at that point.

## Goals

- **Bridge:** `POST /v1/ml/identify` forwards the photo to the ML service.
- **`/identify`:** take a photo (or pick an image) and send it. Then go to the DPP page, or, for
  recycling point staff, to the close screen.
- **`/dpp/:dppId`:** a public, readable page for a DPP. It is the target of the ML flow, and
  later of the resolver.
- **`/dpp/:dppId/close`:** recycling point staff mark the item as recycled.
- A "Recycle" action on the DPP page tells the citizen which container to use. It also sends them
  to scan the point's QR (`/scan`), which opens the session that earns them ECO.

## Non-goals

- The ML service itself, and how it reads the QR from the photo. That is PT1's work.
- PT2's resolver sending browsers to `/dpp/:dppId`. That is PT2's change, so we only give them
  the URL.
- Creating or editing DPPs, and lifecycle events other than recycling (manufacturer, logistics,
  retailer screens).
- `POST /dpp/{id}/verify`. It needs a login, and the page must work without one.

## Anti-goals

- The DPP page must not be a JSON dump or a string. If the page shows raw JSON as the main view,
  it has failed.
- The bridge must not fake ML. Without ML there is no DPP id, so the app says so.
- Nothing outside `webapp/` changes.

## Constraints

- **PT2 contract** (`pt2-dpp-api/api/openapi.yaml`, read in place):
  - `GET /v1/dpp/{dppId}` is public and returns a `DPPRecord`: `decoded` (the passport), `status`,
    `version`, `credentialDigest`, `anchorTxHash`, `productId` and dates.
  - `GET /v1/dpp/{dppId}/events` is public and returns a list of `LifecycleEvent`.
  - `GET /v1/entities/{id}` is public.
  - `POST /v1/recycling/deposits` requires the `RECYCLING_POINT` role and an `Idempotency-Key`.
    Its body is `{ productId, classification: { materialCategory, confidence, modelVersion } }`.
  - `createDeposit` answers:
    - `201` with `result` `ACCEPTED` or `REJECTED`, plus `reasons`;
    - `409` with `code` `NO_OPEN_SESSION` or `MULTIPLE_OPEN_SESSIONS`;
    - `403` when the entity can't register deposits;
    - `422` for invalid data;
    - `503` when the platform has no signing key.
- **No recycling point user exists, and the API can't create one.** The contract only registers
  citizens, and PT2's demo migrations have no `RECYCLING_POINT` entity. **Decided:** the recycling
  point entity and its user are added to the database by hand. Local tests do the same from a
  script in the scratchpad that is never committed.
- **The ML service isn't built yet; PT1 will build it later.** The contract below is our proposal.
  Until then, the bridge answers `503` and mock mode answers with a demo result.
- `GET /users/me` gives the user's `roles`. The contract says the web app chooses screens with
  them.
- The app's UI is in English and styled with Tailwind, like the existing pages. The camera code
  is in `features/scan/useCamera.ts`.

## Approaches (DPP page)

- **A. Fixed sections with two-column tables.** Reads well. New PT2 fields don't show until we
  add them.
- **B. A generic table of the whole JSON.** Never out of date, but noisy: `idScheme`, `type` and
  vocabulary URLs on every row.
- **C. A, plus a collapsible "All data" section with B.** **Chosen by the user.** Citizens see
  what matters, and the full detail is one click away.

The other parts have one sensible way each. The bridge already proxies PT2, so ML gets the same
treatment. Closing must be `createDeposit`, because it is the only way PT2 reaches `RECYCLED`.

## ML contract (to agree with PT1)

```
POST /v1/ml/identify        (on the ML service: same path the bridge receives)
Content-Type: multipart/form-data, field "image" (JPEG)
Authorization: the user's bearer token, forwarded as is (ML may ignore it)

200 { "dppId": "<uuid>",
      "classification": { "materialCategory": "plastic", "confidence": 0.93, "modelVersion": "v1.1" } }
4xx application/problem+json  (e.g. 422 "No valid product in the photo")
```

PT2 needs the `classification` to register a deposit: it checks that the material matches the
DPP. The `productId` (QR content) is taken from the DPP record, so ML doesn't send it.

## Design

### Bridge (`webapp/backend`)

- New optional variable `ML_API_URL` (scheme and host only, like `PT2_API_URL`) and `ML_TIMEOUT`
  (default `15s`, because inference is slower than PT2).
- With `ML_API_URL` set, `POST /v1/ml/identify` goes through `newProxy`, unchanged. This is the
  "ML gets its own upstream and list" spot that `routes()` already describes.
- Without it, the route answers `503` problem `"ML not available"`. Other `/v1/ml/...` paths
  answer `404`.

### `/identify` (logged in; citizens and recycling point staff)

- A dashboard card, "Identify a product", for both roles. Recycling point staff (`RECYCLING_POINT`
  in `roles`) now get that card instead of only the "not a citizen" notice.
- The camera preview comes from `useCamera`, with a "Take photo" button. If there is no camera or
  permission is denied, an "Upload a photo instead" file input appears (`accept="image/*"`;
  `capture="environment"` opens the camera on phones).
- Every image, from the camera or from a file, is resized on a canvas to 1280 px on its longest
  side and sent as JPEG at quality 0.85, which is about 150–500 KB. That stays under nginx's
  default 1 MB body limit, so `nginx.conf` doesn't change. While the photo is sent, the screen
  shows "Identifying…".
- Results:
  - `200`: a recycling point user goes to `/dpp/{dppId}/close`, carrying the `classification` in
    router state; anyone else goes to `/dpp/{dppId}`.
  - `503`: "Product recognition isn't available yet."
  - `413`: "The photo is too large."
  - Any other error shows the problem's `detail` and a "Try again" button.

### `/dpp/:dppId` (public)

- It is outside `ProtectedRoute`. A light public layout shows the logo, plus "Sign in" when
  logged out or "Back to app" when logged in.
- It calls `getDpp` and `listDppEvents` in parallel. A failed events call hides the timeline but
  not the page. A `404` gives "No passport with this id".
- **Header:** product name, manufacturer, batch, and a status badge (`MANUFACTURED`…`RECYCLED`
  with readable labels).
- **Sections**, each a two-column table (label | value), where rows with no value are skipped:
  - **Recycling:** container (`wasteStream` with its colour and Spanish container name, e.g.
    `YELLOW` → "Yellow bin (plastics and cans)", `CLEAN_POINT` → "Recycling point"), recyclable
    yes/no, instructions.
  - **Product:** name, category (`productCategory[].name`), production date, country, facility,
    item number.
  - **Manufacturer:** name, registered id (NIF) and country.
  - **Packaging:** description, weight and volume (with units: `GRM` → g, `MLT` → ml, `KGM` →
    kg). Materials go in a small table with part, material, mass %, recycled % and hazardous.
  - **Carbon footprint:** each `performanceClaim` with its metric and measure, and the standard
    as a link.
  - **Verification:** version, `credentialDigest` (shortened, copyable), blockchain anchoring
    (`anchorTxHash` or "Pending"), issuer DID, and the created and updated dates.
- **Journey:** a vertical timeline of the events (`newStatus` label and `recordedAt` date).
- **"All data"** is a closed `<details>`. Inside, a flat two-column table lists every leaf of
  `decoded` by path (`credentialSubject.packaging.materialUsed[0].name` → `Cuerpo`), plus the
  record fields. The JWT is left out (too long, and not readable).
- **"Recycle" button** (hidden when the status is `RECYCLED`). It opens a panel with the
  container, the instructions, and:
  - for a logged-in citizen: "Take it to a recycling point and scan the point's QR to earn ECO"
    → `/scan`;
  - when logged out: the same text with "Sign in to earn ECO" → `/login`.
- Not recyclable (`recyclable: false`): the panel says so and shows the instructions only.

### `/dpp/:dppId/close` (logged in, `RECYCLING_POINT` only)

- Other roles are sent to `/dpp/:dppId`.
- It shows a short summary of the DPP (name, manufacturer, status, container) and the ML
  classification (material, confidence %).
- Without a classification in router state (page reloaded or opened directly), it shows "Take
  the photo again" → `/identify`, because PT2 needs the classification.
- **"Mark as recycled"** calls `createDeposit` with `productId` from the record, the
  classification, and an `Idempotency-Key`. The key is created once per screen, so a retry after
  a network error reuses it. Results:
  - `ACCEPTED`: "Recycled. The citizen gets their ECO", and the reward status if present.
  - `REJECTED`: the reasons, with the existing `reasonLabel` texts.
  - `409 NO_OPEN_SESSION`: "No citizen has a session at this point. Ask them to scan the point's
    QR first."
  - `409 MULTIPLE_OPEN_SESSIONS`: "More than one citizen has a session open here. Wait until
    only one does."
  - `503`: "The platform can't sign right now. Try again."
  - Any other error: the problem's `detail`.
- `RECYCLED` already: the button is hidden and the screen says "Already recycled".

### API client (`frontend/src/api/endpoints.ts`)

New `getDpp`, `listDppEvents`, `createDeposit` (typed from `schema.d.ts`) and `identifyProduct`.
`identifyProduct` posts `FormData` and its response type is local, because it isn't in PT2's
contract. `request` already skips the JSON content type for `FormData`.

### Mock mode

`mock/examples.yaml` gets examples for `getDpp` (from `pt2-dpp-api/examples/dpp-example.vc.json`)
and `listDppEvents`, so the page works with `npm run dev`. `/v1/ml/identify` is not in the
contract, so Prism can't serve it. In mock mode the Vite proxy answers it with the demo `dppId`
and a fixed classification, the same way the proxy already rewrites `expiresAt`.

## Testing

- **Bridge:**
  - `/v1/ml/identify` is forwarded to ML with the body and headers unchanged;
  - it answers `503` without `ML_API_URL`;
  - other `/v1/ml/*` paths answer `404`;
  - `ML_API_URL` is validated the same way as `PT2_API_URL`.
- **Frontend unit tests:**
  - the `decoded` → rows flattening for "All data";
  - the labels for `wasteStream`, status and units;
  - the outcome texts on the close screen (accepted, rejected, each 409 code);
  - the image resize maths.
- **End to end with `./deploy.sh`:**
  - Create a DPP as Hacendado with the examples, then open `/dpp/{id}` without logging in.
  - Run the close flow as a recycling point user (inserted locally, see Constraints) with a fake
    ML: a tiny HTTP server in the scratchpad that answers the agreed JSON, with `ML_API_URL`
    pointing at it.
  - The citizen opens a session first. The DPP must end `RECYCLED`, and the deposit must appear
    in the citizen's history.

## Left to the builder

- Component split, icons and exact Tailwind classes, following the existing pages.
- Exact label texts, within the meanings above.
