#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
python3 "$ROOT/temporal/scripts/render_config.py" >/dev/null
exec "$ROOT/temporal/.bin/temporal-server" --config-file "$ROOT/temporal/.data/server.yaml" start
