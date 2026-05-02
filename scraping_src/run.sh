#!/bin/bash
set -euo pipefail

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
VENV_DIR="${SCRAPING_VENV_DIR:-${DIR}/.venv}"

source "$DIR/config/runtime_env.sh"
source "$DIR/config/scrape_jobs.sh"
source "$DIR/lib/run_helpers.sh"

RUN_CONTEXT="${SCRAPING_RUN_CONTEXT:-manual}"
while [ "$#" -gt 0 ]; do
    case "$1" in
        --automation)
            RUN_CONTEXT="automation"
            ;;
        --manual)
            RUN_CONTEXT="manual"
            ;;
        -h|--help)
            echo "Usage: $0 [--manual|--automation]"
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            echo "Usage: $0 [--manual|--automation]" >&2
            exit 2
            ;;
    esac
    shift
done
export SCRAPING_RUN_CONTEXT="$RUN_CONTEXT"

ensure_venv
install_requirements

run_job_list "基本収集" "${CORE_JOBS[@]}"
run_job_list "市町新着情報" "${MUNICIPAL_PRESS_JOBS[@]}"
run_job_list "市町テーマ別収集" "${MUNICIPAL_TOPIC_JOBS[@]}"
run_job_list "イベント収集" "${EVENT_JOBS[@]}"
run_job_list "支援拠点・メディア収集" "${ECOSYSTEM_SITE_JOBS[@]}"
run_job_list "レポート生成" "${REPORT_JOBS[@]}"
