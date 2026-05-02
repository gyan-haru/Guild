#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ -f "${ROOT_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

EXTERNAL_SCRAPING_DIR="${EXTERNAL_SCRAPING_DIR:-/Users/harrn/Desktop/scraping}"
SCRAPING_RUN_CONTEXT="${SCRAPING_RUN_CONTEXT:-manual}"

if [ ! -x "${EXTERNAL_SCRAPING_DIR}/run.sh" ]; then
  echo "Desktop scraping run.sh is not executable: ${EXTERNAL_SCRAPING_DIR}/run.sh" >&2
  exit 1
fi

if [ "${RUN_DESKTOP_SCRAPING:-1}" != "0" ]; then
  case "${SCRAPING_RUN_CONTEXT}" in
    manual|automation)
      (cd "${EXTERNAL_SCRAPING_DIR}" && ./run.sh "--${SCRAPING_RUN_CONTEXT}")
      ;;
    *)
      echo "SCRAPING_RUN_CONTEXT must be manual or automation" >&2
      exit 2
      ;;
  esac
fi

"${ROOT_DIR}/scripts/guild_os_docker_import_desktop_scraping.sh" "$@"
