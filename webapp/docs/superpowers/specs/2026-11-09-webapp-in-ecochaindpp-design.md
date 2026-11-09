# Webapp inside EcoChainDPP: design

Date: 2026-11-09. Status: approved in chat. Branch: `cristian` of the EcoChainDPP repo.

## Intent

The citizen web app lived in its own repo with a copy of the PT2 contract and a Go backend that
implemented the contract itself. It is moving into the team repo, next to `pt2-dpp-api/`, which
already implements the API (FastAPI: real auth, entities, DPPs). The Go backend becomes the
**bridge** between the frontend and `pt2-dpp-api`. A machine-learning module will be added to it
later.

## Goals

- `webapp/` at the repo root (no `pt4` in the name), holding `frontend/`, `backend/`, `docs/`,
  `README.md`.
- No contract copy: `webapp/api/`, `webapp/schemas/` and `webapp/redocly.yaml` go away. Everything
  reads `pt2-dpp-api/api/openapi.yaml` (and its `../schemas`).
  - `gen:api`, `lint:api` point there.
  - The Prism mock (contract + `frontend/mock/examples.yaml`) is written to
    `webapp/frontend/mock/openapi.mock.yaml` (gitignored); its relative `$ref`s are rebased so
    they still resolve to `pt2-dpp-api/schemas/`. Nothing is written into `pt2-dpp-api/`.
- Go backend as a bridge, on `:8080` (PT2 uses `:8000`):
  - Operations PT2 implements — `/v1/auth/*`, `GET|PATCH /v1/users/me`, `/v1/entities/*`,
    `/v1/platform/*`, `/v1/dpp*` — are reverse-proxied to `PT2_API_URL` unchanged: method, path,
    query, body, `Authorization` and other headers, status, response headers and body.
  - Operations PT2 does not have yet — `GET /v1/users/me/deposits`,
    `POST /v1/recycling/sessions`, `DELETE /v1/recycling/sessions/{id}` — keep today's zero-value
    answers from the Go backend. Moving one to PT2 later is a one-line change in a single route
    table.
  - PT2 unreachable → `503` `application/problem+json`. No faked logins or data.
  - Anything else under `/v1` → 404 problem (as today).
- `npm run dev:api` targets the bridge (`http://localhost:8080`).
- Docs (`webapp/README.md`, `backend/README.md`, `docs/architecture.md`) describe the new setup:
  start PT2 (its docker compose), then the bridge, then the frontend.

## Non-goals

- The ML module (later). The bridge's route table is where it will plug in, as another upstream.
- Docker images, CI or Kubernetes for the webapp.
- Changing anything in `pt2-dpp-api/`, `pt5-blockchain/`, `ML/`, `.github/` or `k8s/`.
- Pushing to the remote.

## Anti-goals

- The bridge re-implementing or second-guessing PT2 (auth, validation, DPP logic).
- Two sources for the contract.

## Builder's calls (approved)

- Removed from the Go backend: its own store (Null + Postgres), the PT5 and PT6 clients, the VC-JWT
  reader, the DPP/auth/users/entities handlers — PT2 does all of that behind the bridge.
- Commits on `cristian`, in Catalan with a `webapp:` prefix (the repo uses Catalan `PTn:`
  messages), no Claude attribution.
- Config: `PORT` (8080), `PT2_API_URL` (`http://localhost:8000`), `UPSTREAM_TIMEOUT` (5s, the
  response-header timeout towards PT2).
