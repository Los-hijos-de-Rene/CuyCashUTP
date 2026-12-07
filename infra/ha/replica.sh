#!/bin/sh
# Réplica en caliente: copia base del primario y queda leyendo su WAL.
set -e
if [ ! -s "$PGDATA/PG_VERSION" ]; then
  until pg_isready -q -h pg-primario -U cuycash; do sleep 1; done
  pg_basebackup -h pg-primario -U cuycash -D "$PGDATA" -R -X stream -c fast
  chmod 700 "$PGDATA"
fi
exec postgres -c hot_standby=on -c listen_addresses='*'
