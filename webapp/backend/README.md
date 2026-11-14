# Webapp bridge (Go)

The citizen web app talks only to this server. It sits between the app and
[`pt2-dpp-api`](../../pt2-dpp-api/backend) and serves `/v1` on port 8080:

- **Forwarded to PT2, unchanged:** `/v1/auth/*`, `GET`/`PATCH /v1/users/me`,
  `GET /v1/users/me/deposits`, `/v1/entities*`, `/v1/platform/*`, `/v1/dpp*` and
  `/v1/recycling/*`. The method, path, query, headers (including the user's `Authorization`),
  body, status and response pass through as they are. Login, roles and validation are PT2's.
- **Forwarded to ML (PT1), unchanged:** `POST /v1/ml/identify`, the photo of a product
  (multipart, field `image`). ML answers `{ "dppId", "classification": { "materialCategory",
  "confidence", "modelVersion" } }` or a problem. The user's `Authorization` is **not** sent to ML.
  Without `ML_API_URL` the bridge answers `503` "ML not available". Only the citizens' photo path
  (on hold) uses it: the recycling point classifies in the browser, so its deposits don't go
  through here.
- **PT2 not reachable:** `503` `application/problem+json`.
- **Anything else:** `404`.

## Run

Requires Go 1.26+, and PT2 running (see the [webapp README](../README.md)).

```bash
go run ./cmd/server     # http://localhost:8080/v1
go test ./...
```

| Variable | Default | |
|---|---|---|
| `PORT` | `8080` | |
| `PT2_API_URL` | `http://localhost:8000` | pt2-dpp-api: scheme and host only, without `/v1` |
| `UPSTREAM_TIMEOUT` | `5s` | How long to wait for PT2 to start answering |
| `ML_API_URL` | (unset) | ML service: scheme and host only. Unset: `/v1/ml/identify` answers 503 |
| `ML_TIMEOUT` | `15s` | How long to wait for ML to start answering |

## PT2's login limit and `FORWARDED_ALLOW_IPS`

PT2 limits logins to 5 per minute per IP address. Behind the bridge, every request reaches PT2
from the bridge's address. The bridge sends the citizen's address in `X-Forwarded-For`, and PT2
uses it only if uvicorn trusts the bridge: set `FORWARDED_ALLOW_IPS` on PT2's API to the
bridge's network. `../pt2-api.override.yml` sets it to `172.16.0.0/12` (Docker's networks).
Without it, the limit applies to all citizens together: the 6th login in a minute from anyone
gets `429`.

## Changing what goes where

The route table is `routes()` in `internal/api/server.go`.

- **When the app needs another PT2 operation,** add its pattern to `pt2Routes`.
- **ML** has its own upstream (`ML_API_URL`) and route in `routes()`. Add more ML routes there.
  If the bridge has to combine answers from PT2 and ML, write a handler for that route instead.

```
cmd/server/        main: config → bridge → HTTP server
internal/api/      route table, PT2 proxy
internal/config/   environment variables
```
