from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Project
from app.schemas.project import ProjectScheduleItem, ProjectScheduleRequest, ProjectScheduleResponse
from app.services.audit import enqueue_audit_log


def generate_project_schedule(
    db: Session,
    *,
    project_id: UUID,
    payload: ProjectScheduleRequest,
) -> ProjectScheduleResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise ValueError("project not found")

    warnings: list[str] = []
    cursor = payload.deadline_at.date() - timedelta(days=payload.buffer_days)
    schedule_reversed: list[ProjectScheduleItem] = []
    for task in reversed(payload.tasks):
        end_date = cursor
        start_date = end_date - timedelta(days=task.duration_days - 1)
        schedule_reversed.append(ProjectScheduleItem(title=task.title, start_date=start_date, end_date=end_date))
        cursor = start_date - timedelta(days=1)

    schedule = list(reversed(schedule_reversed))
    if schedule and schedule[0].start_date < payload.deadline_at.date():
        total_days = sum(task.duration_days for task in payload.tasks) + payload.buffer_days
        if total_days > 30:
            warnings.append("全体期間が長いため、担当分担とレビュー日を人間が確認してください。")

    project.schedule_json = {
        "timezone": "Asia/Tokyo",
        "deadline_at": payload.deadline_at.isoformat(),
        "buffer_days": payload.buffer_days,
        "schedule": [item.model_dump(mode="json") for item in schedule],
    }
    if project.status in {"intake", "screening", "ideation", "team_review"}:
        project.status = "planning"
    db.flush()

    enqueue_audit_log(
        db,
        event_type="guild.schedule.generated",
        entity_type="project",
        entity_id=str(project.id),
        payload={"task_count": len(payload.tasks), "deadline_at": payload.deadline_at.isoformat()},
    )

    return ProjectScheduleResponse(project_id=project.id, timezone="Asia/Tokyo", schedule=schedule, warnings=warnings)
