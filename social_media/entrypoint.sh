#!/bin/bash
set -e

DB_HOST="${DATABASE_HOST:-db}"
DB_PORT="${DATABASE_PORT:-3306}"

echo "Waiting for MySQL at ${DB_HOST}:${DB_PORT}..."
until nc -z -w5 "$DB_HOST" "$DB_PORT"; do
  echo "Database unavailable - sleeping 2s..."
  sleep 2
done

echo "Applying migrations..."
python manage.py migrate --noinput

echo "Starting Django server..."
exec python manage.py runserver 0.0.0.0:8000
