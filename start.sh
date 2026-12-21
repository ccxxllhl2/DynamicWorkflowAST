#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"

cleanup() {
    echo ""
    echo "Shutting down..."
    kill ${BACKEND_PID:-} ${WORKER_PID:-} ${FRONTEND_PID:-} ${TEMPORAL_PID:-} ${TEMPORAL_UI_PID:-} 2>/dev/null || true
    wait ${BACKEND_PID:-} ${WORKER_PID:-} ${FRONTEND_PID:-} ${TEMPORAL_PID:-} ${TEMPORAL_UI_PID:-} 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "AgentIR control plane"
echo "Starting Temporal Service, Temporal UI, DW backend, and DW frontend"

cd "$ROOT"
temporal/scripts/start_server.sh &
TEMPORAL_PID=$!
temporal/scripts/ensure_namespace.sh
temporal/scripts/start_ui.sh &
TEMPORAL_UI_PID=$!

python3 -m agentir.runtime.worker &
WORKER_PID=$!

python3 -m agentir.server.cli --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

cd "$ROOT/ui"
npm run dev -- --host &
FRONTEND_PID=$!

echo "Backend  http://localhost:8000"
echo "Frontend http://localhost:5173"
echo "Temporal UI http://localhost:8080"
wait
