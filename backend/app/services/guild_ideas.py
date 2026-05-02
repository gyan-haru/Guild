from __future__ import annotations

import re
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Competition, Idea, Project
from app.schemas.project import ProjectIdeaCreateRequest, ProjectIdeaCreateResponse
from app.services.audit import enqueue_audit_log


def _compact(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _truncate(text: str, max_chars: int = 140) -> str:
    text = _compact(text)
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rstrip() + "…"


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[。.!?\n]+", text) if part.strip()]


def _next_questions(raw_text: str, opportunity: Competition) -> list[str]:
    questions: list[str] = []
    text = raw_text + "\n" + (opportunity.requirements_text or "")
    if not any(word in text for word in ["対象", "参加者", "誰", "住民", "学生", "企業", "観光客"]):
        questions.append("主な対象者は誰ですか？")
    if not any(word in text for word in ["価値", "効果", "KPI", "成果", "変化"]):
        questions.append("この企画で生みたい変化やKPIは何ですか？")
    if not any(word in text for word in ["体制", "座組", "協力", "連携", "役割"]):
        questions.append("巻き込みたい協力者や必要な役割はありますか？")
    if not any(word in text for word in ["実施", "場所", "期間", "スケジュール"]):
        questions.append("実施場所と大まかな期間は決まっていますか？")
    return questions[:4] or ["次に、面白さを強める切り口を3案に分けて検討しますか？"]


def create_project_idea(
    db: Session,
    *,
    project_id: UUID,
    payload: ProjectIdeaCreateRequest,
) -> ProjectIdeaCreateResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise ValueError("project not found")
    opportunity = db.get(Competition, project.opportunity_id)
    if opportunity is None:
        raise ValueError("opportunity not found")

    sentences = _sentences(payload.raw_text)
    core_concept = _truncate(sentences[0] if sentences else payload.raw_text, 80)
    summary_text = _truncate(payload.raw_text, 180)
    expected_value = "企画の価値は未確定です。対象者、変化、KPIを追加すると評価しやすくなります。"
    if any(word in payload.raw_text for word in ["地域", "交流", "参加", "回遊", "学び", "発信"]):
        expected_value = "地域参加、関係者の交流、企画への接点増加が期待できます。"

    next_questions = _next_questions(payload.raw_text, opportunity)
    warnings: list[str] = []
    if opportunity.requirements_text and not any(token in payload.raw_text for token in ["KPI", "体制", "広報", "実施"]):
        warnings.append("案件要件との対応がまだ薄い可能性があります。要件に対する打ち返しを追加してください。")

    idea = Idea(
        project_id=project.id,
        raw_text=payload.raw_text,
        summary_text=summary_text,
        core_concept=core_concept,
        expected_value=expected_value,
        related_links_json=[opportunity.source_url],
        next_questions_json=next_questions,
        source=payload.source,
        discord_message_id=payload.discord_message_id,
        created_by=payload.created_by,
    )
    db.add(idea)
    if project.status in {"intake", "screening"}:
        project.status = "ideation"
    if not project.concept_text:
        project.concept_text = payload.raw_text
    db.flush()

    enqueue_audit_log(
        db,
        event_type="guild.idea.created",
        entity_type="idea",
        actor_id=payload.created_by,
        entity_id=str(idea.id),
        payload={"project_id": str(project.id), "warning_count": len(warnings)},
    )

    return ProjectIdeaCreateResponse(
        idea_id=idea.id,
        project_id=project.id,
        core_concept=core_concept,
        summary_text=summary_text,
        expected_value=expected_value,
        related_links=[opportunity.source_url],
        next_questions=next_questions,
        warnings=warnings,
    )
