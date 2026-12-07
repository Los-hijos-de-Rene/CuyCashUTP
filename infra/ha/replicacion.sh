#!/bin/sh
# Primario: aceptar conexiones de replicación desde la red del laboratorio.
set -e
echo "host replication all all scram-sha-256" >> "$PGDATA/pg_hba.conf"
