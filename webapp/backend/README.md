# EcoChain DPP API: Go backend

A Go server for the PT2 contract (`../api/openapi.yaml`), serving `/v1` on port 8000. The
frontend's `npm run dev:api` proxies to it.

The other parts of the project (the user database, the blockchain, credential verification) don't
exist yet. The connections to them are ready, and while a part is missing the server answers with
**zero values** instead of failing.

## Run

Requires Go 1.26+.

```bash
cd backend
go run ./cmd/server          # http://localhost:8000/v1
go test ./...                # unit tests
```

Then, in another terminal: `cd frontend && npm run dev:api`.

| Variable | Default | What it connects |
|---|---|---|
| `PORT` | `8000` | |
| `DATABASE_URL` | empty | PostgreSQL user database (tables are created at startup) |
| `BLOCKCHAIN_URL` | empty | Blockchain service (PT5) |
| `VERIFIER_URL` | empty | Credential verification (PT6) |
| `UPSTREAM_TIMEOUT` | `5s` | Timeout for each PT5/PT6 call |

The startup log line shows which ones are connected.

## Operations

| Area | Operations |
|---|---|
| Used by the app | `register`, `login`, `refreshToken`, `getMe`, `updateMe`, `listMyDeposits`, `getEntity`, `openRecyclingSession`, `closeRecyclingSession` |
| DPP | `registerDpp`, `listDpps`, `getDpp`, `addDppVersion`, `listDppVersions`, `getDppVersion`, `verifyDpp` |

Not implemented yet: `createEntity`, `updateEntity`, the DID documents, lifecycle events and
deposits.

## With nothing connected

- **Login:** there is no authentication. Login and refresh accept any credentials and return
  placeholder tokens, and no endpoint checks them. Everyone is the same all-zero user.
- **Profile:** `GET /users/me` returns an empty citizen with `tokenBalance: "0"`. Lists are empty.
- **Lookups:** asking for one specific item (entity, DPP, version) answers 404.
- **Recycling sessions:** these open and close normally, but nothing is stored.
- **DPPs:** a registered DPP is accepted without verification (no PT6) and isn't stored (no
  database). Adding a version answers 404, because there's no DPP to add it to.
- **verifyDpp:** returns `valid: false` with every check `false`.

## Where things are

```
cmd/server/          main: config → connections → HTTP server
internal/api/        one file per contract area (auth, users, entities, recycling, dpp)
internal/store/      Store interface; Null (no database) and Postgres (queries + schema.sql)
internal/chain/      PT5 client
internal/verify/     PT6 client
internal/vcjwt/      reads a VC-JWT (payload, digest); doesn't check signatures
internal/upstream/   ErrUnavailable and the shared HTTP client
```

- **Slow calls run in the background:** after `registerDpp`/`addDppVersion` answers, a
  goroutine asks PT5 to anchor the credential digest and stores the transaction hash.
  `verifyDpp` asks PT6 and PT5 at the same time.
- **PT5/PT6 request formats:** neither team has published an API yet. The assumed format is at
  the top of `internal/chain/chain.go` and `internal/verify/verify.go`. Change it there when
  they publish.
- **Adding auth:** `currentUser` in `internal/api/auth.go` is the only place that decides who
  the caller is. Make it read the bearer token, and make login check the password against the
  database.

Integration tests for PostgreSQL run against a disposable database:

```bash
podman run --rm -d --name ecochain-pg -e POSTGRES_PASSWORD=pg -p 5433:5432 docker.io/library/postgres:17
TEST_DATABASE_URL=postgres://postgres:pg@localhost:5433/postgres go test ./internal/store
podman stop ecochain-pg
```
