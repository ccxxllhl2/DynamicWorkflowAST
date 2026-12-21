#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
BIN="$ROOT/temporal/.bin"
TMP="$(mktemp -d)"
SERVER_VERSION="${TEMPORAL_SERVER_VERSION:-1.33.0}"
UI_VERSION="${TEMPORAL_UI_VERSION:-2.61.0}"
CLI_VERSION="${TEMPORAL_CLI_VERSION:-1.11.0}"

mkdir -p "$BIN"
if [[ ! -x "$BIN/temporal-server" || ! -x "$BIN/temporal-sql-tool" || ! -x "$BIN/temporal" || ! -x "$BIN/ui-server" ]]; then
  curl -fsSL -o "$TMP/temporal.tgz" "https://github.com/temporalio/temporal/releases/download/v${SERVER_VERSION}/temporal_${SERVER_VERSION}_linux_amd64.tar.gz"
  curl -fsSL -o "$TMP/ui.tgz" "https://github.com/temporalio/ui-server/releases/download/v${UI_VERSION}/ui-server_${UI_VERSION}_linux_amd64.tar.gz"
  curl -fsSL -o "$TMP/cli.tgz" "https://github.com/temporalio/cli/releases/download/v${CLI_VERSION}/temporal_cli_${CLI_VERSION}_linux_amd64.tar.gz"
  tar -xzf "$TMP/temporal.tgz" -C "$TMP"
  tar -xzf "$TMP/ui.tgz" -C "$TMP"
  tar -xzf "$TMP/cli.tgz" -C "$TMP"
  install -m 755 "$TMP/temporal-server" "$BIN/temporal-server"
  install -m 755 "$TMP/temporal-sql-tool" "$BIN/temporal-sql-tool"
  install -m 755 "$TMP/temporal" "$BIN/temporal"
  install -m 755 "$TMP/ui-server" "$BIN/ui-server"
fi
rm -rf "$TMP"

cd "$ROOT/temporal/worker"
npm install

echo "Temporal binaries installed in $BIN"
