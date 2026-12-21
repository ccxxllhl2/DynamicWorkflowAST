#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"

cleanup() {
    echo ""
    echo "Shutting down..."
    kill ${BACKEND_PID:-} ${WORKER_PID:-} ${FRONTEND_PID:-} 2>/dev/null || true
    wait ${BACKEND_PID:-} ${WORKER_PID:-} ${FRONTEND_PID:-} 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "AgentIR control plane"
echo "Temporal must already be listening on ${TEMPORAL_ADDRESS:-localhost:7233}"
echo "Start it with: docker compose -f deploy/docker-compose.yml up -d"

cd "$ROOT"
python3 -m agentir.runtime.worker &
WORKER_PID=$!

python3 -m agentir.server.cli --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

cd "$ROOT/ui"
npm run dev -- --host &
FRONTEND_PID=$!

echo "Backend  http://localhost:8000"
echo "Frontend http://localhost:5173"
echo "Temporal UI is available when Compose is running: http://localhost:8080"
wait
