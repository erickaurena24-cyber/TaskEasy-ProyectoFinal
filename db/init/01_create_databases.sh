#!/bin/bash
# ============================================================
# TaskEasy - inicializacion de PostgreSQL.
# La imagen oficial ya crea POSTGRES_DB; aqui se crean las
# bases restantes (una por microservicio) de forma idempotente.
# Se ejecuta una sola vez, al inicializar el volumen de datos.
# ============================================================
set -euo pipefail

DATABASES=(
    "${POSTGRES_DB_USUARIOS:-taskeasy_usuarios}"
    "${POSTGRES_DB_TAREAS:-taskeasy_tareas}"
    "${POSTGRES_DB_ORGANIZACION:-taskeasy_organizacion}"
    "${POSTGRES_DB_IA:-taskeasy_ia}"
)

for dbname in "${DATABASES[@]}"; do
    echo ">> TaskEasy: asegurando base de datos '${dbname}'"
    psql -v ON_ERROR_STOP=1 -v dbname="${dbname}" \
        --username "${POSTGRES_USER}" --dbname "${POSTGRES_DB}" <<-'EOSQL'
        SELECT format('CREATE DATABASE %I OWNER %I', :'dbname', current_user)
        WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'dbname')\gexec
EOSQL
done

echo ">> TaskEasy: bases de datos listas."
