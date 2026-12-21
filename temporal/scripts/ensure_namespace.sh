#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ADDRESS="${TEMPORAL_ADDRESS:-localhost:7233}"
NAMESPACE="${TEMPORAL_NAMESPACE:-default}"
CLI="$ROOT/temporal/.bin/temporal"

for _ in $(seq 1 30); do
  if "$CLI" operator namespace describe -n "$NAMESPACE" --address "$ADDRESS" >/dev/null 2>&1; then
    echo "namespace $NAMESPACE is ready"
    exit 0
  fi
  if "$CLI" operator namespace create -n "$NAMESPACE" --address "$ADDRESS" --retention 72h >/dev/null 2>&1; then
    echo "namespace $NAMESPACE created"
    exit 0
  fi
  sleep 1
done

echo "Temporal namespace $NAMESPACE is not ready" >&2
exit 1
