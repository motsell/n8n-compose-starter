#!/bin/sh
set -eu
# psql variables quote the password as data, never as SQL source.
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 --set=app_password="$N8N_DATABASE_PASSWORD" <<'SQL'
CREATE ROLE n8n_app WITH LOGIN PASSWORD :'app_password';
GRANT CONNECT ON DATABASE n8n TO n8n_app;
GRANT USAGE, CREATE ON SCHEMA public TO n8n_app;
SQL
