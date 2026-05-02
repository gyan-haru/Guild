#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${ROOT_DIR}/.venv"

if [ ! -f "${ROOT_DIR}/.env" ]; then
  cp "${ROOT_DIR}/.env.example" "${ROOT_DIR}/.env"
  echo "Created ${ROOT_DIR}/.env from .env.example. Fill DATABASE_URL and Discord settings before production use."
fi

if [ ! -d "${VENV_DIR}" ]; then
  python3 -m venv "${VENV_DIR}"
fi

"${VENV_DIR}/bin/python" -m pip install --upgrade pip
"${VENV_DIR}/bin/pip" install -r "${ROOT_DIR}/backend/requirements.txt"
if [ -f "${ROOT_DIR}/requirements-scraper.txt" ]; then
  "${VENV_DIR}/bin/pip" install -r "${ROOT_DIR}/requirements-scraper.txt"
fi

echo "Backend dependencies are ready."
echo "Next: scripts/guild_os_migrate.sh"
