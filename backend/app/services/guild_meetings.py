from __future__ import annotations

import re
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Meeting, Project
from app.schemas.project import ProjectMeetingRequest, ProjectMeetingResponse
from app.services.audit import enqueue_audit_log


def _lines(text: str | None) -> list[str]:
    if not text:
        return []
    return [line.strip(" -\t") for line in re.split(r"[\n。]+", text) if line.strip(" -\t")]


def _pick(lines: list[str], keywords: tuple[str, ...], fallback_limit: int = 0) -> list[str]:
    picked = [line for line in lines if any(keyword in line for keyword in keywords)]
    if picked:
        return picked[:6]
    return lines[:fallback_limit]


def _action_items(lines: list[str]) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    for line in lines:
        if any(keyword in line for keyword in ["TODO", "やる", "確認", "調整", "作成", "連絡", "洗い出"]):
            items.append({"title": line, "owner_candidate": None, "due_at": None, "status": "candidate"})
    return items[:8]


def create_project_meeting(
    db: Session,
    *,
    project_id: UUID,
    payload: ProjectMeetingRequest,
) -> ProjectMeetingResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise ValueError("project not found")

    note_lines = _lines(payload.raw_notes)
    if payload.mode == "schedule":
        summary_text = payload.purpose_text or "会議予定を登録しました。"
        decisions: list[str] = []
        open_questions = ["会議後に /summary で決定事項と次アクションを記録してください。"]
        action_items: list[dict[str, object]] = []
    else:
        decisions = _pick(note_lines, ("決定", "方針", "やること", "採用", "第一候補"), fallback_limit=2)
        open_questions = _pick(note_lines, ("未決", "確認", "課題", "懸念", "要検討", "？", "?"), fallback_limit=2)
        action_items = _action_items(note_lines)
        summary_text = " / ".join((decisions or note_lines[:2] or ["議事録を保存しました。"])[:3])

    meeting = Meeting(
        project_id=project.id,
        title=payload.title,
        purpose_text=payload.purpose_text,
        scheduled_at=payload.scheduled_at,
        duration_minutes=payload.duration_minutes,
        participants_json=payload.participants,
        raw_notes=payload.raw_notes,
        summary_text=summary_text,
        decisions_json=decisions,
        open_questions_json=open_questions,
        action_items_json=action_items,
        discord_message_id=payload.discord_message_id,
    )
    db.add(meeting)
    if project.status in {"intake", "screening", "ideation", "team_review"}:
        project.status = "planning"
    db.flush()

    enqueue_audit_log(
        db,
        event_type="guild.meeting.summarized" if payload.mode == "summary" else "guild.meeting.created",
        entity_type="meeting",
        entity_id=str(meeting.id),
        payload={"project_id": str(project.id), "mode": payload.mode},
    )

    return ProjectMeetingResponse(
        meeting_id=meeting.id,
        project_id=project.id,
        summary_text=summary_text,
        decisions=decisions,
        open_questions=open_questions,
        action_items=action_items,
        human_review_required=True,
    )
