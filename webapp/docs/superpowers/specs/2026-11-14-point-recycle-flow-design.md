# Recycling point: scan the item's QR and register it: design

Date: 2026-11-14. Status: approved in chat. Branch: `cristian` of the EcoChainDPP repo.
Supersedes the recycling-point part of `2026-11-13-identify-and-dpp-page-design.md`.

## Intent

PT2 (Gabriel) and the user agreed on the flow on 2026-11-14:
1. The citizen opens a session at the point (`/scan`, the point's QR).
2. The point's app reads the **item's QR** and classifies the item **in the browser**, using the
   ML teammate's model (Jordi, PT1). This uses the same camera frame.
3. The point's app makes **the only** `POST /recycling/deposits`. It sends `productId` = the QR
   text **exactly as read**, plus the classification, with its own token.
4. PT2 compares and answers `ACCEPTED` or `REJECTED`, with the `dppId`.

"The point's app" is our webapp, signed in as a `RECYCLING_POINT` account. The token never leaves
the webapp, and there is no separate ML service on this path.

Today the point's path asks the server route `/v1/ml/identify` for a `dppId`. That is wrong: the
id must come from the QR, never from ML.

## Goals

- In `/identify`, a `RECYCLING_POINT` user scans the item's QR live. When a QR is read, its frame
  goes to **one empty, marked spot** where Jordi's `classify(frame)` will plug in.
- A confirmation screen, `/recycle`, shows the QR that was read and the detected material, with
  **Mark as recycled**. It registers the deposit with the QR text as `productId`, and then shows
  the result and the DPP from the `dppId` in PT2's answer.

## Non-goals

- **The classifier.** No mock and no implementation: the user decided to leave it to Jordi. Until
  it exists, the point can read QRs but cannot register deposits.
- **The citizen's "Identify a product".** It stays as it is (photo → `/v1/ml/identify` →
  `/dpp/:id`) until there's a public URL and the team decides. So the bridge's `/v1/ml/identify`
  route stays too.
- `/scan`, the bridge, PT2.

## Anti-goals

- No second call to `POST /recycling/deposits` from Jordi's code. PT2 would answer
  `ALREADY_RECYCLED`.
- `productId` is never rebuilt or parsed. It is the QR text as read.
- No `dppId` taken from ML output.

## Design

- **The classifier spot:** `src/features/identify/classifier.ts` exports
  `classify: ((frame: ImageData) => Promise<Classification>) | null`, set to `null`. A comment
  there tells Jordi how to plug his module in: it must return `{ materialCategory, confidence,
  modelVersion }` and must not call the API. Nothing else in the app knows where the classifier
  comes from.
- **`/identify` for a point:** the camera and `useQrScanner`, as in `/scan`. On a QR:
  - with `classify === null`: "Product recognition isn't available yet." The QR that was read is
    shown, and nothing is registered.
  - otherwise: `classify(frame)`, then navigate to `/recycle` with the router state
    `{ productId: qrText, classification, idempotencyKey: crypto.randomUUID() }`.
  - A failing `classify` shows its error, and scanning goes on.
  - The same QR is ignored until another one is in view, like `/scan`.
- **`/recycle`** replaces `/dpp/:dppId/close` (remove the route and `ClosePage`). It is signed-in
  and `RECYCLING_POINT` only; other users are sent to `/`.
  - Without router state: "Scan the item again", with a link to `/identify`.
  - The summary shows the QR text, the detected material and confidence, and the model.
  - **Mark as recycled** sends `createDeposit({ productId, classification }, idempotencyKey)`.
    `closeOutcome` turns the answer into the result text, as today.
  - If the answer has a `dppId`, `getDpp(dppId)` loads it and `DppHeader` shows it. A failure
    there only hides the header.
  - After `REJECTED`: "Scan the item again". After a 409 or a 503: the button stays, to retry.
    After `ACCEPTED`: "Scan another item".
- **The citizen's `/identify`:** unchanged.

## Testing

- **`/recycle`:**
  - sends the QR text unchanged as `productId`, with the classification and the state's key;
  - shows the DPP from the answer's `dppId`;
  - without state, shows "Scan the item again" and doesn't call the API;
  - after a rejection, offers to scan again;
  - after a 409, keeps the button;
  - redirects users who aren't a recycling point.
- **The point's `/identify`:**
  - with `classify` null, a QR shows "not available" and doesn't navigate;
  - with a fake `classify` (mocked module), a QR navigates to `/recycle` with the QR text, its
    classification and a key.
- **Against PT2:** the deposit with PuntVerd, sending the QR text, as on 2026-11-14.
