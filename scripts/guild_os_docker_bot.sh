#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if [ ! -f "${ROOT_DIR}/.env" ]; then
  echo ".env is required. Run scripts/guild_os_docker_up.sh first and set DISCORD_BOT_TOKEN." >&2
  exit 2
fi

set -a
# shellcheck disable=SC1091
source "${ROOT_DIR}/.env"
set +a

if [ -z "${DISCORD_BOT_TOKEN:-}" ]; then
  echo "DISCORD_BOT_TOKEN is required in .env" >&2
  exit 2
fi

docker compose --profile discord up --build -d bot
echo "Discord Bot container is starting."
