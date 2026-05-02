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

if [ "$#" -eq 0 ]; then
  CSV_PATH="${SCRAPING_CSV_PATH:-${SCRAPING_DATA_DIR:-${ROOT_DIR}/scraping_data}/saga_proposals.csv}"
  exec "${PYTHON_BIN}" "${ROOT_DIR}/scripts/import_scraping_csv_to_guild_os.py" --csv "${CSV_PATH}"
fi

exec "${PYTHON_BIN}" "${ROOT_DIR}/scripts/import_scraping_csv_to_guild_os.py" "$@"
