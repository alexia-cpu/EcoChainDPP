# Webapp bridge (Go)

The citizen web app talks only to this server. It sits between the app and
[`pt2-dpp-api`](../../pt2-dpp-api/backend) and serves `/v1` on port 8080:

- **Forwarded to PT2, unchanged:** `/v1/auth/*`, `GET`/`PATCH /v1/users/me`, `/v1/entities*`,
  `/v1/platform/*`, `/v1/dpp*`. The method, path, query, headers (including the user's
  `Authorization`), body, status and response pass through as they are. Login, roles and
  validation are PT2's.
- **Answered here, because PT2 doesn't have them yet:**
  - `GET /v1/users/me/deposits` returns an empty page.
  - `POST /v1/recycling/sessions` hands out a 5-minute session, which isn't stored anywhere.
  - `DELETE /v1/recycling/sessions/{id}` returns 204.
- **PT2 not reachable:** `503` `application/problem+json`.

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

## Known issue: PT2's login limit

PT2 limits logins to 5 per minute per IP address. Behind the bridge, every request reaches PT2
from the bridge's address, so that limit applies to all citizens together: the 6th login in a
minute from anyone gets `429`. The bridge sends the citizen's address in `X-Forwarded-For`, but
PT2 only uses it if uvicorn trusts the bridge (`--forwarded-allow-ips`). PT2's README already
lists that as pending. Raise it with PT2; don't change their code from here.

## Changing what goes where

The route table is `routes()` in `internal/api/server.go`.

- **When PT2 implements an operation,** for example recycling sessions, move its pattern from
  the local list to `pt2Routes`, then delete the local handler.
- **To add the ML module:**
  1. Add its URL to `internal/config`.
  2. Create a proxy for it with `newProxy`, as for PT2.
  3. Give it its own list of routes in `routes()`.

  If the bridge has to combine answers from PT2 and ML, write a handler for that route instead.

```
cmd/server/        main: config → bridge → HTTP server
internal/api/      route table, PT2 proxy, local handlers (deposits, recycling sessions)
internal/config/   environment variables
internal/model/    JSON shapes of the operations answered here
```
