#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

docker compose --profile scraper run --rm \
  -e RUN_SCRAPING="${RUN_SCRAPING:-1}" \
  scraper bash scripts/guild_os_scrape_import.sh "$@"
