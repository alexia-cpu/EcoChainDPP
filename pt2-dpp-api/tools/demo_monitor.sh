#!/usr/bin/env bash
# Monitor de la demo en VM2: lo que pasa en EcoChain, en directo y en lenguaje normal.
# Abre un tmux con 3 paneles:
#   arriba         Actividad: una línea por cosa que pasa (DPP creado, enviado, recibido, vendido,
#                  depósito rechazado y por qué, reciclado y ECO ganados) y su estado en la blockchain.
#   abajo izq.     Blockchain: pasos confirmados / pendientes / con error y el último confirmado.
#   abajo der.     API: cada petición que llega (método, ruta y código HTTP), sin los healthchecks.
# Solo se ve lo que pasa DESPUÉS de abrir el monitor (lo anterior está en la web, /history).
# Solo lee: no modifica la BD ni los contenedores, y no lleva contraseñas.
#
# Uso (en VM2):   bash demo_monitor.sh                  abre el tmux "demo"
#                 bash demo_monitor.sh feed|chain|api   un panel suelto, sin tmux
# Salir: Ctrl-b d (lo deja en segundo plano; se vuelve con "tmux attach -t demo")
#        o "tmux kill-session -t demo".
# Habla directamente con los contenedores (podman o, si no hay, docker): no necesita el compose ni
# .env.production. Los busca solos por el nombre (*_db_1 / *-db-1 y *_api_1 / *-api-1).
# Variables: DB_CONTAINER y API_CONTAINER (si la detección falla; en VM2: ecochain_db_1 y
#            ecochain_api_1), ENGINE (podman o docker), REFRESH (segundos, por defecto 2).
set -euo pipefail

REFRESH="${REFRESH:-2}"
SELF="$(readlink -f "$0")"
VERDE=$'\033[32m'; ROJO=$'\033[31m'; AMARILLO=$'\033[33m'; GRIS=$'\033[90m'; NEGRITA=$'\033[1m'; FIN=$'\033[0m'

ENGINE="${ENGINE:-$(command -v podman >/dev/null && echo podman || echo docker)}"
contenedor() { "$ENGINE" ps --format '{{.Names}}' | grep -E "[_-]$1[_-]1\$" | head -1 || true; }
DB_CONTAINER="${DB_CONTAINER:-$(contenedor db)}"
API_CONTAINER="${API_CONTAINER:-$(contenedor api)}"

# Consulta con el usuario y la BD del propio contenedor; salida sin cabeceras, campos separados por "|".
sql() {
  "$ENGINE" exec "$DB_CONTAINER" sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -X -q -At -v ON_ERROR_STOP=1 -c "$1"' sh "$1"
}

# Repinta el panel cada REFRESH segundos sin parpadeo. Si la BD no responde, lo dice y reintenta.
loop() {
  printf '\033[2J'
  while true; do
    out="$("$@" 2>&1)" || out="${ROJO}No se puede leer la base de datos (se reintenta):${FIN}
$out"
    printf '\033[H%s\033[J' "$(sed 's/$/\x1b[K/' <<<"$out")"
    sleep "$REFRESH"
  done
}

# ---------- Panel de actividad ----------
# SINCE: instante (de la BD) en que se abrió el monitor; solo se muestra lo posterior.
feed_sql() {
  cat <<SQL
WITH cur AS (
  SELECT dpp_id, document->'credentialSubject'->>'name' AS nombre
  FROM dpp_credentials WHERE superseded_at IS NULL
), f AS (
  -- DPP nuevos (o versiones nuevas) firmados por el fabricante
  SELECT c.created_at AS ts, 'DPP' AS tipo, c.dpp_id, e.name AS quien,
         CASE WHEN c.version = 1 THEN 'DPP firmado y registrado' ELSE 'nueva versión del DPP (v' || c.version || ')' END AS detalle,
         j.status::text AS cad, coalesce(c.anchor_tx_hash, j.tx_hash) AS tx
  FROM dpp_credentials c JOIN dpps d USING (dpp_id) JOIN entities e ON e.entity_id = d.manufacturer_id
  LEFT JOIN chain_jobs j ON j.kind = 'ANCHOR' AND j.dpp_id = c.dpp_id AND j.credential_version = c.version
  WHERE c.created_at > '$SINCE'::timestamptz
  UNION ALL
  -- Eventos de la cadena de suministro (el RECYCLED sale con su depósito)
  SELECT l.recorded_at, l.type::text, l.dpp_id, e.name,
         'ahora: ' || CASE l.new_status WHEN 'IN_TRANSIT' THEN 'en tránsito' WHEN 'IN_STORE' THEN 'en la tienda'
                                        WHEN 'SOLD' THEN 'vendido' WHEN 'REUSED' THEN 'reutilizado'
                                        ELSE l.new_status::text END,
         j.status::text, coalesce(l.tx_hash, j.tx_hash)
  FROM lifecycle_events l JOIN entities e ON e.entity_id = l.actor_entity_id
  LEFT JOIN chain_jobs j ON j.kind = 'ANCHOR' AND j.event_id = l.event_id
  WHERE l.recorded_at > '$SINCE'::timestamptz AND l.type <> 'RECYCLED'
  UNION ALL
  -- Depósitos en el punto limpio
  SELECT dep.created_at, dep.result::text, dep.dpp_id, u.display_name,
         'ML: ' || CASE dep.ml_type WHEN 'plastic' THEN 'plástico' WHEN 'glass' THEN 'vidrio' WHEN 'cardboard' THEN 'cartón'
                                    WHEN 'battery' THEN 'pila' WHEN 'clothes' THEN 'ropa' ELSE dep.ml_type END
           || ' ' || round(dep.ml_confidence * 100) || ' %'
           || CASE WHEN dep.result = 'ACCEPTED'
                   THEN ' = lo que dice el DPP  →  +' || dep.reward_amount || ' ECO'
                   ELSE '  →  ' || (SELECT string_agg(CASE r
                          WHEN 'LOW_CONFIDENCE' THEN 'el ML no está seguro'
                          WHEN 'TYPE_MISMATCH' THEN 'no es el material de su DPP'
                          WHEN 'DPP_NOT_FOUND' THEN 'el QR no es de ningún DPP'
                          WHEN 'ALREADY_RECYCLED' THEN 'ya estaba reciclado'
                          WHEN 'CREDENTIAL_INVALID' THEN 'la firma del DPP no es válida'
                          WHEN 'MANUFACTURER_INACTIVE' THEN 'el fabricante está dado de baja'
                          WHEN 'NOT_RECYCLABLE' THEN 'no se puede reciclar en su estado'
                          ELSE r END, ', ') FROM unnest(dep.reasons) AS r) END,
         j.status::text, coalesce(dep.reward_tx_hash, j.tx_hash)
  FROM deposits dep JOIN users u ON u.user_id = dep.citizen_id
  LEFT JOIN chain_jobs j ON j.kind = 'RECORD_RECYCLING' AND j.deposit_id = dep.deposit_id
  WHERE dep.created_at > '$SINCE'::timestamptz
)
SELECT tipo,
       to_char(ts AT TIME ZONE 'Europe/Madrid', 'HH24:MI:SS') || '  ' ||
       CASE tipo WHEN 'DPP' THEN '🏭 DPP CREADO ' WHEN 'SHIPPED' THEN '🚚 ENVIADO    '
                 WHEN 'RECEIVED' THEN '🏪 RECIBIDO   ' WHEN 'SOLD' THEN '🛒 VENDIDO    '
                 WHEN 'REUSED' THEN '🔁 REUTILIZADO' WHEN 'ACCEPTED' THEN '✅ RECICLADO  '
                 ELSE '❌ RECHAZADO  ' END || '  ' ||
       rpad(coalesce(rtrim(left(cur.nombre, 32)) || ' …' || right(f.dpp_id::text, 4), 'envase desconocido'), 38) || ' ' ||
       rpad(left(quien, 20), 20) || ' ' ||
       CASE cad WHEN 'CONFIRMED' THEN rpad('⛓ ✔ ' || left(tx, 8) || '…', 14)
                WHEN 'PENDING' THEN '⛓ ⏳ pendiente'
                WHEN 'FAILED' THEN rpad('⛓ ✖ error', 14)
                ELSE rpad('', 14) END || ' ' || detalle
FROM (SELECT * FROM f ORDER BY ts DESC LIMIT 30) f LEFT JOIN cur USING (dpp_id)
ORDER BY ts
SQL
}

panel_feed() {
  echo "${NEGRITA}EcoChain DPP · actividad en directo${FIN}   (desde las $SINCE_HORA · ahora $(date +%H:%M:%S))"
  echo "${GRIS}⛓ = blockchain:  ⏳ pendiente de confirmar   ✔ confirmada (hash de la transacción)   ✖ error${FIN}"
  echo
  local filas
  filas="$(sql "$(feed_sql)")"
  if [ -z "$filas" ]; then
    echo "  ${AMARILLO}Esperando actividad…${FIN}"
    echo "  Registra un DPP, cambia el estado de un envase o recicla uno desde la web y aparecerá aquí."
    return
  fi
  while IFS='|' read -r tipo linea; do
    case "$tipo" in
      ACCEPTED) echo "${VERDE}${linea}${FIN}" ;;
      REJECTED) echo "${ROJO}${linea}${FIN}" ;;
      *)        echo "$linea" ;;
    esac
  done <<<"$filas"
}

# ---------- Panel de la blockchain ----------
panel_chain() {
  local r
  r="$(sql "SELECT count(*) FILTER (WHERE status = 'CONFIRMED'), count(*) FILTER (WHERE status = 'PENDING'),
                   count(*) FILTER (WHERE status = 'FAILED'),
                   count(*) FILTER (WHERE status = 'PENDING' AND created_at < now() - interval '30 seconds'),
                   coalesce(max(attempts) FILTER (WHERE status = 'PENDING'), 0)
            FROM chain_jobs WHERE created_at > '$SINCE'::timestamptz")"
  IFS='|' read -r ok pend err viejos intentos <<<"$r"
  echo "${NEGRITA}⛓  Blockchain${FIN}  (desde las $SINCE_HORA)"
  echo
  echo "  ${VERDE}✔ $ok confirmadas${FIN}    ${AMARILLO}⏳ $pend pendientes${FIN}    ${ROJO}✖ $err con error${FIN}"
  echo
  local ult
  ult="$(sql "SELECT to_char(j.updated_at AT TIME ZONE 'Europe/Madrid', 'HH24:MI:SS') || '  ' ||
                     CASE WHEN j.kind = 'RECORD_RECYCLING' THEN 'recompensa' ELSE coalesce(lower(j.step_type), lower(j.kind::text)) END ||
                     coalesce(' …' || right(j.dpp_id::text, 4), '') || '  ' || left(j.tx_hash, 18) || '…'
              FROM chain_jobs j WHERE j.status = 'CONFIRMED' AND j.updated_at > '$SINCE'::timestamptz
              ORDER BY j.updated_at DESC LIMIT 1")"
  echo "  Última confirmada: ${ult:-—}"
  local eco
  eco="$(sql "SELECT coalesce(sum(reward_amount), 0) FROM deposits
              WHERE result = 'ACCEPTED' AND created_at > '$SINCE'::timestamptz")"
  echo "  🪙 ECO repartidos: $eco"
  echo
  if [ "$viejos" -gt 0 ]; then
    echo "  ${AMARILLO}⚠ $viejos paso(s) llevan más de 30 s pendientes$([ "$intentos" -gt 0 ] && echo " (reintento $intentos)"):${FIN}"
    echo "  ${AMARILLO}  ¿está la API conectada a la red Besu?${FIN}"
    local error
    error="$(sql "SELECT left(last_error, 70) FROM chain_jobs WHERE status IN ('PENDING','FAILED')
                  AND last_error IS NOT NULL ORDER BY updated_at DESC LIMIT 1")"
    if [ -n "$error" ]; then echo "  ${GRIS}último error: $error${FIN}"; fi
  fi
}

# ---------- Panel de la API ----------
# Solo peticiones nuevas, sin healthchecks; los UUID se acortan para que quepa la línea.
panel_api() {
  echo "${NEGRITA}API${FIN}  (cada petición que llega; 2xx bien, 4xx rechazada, 5xx fallo)"
  echo
  "$ENGINE" logs -f --tail 0 "$API_CONTAINER" 2>&1 \
    | grep --line-buffered -E '"[A-Z]+ /' \
    | grep --line-buffered -vE 'GET /(v1/)?health(z)? ' \
    | sed -u -E 's/.*"([A-Z]+) ([^ ]+) HTTP[^"]*" ([0-9]{3}).*/\1 \2 \3/; s#/v1/#/#; s/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{8}([0-9a-f]{4})/..\1/g' \
    | while read -r metodo ruta codigo; do
        case "$codigo" in 2*) c="$VERDE" ;; 4*) c="$AMARILLO" ;; *) c="$ROJO" ;; esac
        printf '%(%H:%M:%S)T  %-6s %-38s %s%s%s\n' -1 "$metodo" "$ruta" "$c" "$codigo" "$FIN"
      done
}

desde_ahora() {
  SINCE="${SINCE:-$(sql "SELECT now()")}"
  SINCE_HORA="$(sql "SELECT to_char('$SINCE'::timestamptz AT TIME ZONE 'Europe/Madrid', 'HH24:MI:SS')")"
}

case "${1:-tmux}" in
  feed)  SINCE="${2:-}"; desde_ahora; loop panel_feed ;;
  chain) SINCE="${2:-}"; desde_ahora; loop panel_chain ;;
  api)   panel_api ;;
  tmux)
    command -v tmux >/dev/null || { echo "Falta tmux: sudo apt install tmux" >&2; exit 1; }
    if [ -z "$DB_CONTAINER" ] || [ -z "$API_CONTAINER" ]; then
      echo "No encuentro los contenedores de la BD y la API con $ENGINE (usa DB_CONTAINER=... API_CONTAINER=...)" >&2
      "$ENGINE" ps --format '{{.Names}}' >&2; exit 1
    fi
    # Se pasan a los paneles para que todos miren los mismos contenedores.
    export ENGINE DB_CONTAINER API_CONTAINER
    SINCE="$(sql "SELECT now()")" || { echo "No puedo leer la base de datos: ¿está levantado el servicio db?" >&2; exit 1; }
    tmux kill-session -t demo 2>/dev/null || true
    # Arriba la actividad (60 %); abajo la blockchain y la API.
    tmux new-session -d -s demo -n demo "bash '$SELF' feed '$SINCE'"
    tmux split-window -t demo:0.0 -v -l 40% "bash '$SELF' chain '$SINCE'"
    tmux split-window -t demo:0.1 -h -l 55% "bash '$SELF' api"
    tmux select-pane -t demo:0.0
    tmux attach -t demo
    ;;
  *) echo "Uso: $0 [tmux|feed|chain|api]" >&2; exit 1 ;;
esac
