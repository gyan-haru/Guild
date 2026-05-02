from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional

from app.discord_bot.settings import api_base_url, api_key


class GuildOSApiError(RuntimeError):
    pass


class GuildOSApiClient:
    def __init__(self, base_url: Optional[str] = None, key: Optional[str] = None) -> None:
        self.base_url = (base_url or api_base_url()).rstrip("/")
        self.key = api_key() if key is None else key

    def _request(self, method: str, path: str, payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        body = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["X-API-Key"] = self.key
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                data = response.read().decode("utf-8")
                return json.loads(data) if data else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise GuildOSApiError(f"API error {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise GuildOSApiError(f"API connection failed: {exc.reason}") from exc

    def create_opportunity(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/opportunities", payload)

    def create_project(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/projects", payload)

    def resolve_project(
        self,
        *,
        discord_thread_id: Optional[str] = None,
        discord_channel_id: Optional[str] = None,
    ) -> dict[str, Any]:
        params: dict[str, str] = {}
        if discord_thread_id:
            params["discord_thread_id"] = discord_thread_id
        if discord_channel_id:
            params["discord_channel_id"] = discord_channel_id
        query = urllib.parse.urlencode(params)
        path = f"/projects/resolve?{query}" if query else "/projects/resolve"
        return self._request("GET", path)

    def create_idea(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/projects/{urllib.parse.quote(project_id)}/ideas", payload)

    def suggest_team(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/projects/{urllib.parse.quote(project_id)}/team_suggestions", payload)

    def create_meeting(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/projects/{urllib.parse.quote(project_id)}/meetings", payload)

    def generate_schedule(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/projects/{urllib.parse.quote(project_id)}/schedule", payload)

    def generate_deck(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/projects/{urllib.parse.quote(project_id)}/deck", payload)

    def archive_project(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/projects/{urllib.parse.quote(project_id)}/archive", payload)
