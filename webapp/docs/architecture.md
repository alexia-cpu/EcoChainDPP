# EcoChainDPP Architecture

This repo is the **citizen web app (PT4)**. It talks only to the **EcoChain DPP API (PT2)**,
whose contract is `api/openapi.yaml`. Until that API is deployed, the app runs against a Prism
mock built from the same contract.

```mermaid
flowchart LR
  subgraph App["Citizen web app (PT4, this repo)"]
    UI["React SPA<br/>Vite · TypeScript · Tailwind"]
    CAM["Phone or laptop camera<br/>reads the point QR"]
  end

  subgraph Point["Recycling point"]
    PQR["Point QR code"]
    PT1["Vision node (PT1)<br/>reads item QR + classifies material"]
  end

  PRISM["Prism mock (today)<br/>contract + demo examples"]
  API["EcoChain DPP API /v1 (PT2 contract)<br/>Go backend in backend/"]
  DB["User database<br/>(PostgreSQL, not deployed yet)"]
  VER["Credential verification (PT6)"]
  CHAIN["Blockchain (PT5)<br/>DPP anchors · ECO rewards"]
  ENT["Manufacturers · logistics · retailers<br/>sign DPPs and events (did:web)"]
  RES["Identity Resolver<br/>product QR → passport"]
  OSM["OpenStreetMap tiles"]
  PTS["Recycling-point directory<br/>(no endpoint yet, mock data)"]

  CAM --> PQR
  CAM --> UI
  UI -->|"/v1 via Vite proxy (today)"| PRISM
  UI -.->|"/v1 (when deployed)"| API
  UI --> OSM
  UI -.-> PTS
  PT1 -->|"POST /recycling/deposits"| API
  ENT -->|"POST /dpp, /dpp/{id}/events"| API
  API --> VER
  API --> DB
  API -->|"anchor digests, pay rewards"| CHAIN
  RES --> API

  classDef ours fill:#d1fae5,stroke:#047857,color:#064e3b
  classDef mock stroke-dasharray: 6 4
  class UI,CAM ours
  class PRISM,PTS,DB mock
```

## Go backend

`backend/` implements 16 operations of the contract: the 9 the app uses and the 7 DPP operations.
The database, the blockchain (PT5) and the verifier (PT6) are behind Go interfaces. Until they
exist, the server answers with zero values. Calls to PT5 for anchoring run in background
goroutines. Details are in [`backend/README.md`](../backend/README.md).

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
  coordinates. The app uses local mock data until one exists.
- **Point QR format:** the app accepts any QR text that contains the point's UUID.
- **Token decimals:** the app assumes 18.
- **Account changes:** there are no endpoints to change email or password, or to log out
  (revoke the refresh token).
- **Spec fix for PT2:** in `LifecycleEvent.actorEntityId`, the unquoted description contains a
  comma, so YAML splits it into a bogus property. Redocly reports it as an error at line 934.
  Quoting the description fixes it.
