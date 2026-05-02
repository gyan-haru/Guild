from __future__ import annotations

import io
import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Competition, Idea, Presentation, Project, TeamSuggestion
from app.schemas.project import ProjectDeckRequest, ProjectDeckResponse
from app.services.audit import enqueue_audit_log
from app.services.storage import save_guild_project_binary

EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
PHONE_PATTERN = re.compile(r"(?:\+?\d[\d\-() ]{8,}\d)")


def _latest_team_suggestion(db: Session, project_id: UUID) -> TeamSuggestion | None:
    return db.scalar(
        select(TeamSuggestion).where(TeamSuggestion.project_id == project_id).order_by(TeamSuggestion.created_at.desc()).limit(1)
    )


def _pii_scan(text: str) -> dict[str, object]:
    findings: list[str] = []
    if EMAIL_PATTERN.search(text):
        findings.append("email")
    if PHONE_PATTERN.search(text):
        findings.append("phone")
    # 日本語氏名の厳密判定は難しいため、Phase 1ではチーム情報を含む時点でレビュー対象にする。
    if "member_name" in text or "member_id" in text:
        findings.append("member_name")
    return {"has_findings": bool(findings), "findings": sorted(set(findings))}


def _add_slide(deck: object, title: str, lines: list[str]) -> None:
    slide_layout = deck.slide_layouts[1]
    slide = deck.slides.add_slide(slide_layout)
    slide.shapes.title.text = title
    body = slide.placeholders[1]
    body.text = "\n".join(line for line in lines if line)


def generate_project_deck(
    db: Session,
    *,
    project_id: UUID,
    payload: ProjectDeckRequest,
) -> ProjectDeckResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise ValueError("project not found")
    opportunity = db.get(Competition, project.opportunity_id)
    if opportunity is None:
        raise ValueError("opportunity not found")

    try:
        from pptx import Presentation as PptxPresentation
    except Exception as exc:  # pragma: no cover - depends on optional local package
        raise RuntimeError("python-pptx is required to generate deck") from exc

    ideas = db.scalars(select(Idea).where(Idea.project_id == project.id).order_by(Idea.created_at.desc())).all()
    team_suggestion = _latest_team_suggestion(db, project.id)
    title = payload.title or f"{project.title} 提案デッキ"

    deck = PptxPresentation()
    first_slide = deck.slides.add_slide(deck.slide_layouts[0])
    first_slide.shapes.title.text = title
    first_slide.placeholders[1].text = "企画ギルドOS 自動生成ドラフト"

    _add_slide(deck, "背景と機会", [opportunity.title, opportunity.summary or "", opportunity.requirements_text or ""])
    _add_slide(deck, "企画コンセプト", [project.concept_text or "未設定", *(idea.summary_text for idea in ideas[:3])])
    _add_slide(deck, "期待価値", [*(idea.expected_value or "" for idea in ideas[:3]), "人間レビューで価値仮説を確定してください。"])
    if payload.include_team:
        team_lines = [team_suggestion.summary if team_suggestion else "座組案は未生成です。"]
        _add_slide(deck, "座組案", team_lines)
    if payload.include_schedule:
        schedule_lines = [
            f"{item.get('title')}: {item.get('start_date')} - {item.get('end_date')}"
            for item in project.schedule_json.get("schedule", [])
        ] or ["スケジュールは未生成です。"]
        _add_slide(deck, "スケジュール", schedule_lines)
    _add_slide(deck, "リスクと未決事項", ["外部共有前にPIIと座組の同意範囲を確認してください。"])
    _add_slide(deck, "次のアクション", ["座組レビュー", "企画案レビュー", "提出判断"])

    buffer = io.BytesIO()
    deck.save(buffer)
    file_name = f"{project.id}_deck_v001.pptx"
    storage_path = save_guild_project_binary(project.id, f"decks/{file_name}", buffer.getvalue())
    download_url = f"/storage/guild_os/projects/{project.id}/decks/{file_name}"

    source_snapshot = {
        "project_id": str(project.id),
        "opportunity_id": str(opportunity.id),
        "idea_count": len(ideas),
        "team_suggestion_id": str(team_suggestion.id) if team_suggestion else None,
        "schedule_included": payload.include_schedule,
    }
    pii_scan = _pii_scan(str(source_snapshot) + (team_suggestion.summary if team_suggestion else ""))
    review_status = "needs_review"

    presentation = Presentation(
        project_id=project.id,
        file_name=file_name,
        storage_path=storage_path,
        download_url=download_url,
        source_snapshot_json=source_snapshot,
        pii_scan_json=pii_scan,
        review_status=review_status,
        created_by=payload.created_by,
    )
    db.add(presentation)
    project.status = "human_review"
    db.flush()

    enqueue_audit_log(
        db,
        event_type="guild.deck.generated",
        entity_type="presentation",
        actor_id=payload.created_by,
        entity_id=str(presentation.id),
        payload={"project_id": str(project.id), "pii_findings": pii_scan.get("findings", [])},
    )

    return ProjectDeckResponse(
        presentation_id=presentation.id,
        project_id=project.id,
        file_name=file_name,
        download_url=download_url,
        review_status=review_status,
        pii_scan=pii_scan,
        human_review_required=True,
    )
