#!/usr/bin/env bash
# Run the prepared local stack independently of the launching terminal.
set -euo pipefail
cd "$(dirname "$0")"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"

if grep -q '^SST_RETRIEVAL=hybrid$' .env; then
  uv sync --locked --group retrieval
  docker compose --profile retrieval up -d --wait db elasticsearch qdrant redis
  curl -fsS --retry 18 --retry-connrefused --retry-all-errors --retry-delay 2 --max-time 4 http://127.0.0.1:9200/_cluster/health -o /dev/null
else
  docker compose up -d --wait db
fi
if ! curl -fsS --max-time 3 http://127.0.0.1:8765/openapi.json >/dev/null 2>&1 &&
   ! systemctl --user is-active --quiet sst-assistant-api.service; then
  systemd-run --user --collect --unit=sst-assistant-api --working-directory="$PWD" \
    --property=Restart=on-failure --property=RestartSec=3 \
    --property="EnvironmentFile=$PWD/.env" --setenv=OMP_NUM_THREADS=2 \
    --setenv=HF_HUB_OFFLINE=1 "$PWD/.venv/bin/uvicorn" app:app --host 127.0.0.1 --port 8765
fi
curl -fsS --retry 12 --retry-connrefused --retry-delay 1 http://127.0.0.1:8765/openapi.json -o /dev/null
if ! curl -fsS --max-time 3 http://127.0.0.1:3010/ >/dev/null 2>&1 &&
   ! systemctl --user is-active --quiet sst-assistant-web.service; then
  systemd-run --user --collect --unit=sst-assistant-web --working-directory="$PWD/web" \
    --property=Restart=on-failure --property=RestartSec=3 \
    --setenv=NEXT_TELEMETRY_DISABLED=1 "$(command -v node)" node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3010
fi
curl -fsS --retry 12 --retry-connrefused --retry-delay 1 http://127.0.0.1:3010/ -o /dev/null
echo "SST Assistant: http://localhost:3010"
