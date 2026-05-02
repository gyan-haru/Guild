#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


REQUIRED_OPENAPI_PATHS = [
    "/api/v1/healthz",
    "/api/v1/opportunities",
    "/api/v1/projects",
    "/api/v1/projects/resolve",
    "/api/v1/projects/{project_id}/team_suggestions",
    "/api/v1/projects/{project_id}/ideas",
    "/api/v1/projects/{project_id}/meetings",
    "/api/v1/projects/{project_id}/schedule",
    "/api/v1/projects/{project_id}/deck",
    "/api/v1/projects/{project_id}/archive",
]


def _load_dotenv(path: str = ".env") -> None:
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as env_file:
        for raw_line in env_file:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _api_root(base_url: str) -> str:
    value = base_url.rstrip("/")
    if value.endswith("/api/v1"):
        return value[: -len("/api/v1")]
    return value


def _fetch_json(url: str, *, api_key: str = "") -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    if api_key:
        headers["X-API-Key"] = api_key
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    _load_dotenv()
    parser = argparse.ArgumentParser(description="Smoke check for Guild OS local deployment.")
    parser.add_argument("--base-url", default=os.getenv("GUILD_OS_API_BASE_URL", "http://127.0.0.1:8000/api/v1"))
    parser.add_argument("--api-key", default=os.getenv("GUILD_OS_API_KEY", ""))
    parser.add_argument("--deep", action="store_true", help="Also call a DB-backed opportunities list endpoint.")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    root_url = _api_root(base_url)

    try:
        health = _fetch_json(f"{base_url}/healthz", api_key=args.api_key)
        if health.get("status") != "ok":
            raise RuntimeError(f"unexpected health response: {health}")
        print("ok: healthz")

        openapi = _fetch_json(f"{root_url}/openapi.json", api_key=args.api_key)
        paths = openapi.get("paths", {})
        missing = [path for path in REQUIRED_OPENAPI_PATHS if path not in paths]
        if missing:
            raise RuntimeError(f"missing OpenAPI paths: {', '.join(missing)}")
        print("ok: openapi guild-os paths")

        if args.deep:
            query = urllib.parse.urlencode({"limit": 1, "offset": 0})
            _fetch_json(f"{base_url}/opportunities?{query}", api_key=args.api_key)
            print("ok: opportunities list")
    except (urllib.error.URLError, urllib.error.HTTPError, RuntimeError, TimeoutError) as exc:
        print(f"ng: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
