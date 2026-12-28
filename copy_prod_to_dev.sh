#!/bin/bash
# Replaces the local dev database with a copy of production. Production is only read.
# Needs the production URL in database_public_url.txt (in .gitignore). Usage: bash copy_prod_to_dev.sh
set -euo pipefail
cd "$(dirname "$0")"

URL_FILE="database_public_url.txt"
if ! PROD_URL=$(grep -m1 '^postgres' "$URL_FILE" 2>/dev/null); then
  echo "The production database URL is missing."
  echo "Create the file $PWD/$URL_FILE with one line:"
  echo "  postgresql://USER:PASSWORD@HOST:PORT/railway"
  echo "You find it on Railway: Postgres service > Variables > DATABASE_PUBLIC_URL"
  echo "The file contains the password. It is in .gitignore, do not commit it."
  exit 1
fi
export PROD_URL
in_db() { docker compose exec -T -e PROD_URL db sh -c "$1"; }

echo "1/5 Starting the dev database"
docker compose up -d --wait db

echo "2/5 Comparing Postgres versions"
PROD_VERSION=$(in_db 'psql -d "$PROD_URL" -Atc "show server_version_num"')
DEV_VERSION=$(in_db 'psql -U "$POSTGRES_USER" -d template1 -Atc "show server_version_num"')
if [ "$DEV_VERSION" -lt "$PROD_VERSION" ]; then
  echo "Dev ($DEV_VERSION) is older than production ($PROD_VERSION): raise the postgres version in docker-compose.yml"
  exit 1
fi

echo "3/5 Downloading production (about 1 GB)"
in_db 'pg_dump -Fc -d "$PROD_URL" -f /tmp/prod.dump && ls -lh /tmp/prod.dump'

read -r -p "Replace the dev database now? Its current data is deleted. (y/n) " answer
[ "$answer" = "y" ] || { echo "Stopped, dev is unchanged."; exit 1; }

echo "4/5 Loading it into dev (several minutes without output)"
docker compose stop backend celery_worker
in_db 'dropdb --force --if-exists --maintenance-db=template1 -U "$POSTGRES_USER" "$POSTGRES_DB"'
in_db 'createdb -T template0 --maintenance-db=template1 -U "$POSTGRES_USER" "$POSTGRES_DB"'
in_db 'pg_restore --exit-on-error --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB" /tmp/prod.dump'
in_db 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select count(*) as screener_rows from quickfs_dj_screenerdata"'
in_db 'rm /tmp/prod.dump'

echo "5/5 Starting the app"
docker compose up -d
echo "DONE. Log in with your production password."
