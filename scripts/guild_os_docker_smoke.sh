#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if [ -f "${ROOT_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

BASE_URL="${GUILD_OS_PUBLIC_API_BASE_URL:-http://127.0.0.1:${BACKEND_PORT:-8000}/api/v1}"
"${ROOT_DIR}/scripts/guild_os_smoke.py" --base-url "${BASE_URL}" "$@"
