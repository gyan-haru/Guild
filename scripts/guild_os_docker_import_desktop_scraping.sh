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

export EXTERNAL_SCRAPING_DIR="${EXTERNAL_SCRAPING_DIR:-/Users/harrn/Desktop/scraping}"

docker compose --profile scraper-import run --rm scraper-import \
  --dir /external_scraping \
  --known-scraping-csvs \
  "$@"
