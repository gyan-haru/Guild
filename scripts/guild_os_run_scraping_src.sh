#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRAPING_SRC_DIR="${SCRAPING_SRC_DIR:-${ROOT_DIR}/scraping_src}"

if [ ! -d "${SCRAPING_SRC_DIR}/saga_scraping" ]; then
  echo "Copied scraping source is missing: ${SCRAPING_SRC_DIR}/saga_scraping" >&2
  exit 1
fi

DIR="${SCRAPING_SRC_DIR}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

# Reuse the copied scraper's public runtime definitions, but do not create a venv
# inside Docker. Dependencies are installed by the scraper image.
# shellcheck disable=SC1091
source "${DIR}/config/runtime_env.sh"
# shellcheck disable=SC1091
source "${DIR}/config/scrape_jobs.sh"
# shellcheck disable=SC1091
source "${DIR}/lib/run_helpers.sh"

run_job_list "基本収集" "${CORE_JOBS[@]}"
run_job_list "市町新着情報" "${MUNICIPAL_PRESS_JOBS[@]}"
run_job_list "市町テーマ別収集" "${MUNICIPAL_TOPIC_JOBS[@]}"
run_job_list "イベント収集" "${EVENT_JOBS[@]}"
run_job_list "支援拠点・メディア収集" "${ECOSYSTEM_SITE_JOBS[@]}"
run_job_list "レポート生成" "${REPORT_JOBS[@]}"
