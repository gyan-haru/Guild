from __future__ import annotations

import json
import re
from pathlib import Path
from uuid import UUID, uuid4

from app.core.config import get_settings


def _storage_root() -> Path:
    settings = get_settings()
    root = Path(settings.storage_root)
    if not root.is_absolute():
        root = Path(__file__).resolve().parents[2] / root
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_file_name(file_name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", file_name).strip("_") or "document.txt"


def save_competition_document(competition_id: UUID, file_name: str, content: str) -> str:
    target_dir = _storage_root() / "competitions" / str(competition_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{uuid4()}_{_safe_file_name(file_name)}"
    target_path.write_text(content, encoding="utf-8")
    return str(target_path)


def save_proposal_bundle(
    session_id: UUID,
    version_no: int,
    markdown_content: str,
    section_sources: list[dict[str, object]],
    input_snapshot: dict[str, object],
) -> tuple[str, list[str]]:
    target_dir = _storage_root() / "proposals" / str(session_id) / f"v{version_no:03d}"
    target_dir.mkdir(parents=True, exist_ok=True)

    markdown_path = target_dir / "proposal.md"
    sources_path = target_dir / "section_sources.json"
    snapshot_path = target_dir / "input_snapshot.json"

    markdown_path.write_text(markdown_content, encoding="utf-8")
    sources_path.write_text(json.dumps(section_sources, ensure_ascii=False, indent=2), encoding="utf-8")
    snapshot_path.write_text(json.dumps(input_snapshot, ensure_ascii=False, indent=2), encoding="utf-8")

    return str(markdown_path), [str(markdown_path), str(sources_path), str(snapshot_path)]


def guild_project_dir(project_id: UUID) -> Path:
    target_dir = _storage_root() / "guild_os" / "projects" / str(project_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir


def save_guild_project_json(project_id: UUID, relative_path: str, payload: dict[str, object]) -> str:
    target_path = guild_project_dir(project_id) / relative_path
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(target_path)


def save_guild_project_binary(project_id: UUID, relative_path: str, content: bytes) -> str:
    target_path = guild_project_dir(project_id) / relative_path
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(content)
    return str(target_path)
