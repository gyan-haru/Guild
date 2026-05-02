#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ -f "${ROOT_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

PYTHON_BIN="${PYTHON_BIN:-${ROOT_DIR}/.venv/bin/python}"
HOST="${GUILD_OS_HOST:-0.0.0.0}"
PORT="${GUILD_OS_PORT:-8000}"

EXTRA_ARGS=()
if [ "${GUILD_OS_RELOAD:-0}" = "1" ]; then
  EXTRA_ARGS+=(--reload)
fi

cd "${ROOT_DIR}/backend"
exec "${PYTHON_BIN}" -m uvicorn app.main:app --host "${HOST}" --port "${PORT}" "${EXTRA_ARGS[@]}"
