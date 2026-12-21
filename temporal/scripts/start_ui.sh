#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT/temporal"
exec "$ROOT/temporal/.bin/ui-server" --root "$ROOT/temporal" --config config/ui --env development start
