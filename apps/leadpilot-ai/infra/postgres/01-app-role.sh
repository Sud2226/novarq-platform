#!/bin/sh
# Create the application role as a NON-superuser that owns the database, so that
# Postgres Row-Level Security (FORCE ROW LEVEL SECURITY) applies to it.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<SQL
CREATE ROLE ${APP_DB_USER} LOGIN PASSWORD '${APP_DB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE DATABASE ${APP_DB_NAME} OWNER ${APP_DB_USER};
SQL
