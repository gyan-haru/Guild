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

export SCRAPING_DATA_DIR="${SCRAPING_DATA_DIR:-${ROOT_DIR}/scraping_data}"
export SCRAPING_URL_LOG_PATH="${SCRAPING_URL_LOG_PATH:-${SCRAPING_DATA_DIR}/crawled_urls.txt}"
mkdir -p "${SCRAPING_DATA_DIR}"

cd "${ROOT_DIR}"
if [ "${RUN_SCRAPING:-1}" != "0" ]; then
  SCRAPING_RUNNER="${SCRAPING_RUNNER:-copied}"
  if [ "${SCRAPING_RUNNER}" = "copied" ] && [ -d "${ROOT_DIR}/scraping_src/saga_scraping" ]; then
    PYTHON_BIN="${PYTHON_BIN}" "${ROOT_DIR}/scripts/guild_os_run_scraping_src.sh"
  else
    "${PYTHON_BIN}" script.py
  fi
fi

"${ROOT_DIR}/scripts/guild_os_import_scraping_csv.sh" \
  --dir "${SCRAPING_DATA_DIR}" \
  --known-scraping-csvs \
  "$@"
