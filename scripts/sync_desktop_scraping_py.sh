#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ -f "${ROOT_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

SOURCE_DIR="${EXTERNAL_SCRAPING_DIR:-/Users/harrn/Desktop/scraping}"
DEST_DIR="${SCRAPING_SOURCE_COPY_DIR:-${ROOT_DIR}/scraping_src}"

if [ ! -d "${SOURCE_DIR}/saga_scraping" ]; then
  echo "saga_scraping package not found: ${SOURCE_DIR}/saga_scraping" >&2
  exit 1
fi

mkdir -p "${DEST_DIR}/saga_scraping" "${DEST_DIR}/tests" "${DEST_DIR}/config" "${DEST_DIR}/lib"

find "${SOURCE_DIR}/saga_scraping" -maxdepth 1 -type f -name "*.py" -exec cp {} "${DEST_DIR}/saga_scraping/" \;

if [ -d "${SOURCE_DIR}/tests" ]; then
  find "${SOURCE_DIR}/tests" -maxdepth 1 -type f -name "*.py" -exec cp {} "${DEST_DIR}/tests/" \;
fi

for file_name in .dockerignore .env.example .gitattributes Dockerfile README.md docker-compose.yml requirements.txt run.sh run_test.sh; do
  if [ -f "${SOURCE_DIR}/${file_name}" ]; then
    cp "${SOURCE_DIR}/${file_name}" "${DEST_DIR}/${file_name}"
  fi
done

for relative_path in config/runtime_env.sh config/scrape_jobs.sh lib/run_helpers.sh; do
  if [ -f "${SOURCE_DIR}/${relative_path}" ]; then
    cp "${SOURCE_DIR}/${relative_path}" "${DEST_DIR}/${relative_path}"
  fi
done

chmod +x "${DEST_DIR}/run.sh" "${DEST_DIR}/run_test.sh" 2>/dev/null || true

python_count="$(find "${DEST_DIR}" -type f -name "*.py" | wc -l | tr -d " ")"
project_file_count="$(find "${DEST_DIR}" -maxdepth 2 -type f | wc -l | tr -d " ")"
echo "Copied ${python_count} Python files and ${project_file_count} total files into ${DEST_DIR}"
echo "Skipped local secret files such as config/runtime_env.local.sh"
