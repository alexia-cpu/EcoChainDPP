#!/usr/bin/env bash
# Runs the whole citizen web app locally with Docker: PT2 (database + API), the Go bridge and
# the web app on http://localhost:8081. A demo citizen is created: demo@upc.edu / demo.
#
#   ./deploy.sh          build and start everything, wait until it answers
#   ./deploy.sh down     stop and remove the containers (PT2's database is not kept)
#   ./deploy.sh logs     follow the logs (optionally of one service: db, api, bridge, web)
#   ./deploy.sh status   list the containers
set -euo pipefail

cd "$(dirname "$0")"
compose() { docker compose -f docker-compose.yml "$@"; }

# wait_for NAME URL: polls URL until it answers 2xx, for up to two minutes.
wait_for() {
  printf 'Waiting for %s' "$1"
  for _ in $(seq 1 120); do
    if curl -fsS -o /dev/null "$2" 2>/dev/null; then
      echo ' ok'
      return
    fi
    printf '.'
    sleep 1
  done
  echo
  echo "$1 did not come up. Look at: ./deploy.sh logs" >&2
  exit 1
}

# seed_demo_user: creates the demo citizen in PT2's database if it isn't there. It is written
# directly (with PT2's own argon2id hasher) because registration requires 10+ characters.
DEMO_EMAIL=demo@upc.edu
DEMO_PASSWORD=demo
seed_demo_user() {
  local hash
  hash=$(compose exec -T api python -c \
    "import sys; from app.security.passwords import hash_password; print(hash_password(sys.argv[1]))" "$DEMO_PASSWORD")
  compose exec -T db psql -q -U ecochain -d ecochain -v ON_ERROR_STOP=1 \
    -v email="$DEMO_EMAIL" -v hash="$hash" >/dev/null <<'SQL'
INSERT INTO users (email, password_hash, display_name, account_type)
VALUES (:'email', :'hash', 'Demo', 'CITIZEN')
ON CONFLICT (email) DO NOTHING;
SQL
  echo "Demo user: $DEMO_EMAIL / $DEMO_PASSWORD"
}

case "${1:-up}" in
  up)
    compose up --build -d
    wait_for 'PT2 API' http://localhost:8000/health
    wait_for 'web app and bridge' http://localhost:8081/v1/healthz
    seed_demo_user
    echo
    echo 'Ready: http://localhost:8081   (stop with: ./deploy.sh down)'
    ;;
  down) compose down ;;
  logs) compose logs -f "${@:2}" ;;
  status) compose ps ;;
  *)
    echo "usage: $0 [up|down|logs [service]|status]" >&2
    exit 2
    ;;
esac
