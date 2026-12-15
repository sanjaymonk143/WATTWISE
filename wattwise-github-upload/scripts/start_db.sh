#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PG_BIN="/Library/PostgreSQL/18/bin"
DATA_DIR="$ROOT_DIR/.pgdata"
RUN_DIR="$ROOT_DIR/.pgdata_run"
LOG_FILE="$DATA_DIR/postgres.log"

mkdir -p "$RUN_DIR"

if "$PG_BIN/pg_isready" -h 127.0.0.1 -p 5433 >/dev/null 2>&1; then
  echo "WattWise PostgreSQL is already running on 127.0.0.1:5433"
else
  "$PG_BIN/pg_ctl" -D "$DATA_DIR" -l "$LOG_FILE" -o "-k $RUN_DIR -p 5433" start
fi
