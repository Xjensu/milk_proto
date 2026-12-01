#!/bin/sh
# Server settings live in .env.local; retain .env as an optional legacy fallback.
set -eu
cd "$(dirname "$0")/../.."
# An optional workstation override keeps the verified Excel upload images even
# when .env.local or generated network settings are recreated.
if [ -f .excel-upload.compose.yml ]; then
  set -- -f docker-compose.yml -f .excel-upload.compose.yml "$@"
else
  set -- -f docker-compose.yml "$@"
fi
if [ -f .env ]; then
  exec docker compose --env-file .env --env-file .env.local \
    --env-file deploy/generated/compose.env "$@"
fi
exec docker compose --env-file .env.local --env-file deploy/generated/compose.env "$@"
