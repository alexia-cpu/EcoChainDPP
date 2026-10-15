#!/usr/bin/env bash
# Levanta el mock de la API de EcoChain (Prism) en local.
#   API REST          → http://localhost:4010   (rutas sin /v1: p. ej. GET /dpp/{id})
#   Identity Resolver → http://localhost:4011
# Requisitos: Node.js 18+ (npx). No hace falta instalar nada más.
# Uso: ./mock/run-mock.sh            (Ctrl+C para parar)
#      HOST=0.0.0.0 ./mock/run-mock.sh   para que otros ordenadores de la red puedan acceder
set -euo pipefail
cd "$(dirname "$0")/.."
HOST="${HOST:-127.0.0.1}"
PRISM="npx --yes @stoplight/prism-cli@5"

$PRISM mock dist/openapi.bundled.yaml   -h "$HOST" -p 4010 &
API_PID=$!
$PRISM mock dist/resolver.openapi.yaml -h "$HOST" -p 4011 &
RES_PID=$!
trap 'kill $API_PID $RES_PID 2>/dev/null' EXIT INT TERM
echo "Mock API en http://$HOST:4010  ·  Resolver en http://$HOST:4011  (Ctrl+C para parar)"
wait
