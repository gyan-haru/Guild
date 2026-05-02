#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ -f "${ROOT_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

if [ -z "${PYTHON_BIN:-}" ]; then
  if [ -x "${ROOT_DIR}/.venv/bin/python" ]; then
    PYTHON_BIN="${ROOT_DIR}/.venv/bin/python"
  else
    PYTHON_BIN="python3"
  fi
fi

EXTERNAL_SCRAPING_DIR="${EXTERNAL_SCRAPING_DIR:-/Users/harrn/Desktop/scraping}"

cd "${ROOT_DIR}"
"${PYTHON_BIN}" scripts/import_scraping_csv_to_guild_os.py \
  --dir "${EXTERNAL_SCRAPING_DIR}" \
  --known-scraping-csvs \
  "$@"
