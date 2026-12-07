#!/usr/bin/env bash
# Simulacro de alta disponibilidad (HA-1 y HA-2) con carga real de k6.
#
#   t = 0      k6 empieza: 10 personas usando la app durante ~3 min
#   t = 60 s   HA-1: se mata api2 (una de las 3 réplicas de la API)
#   t = 110 s  HA-2: se mata el Postgres primario; el vigilante promueve la réplica
#   fin        se verifica el libro mayor en el nuevo primario y que ningún
#              envío confirmado al cliente (201) se haya perdido (RPO)
#
# Requisitos: Docker con Compose y k6. Resultados en infra/ha/resultados/.
set -euo pipefail
cd "$(dirname "$0")"
RAIZ=$(cd ../.. && pwd)
OUT="$PWD/resultados"
rm -rf "$OUT"; mkdir -p "$OUT"
ms() { python3 -c 'import time; print(int(time.time()*1000))'; }
evento() { echo "$1,$(ms)" >> "$OUT/eventos.csv"; echo "▶ $1"; }

echo "evento,momento_ms" > "$OUT/eventos.csv"
docker compose down -v --remove-orphans >/dev/null 2>&1 || true
docker compose up -d --build --wait
evento "laboratorio_arriba"
docker compose ps --format 'table {{.Service}}\t{{.State}}\t{{.Health}}' | tee "$OUT/servicios-inicio.txt"

# Uso de CPU/memoria/red de cada contenedor cada 2 s, durante todo el simulacro.
( echo "momento,contenedor,cpu,memoria,red"
  while true; do
    docker stats --no-stream --format "$(date -u +%H:%M:%S),{{.Name}},{{.CPUPerc}},{{.MemUsage}},{{.NetIO}}" 2>/dev/null || true
    sleep 2
  done ) > "$OUT/recursos.csv" &
STATS=$!
trap 'kill $STATS 2>/dev/null || true' EXIT

( cd "$RAIZ/perf/k6" && \
  BASE_URL=http://127.0.0.1:8080 K6_PIN=258036 USUARIOS=10 VUS=10 SOSTENIDO=150s SALIDA="$OUT" \
  K6_WEB_DASHBOARD=true K6_WEB_DASHBOARD_EXPORT="$OUT/carga-ha.html" \
  K6_CSV_TIME_FORMAT=unix_milli k6 run -q --out csv="$OUT/k6.csv" carga.js > "$OUT/k6.txt" 2>&1 ) &
K6=$!
evento "k6_inicia"

sleep 60
evento "HA-1_mata_api2"
docker compose kill api2

sleep 50
evento "HA-2_mata_pg_primario"
docker compose kill pg-primario

wait $K6 || true
evento "k6_termina"

docker compose logs --no-color vigilante > "$OUT/vigilante.log"
docker compose logs --no-color lb > "$OUT/nginx.log"
for s in api1 api2 api3; do docker compose logs --no-color "$s" > "$OUT/$s.log"; done
docker compose ps -a --format 'table {{.Service}}\t{{.State}}\t{{.Health}}' | tee "$OUT/servicios-fin.txt"

# Integridad y RPO en el nodo que quedó como primario.
docker compose exec -T pg-replica psql -U cuycash -d cuycash -X -q -f - \
  < "$RAIZ/services/api/scripts/integridad.sql" > "$OUT/integridad.csv"
docker compose exec -T pg-replica psql -U cuycash -d cuycash -tAc \
  "SELECT pg_is_in_recovery(), (SELECT count(*) FROM transfers WHERE motivo = 'k6')" > "$OUT/estado-bd.txt"

python3 analizar.py "$OUT" | tee "$OUT/informe-ha.md"
[ "${CONSERVAR:-0}" = "1" ] || docker compose down -v >/dev/null
