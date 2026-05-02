from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Project
from app.schemas.project import ProjectArchiveRequest, ProjectArchiveResponse
from app.services.audit import enqueue_audit_log
from app.services.storage import save_guild_project_json


def archive_project(
    db: Session,
    *,
    project_id: UUID,
    payload: ProjectArchiveRequest,
) -> ProjectArchiveResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise ValueError("project not found")

    archive_payload: dict[str, object] = {
        "project_id": str(project.id),
        "opportunity_id": str(project.opportunity_id),
        "result_status": payload.result_status,
        "final_summary": payload.final_summary,
        "outcome_notes": payload.outcome_notes,
        "linked_file_ids": [str(item) for item in payload.linked_file_ids],
    }
    storage_path = save_guild_project_json(project.id, "archives/archive.json", archive_payload)
    project.status = "archived" if payload.result_status in {"archived", "submitted", "declined"} else project.status
    project.metadata_json = {
        **(project.metadata_json or {}),
        "archive": {**archive_payload, "storage_path": storage_path},
    }
    db.flush()

    enqueue_audit_log(
        db,
        event_type="guild.archive.created",
        entity_type="project",
        actor_id=payload.created_by,
        entity_id=str(project.id),
        payload={"result_status": payload.result_status, "storage_path": storage_path},
    )

    return ProjectArchiveResponse(
        project_id=project.id,
        archive_status="stored",
        knowledge_index_status="pending",
        next_actions=["採択結果や振り返りが更新されたらarchiveを再実行してください。"],
    )
