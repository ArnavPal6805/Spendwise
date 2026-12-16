#!/bin/sh
set -e
echo "Applying database migrations…"
alembic upgrade head
# SEED_DEMO=true creates the demo user once; SEED_DEMO=reset rebuilds it on every start
# (handy for a public demo: fresh, current-month data each time the server wakes up).
case "${SEED_DEMO:-false}" in
  true) python -m app.seed ;;
  reset) python -m app.seed --reset ;;
esac
if [ "$#" -gt 0 ]; then
  exec "$@"
fi
# PORT is set by hosts such as Render; WEB_CONCURRENCY controls memory use (1 on small free instances).
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers "${WEB_CONCURRENCY:-2}" \
  --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}"
