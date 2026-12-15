#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PG_BIN="/Library/PostgreSQL/18/bin"
DATA_DIR="$ROOT_DIR/.pgdata"

if "$PG_BIN/pg_ctl" -D "$DATA_DIR" status >/dev/null 2>&1; then
  "$PG_BIN/pg_ctl" -D "$DATA_DIR" stop
else
  echo "WattWise PostgreSQL is not running."
fi
