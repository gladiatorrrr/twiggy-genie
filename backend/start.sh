#!/bin/sh
# Production start: update the database, then serve. Both steps are safe to repeat.
set -e
alembic upgrade head
python -m scripts.seed

# --proxy-headers: Render's proxy sends the real client IP and https in X-Forwarded-* headers.
#   Rate limits and redirects need them. "*" is safe only because the container cannot be reached
#   except through that proxy.
# One worker, because rate limits are counted in memory.
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1 \
  --proxy-headers --forwarded-allow-ips "*"
