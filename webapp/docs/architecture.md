# EcoChainDPP Architecture

`webapp/` is the **citizen web app (PT4)**. The app talks only to the Go **bridge** in
`webapp/backend`. The bridge forwards to the **EcoChain DPP API** in `pt2-dpp-api/`, whose
contract is `pt2-dpp-api/api/openapi.yaml`. For demos without PT2 running, the app can use a
Prism mock built from the same contract.

```mermaid
flowchart LR
  subgraph App["Citizen web app (webapp/)"]
    UI["React SPA<br/>Vite · TypeScript · Tailwind"]
    CAM["Phone or laptop camera<br/>reads the point QR"]
  end

  subgraph Point["Recycling point"]
    PQR["Point QR code"]
    PT1["Vision node (PT1)<br/>reads item QR + classifies material"]
  end

  PRISM["Prism mock (today)<br/>contract + demo examples"]
  BR["Go bridge /v1<br/>webapp/backend"]
  API["EcoChain DPP API /v1<br/>pt2-dpp-api (FastAPI + PostgreSQL)"]
  ML["ML module<br/>(later)"]
  VER["Credential verification (PT6)"]
  CHAIN["Blockchain (PT5)<br/>DPP anchors · ECO rewards"]
  ENT["Manufacturers · logistics · retailers<br/>sign DPPs and events (did:web)"]
  RES["Identity Resolver<br/>product QR → passport"]
  OSM["OpenStreetMap tiles"]
  PTS["Recycling-point directory<br/>(no endpoint yet, static list<br/>from Open Data BCN)"]

  CAM --> PQR
  CAM --> UI
  UI -.->|"/v1, npm run dev (mock)"| PRISM
  UI -->|"/v1, npm run dev:api"| BR
  BR -->|"auth · users · entities · dpp"| API
  BR -.-> ML
  UI --> OSM
  UI -.-> PTS
  PT1 -->|"POST /recycling/deposits"| API
  ENT -->|"POST /dpp, /dpp/{id}/events"| API
  API --> VER
  API -->|"anchor digests, pay rewards"| CHAIN
  RES --> API

  classDef ours fill:#d1fae5,stroke:#047857,color:#064e3b
  classDef mock stroke-dasharray: 6 4
  class UI,CAM,BR ours
  class PRISM,PTS,ML mock
```

## Go bridge

`webapp/backend` forwards the operations `pt2-dpp-api` implements (auth, users, entities,
platform, DPPs) unchanged, including the user's token. It answers itself the ones PT2 doesn't
have yet: deposit history and recycling sessions. If PT2 is down, it answers 503. See
[`backend/README.md`](../backend/README.md).

## The recycling flow

1. The citizen opens **Start recycling** and scans the recycling point's QR. The app calls
   `POST /recycling/sessions { pointId }` and gets a session that lasts a few minutes.
2. The citizen drops items into the machine. The point's vision node (PT1) reads each item's
   product QR, classifies its material, and calls `POST /recycling/deposits`.
3. The API checks the item against its digital product passport: it must exist, verify, not be
   already recycled, and its material must match. Accepted items become `RECYCLED`, and PT5 pays
   the reward on chain (`reward.status` goes from `PENDING` to `CONFIRMED`).
4. The app shows the result in **History** (`GET /users/me/deposits`). The balance comes from
   `GET /users/me` (`tokenBalance`).

## What the app uses from the contract

| Screen | Endpoints |
|---|---|
| Login / register | `POST /auth/login`, `POST /auth/register`, `POST /auth/refresh` |
| Top bar, wallet, profile | `GET /users/me`, `PATCH /users/me` |
| Scan | `POST /recycling/sessions`, `DELETE /recycling/sessions/{id}`, `GET /entities/{id}` |
| History, dashboard | `GET /users/me/deposits` |

## Open points with other teams

- **Recycling-point directory:** the map needs an endpoint that lists recycling points with
  coordinates. Until one exists, the app uses a static list of Barcelona's Punts Verds de Zona
  taken from the Ajuntament's open data (CC BY 4.0).
- **Point QR format:** the app accepts any QR text that contains the point's UUID.
- **Token decimals:** the app assumes 18.
- **Account changes:** there are no endpoints to change email or password, or to log out
  (revoke the refresh token).
- **Spec fix for PT2:** in `LifecycleEvent.actorEntityId`, the unquoted description contains a
  comma, so YAML splits it into a bogus property. Redocly reports it as an error at line 934.
  Quoting the description fixes it.
