#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if [ ! -f "${ROOT_DIR}/.env" ]; then
  cp "${ROOT_DIR}/.env.example" "${ROOT_DIR}/.env"
  echo "Created ${ROOT_DIR}/.env from .env.example. Fill secrets before enabling the Discord profile."
fi

docker compose up --build -d postgres migrate backend frontend
echo "Guild OS containers are starting. Run scripts/guild_os_docker_smoke.sh next."
