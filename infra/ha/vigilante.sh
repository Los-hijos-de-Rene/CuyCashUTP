#!/bin/sh
# Vigilante de conmutación: si el primario no responde 3 comprobaciones
# seguidas (1 s cada una), promueve la réplica con pg_promote().
#
# Es la parte mínima de lo que hace Patroni. No hace "fencing": si el primario
# viejo volviera, habría dos primarios. Por eso el laboratorio no lo reinicia
# (restart: "no") y el simulacro lo deja caído.
ahora() { date -u +%Y-%m-%dT%H:%M:%S.%3NZ; }
log() { echo "{\"timestamp\":\"$(ahora)\",\"logger\":\"vigilante\",\"message\":\"$1\"}"; }

# Replicación síncrona desde que la réplica está arriba: un COMMIT confirmado
# al cliente ya está en los dos nodos (RPO = 0). A cambio, si la réplica cae,
# las escrituras esperan; es la decisión correcta para dinero.
psql -h pg-primario -U cuycash -d cuycash -tAc \
  "ALTER SYSTEM SET synchronous_standby_names = '*'" >/dev/null
psql -h pg-primario -U cuycash -d cuycash -tAc "SELECT pg_reload_conf()" >/dev/null
sleep 2
modo=$(psql -h pg-primario -U cuycash -d cuycash -tAc "SELECT sync_state FROM pg_stat_replication LIMIT 1")
log "replicacion_${modo:-desconocida}"

log "vigilando pg-primario"
fallos=0
while true; do
  if pg_isready -q -h pg-primario -U cuycash -t 1; then
    fallos=0
  else
    fallos=$((fallos + 1))
    [ "$fallos" -eq 1 ] && log "primario_no_responde"
  fi
  if [ "$fallos" -ge 3 ]; then
    log "promoviendo_replica"
    psql -h pg-replica -U cuycash -d cuycash -tAc "SELECT pg_promote(wait => true)" >/dev/null
    log "replica_promovida"
    exit 0
  fi
  sleep 1
done
