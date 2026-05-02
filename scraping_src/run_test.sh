#!/bin/bash
set -euo pipefail

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
VENV_DIR="${SCRAPING_VENV_DIR:-${DIR}/.venv}"
TARGET_SCRIPT="${1:-script_press_imari.py}"
if [ "$#" -gt 0 ]; then
    shift
fi
TARGET_MODULE="$TARGET_SCRIPT"
case "$TARGET_MODULE" in
    *.py)
        TARGET_MODULE="${TARGET_MODULE%.py}"
        TARGET_MODULE="${TARGET_MODULE##*/}"
        TARGET_MODULE="saga_scraping.${TARGET_MODULE}"
        ;;
    *.*)
        ;;
    *)
        TARGET_MODULE="saga_scraping.${TARGET_MODULE}"
        ;;
esac

source "$DIR/config/runtime_env.sh"
source "$DIR/lib/run_helpers.sh"

SKIP_REQUIREMENTS_INSTALL=0

if [ "$TARGET_MODULE" = "saga_scraping.llm_enrichment" ]; then
    SHOULD_VALIDATE_OPENAI_ENV=1
    for arg in "$@"; do
        if [ "$arg" = "--print-example" ] || [ "$arg" = "--help" ] || [ "$arg" = "-h" ]; then
            SHOULD_VALIDATE_OPENAI_ENV=0
            break
        fi
    done

    if [ "$SHOULD_VALIDATE_OPENAI_ENV" -eq 1 ]; then
        require_env_vars OPENAI_API_KEY || exit 1
    else
        SKIP_REQUIREMENTS_INSTALL=1
    fi
fi

if [ "$TARGET_MODULE" = "saga_scraping.script" ]; then
    case "${ENABLE_PROPOSAL_LLM_ENRICHMENT:-0}" in
        1|true|TRUE|yes|YES|on|ON)
            require_env_vars OPENAI_API_KEY || exit 1
            ;;
    esac
fi

ensure_venv
if [ "$SKIP_REQUIREMENTS_INSTALL" -eq 0 ]; then
    install_requirements
fi
run_python_job "テスト実行: ${TARGET_MODULE}" "$TARGET_MODULE" "$@"
