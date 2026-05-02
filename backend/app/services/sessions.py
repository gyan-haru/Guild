from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ChatMessage, Competition, PhilosophyRule, ProposalSession
from app.schemas.search import CitationRead
from app.schemas.session import (
    ChatMessageRead,
    ProposalSessionCreateRequest,
    ProposalSessionRead,
    SessionChatRequest,
    SessionChatResponse,
)
from app.schemas.suggestion import TeamVariantRead
from app.services.audit import enqueue_audit_log
from app.services.evaluations import _competition_text, _philosophy_alignment
from app.services.rag import search_knowledge
from app.services.team_suggestions import generate_team_suggestions

STAGES = ["discovery", "concept", "refine", "teaming", "draft", "review", "finalize"]


@dataclass
class _ChatAnalysis:
    stage: str
    philosophy_warnings: list[str]
    questions: list[str]
    next_points: list[str]
    options: list[str]
    summary: str
    weak_alignment: bool


def _session_title(competition: Competition, title: Optional[str]) -> str:
    if title:
        return title
    return f"{competition.title} 企画セッション"


def _competition_and_rules(db: Session, competition_id: UUID) -> tuple[Competition, list[PhilosophyRule]]:
    competition = db.get(Competition, competition_id)
    if competition is None:
        raise ValueError("competition not found")
    rules = db.scalars(select(PhilosophyRule).where(PhilosophyRule.is_active.is_(True))).all()
    return competition, rules


def _to_message_read(message: ChatMessage) -> ChatMessageRead:
    return ChatMessageRead(
        id=message.id,
        role=message.role,
        message_text=message.message_text,
        citations_json=[CitationRead.model_validate(item) for item in message.citations_json],
        created_at=message.created_at,
    )


def create_session(db: Session, payload: ProposalSessionCreateRequest) -> ProposalSessionRead:
    competition = db.get(Competition, payload.competition_id)
    if competition is None:
        raise ValueError("competition not found")

    session = ProposalSession(
        competition_id=payload.competition_id,
        title=_session_title(competition, payload.title),
        current_stage=payload.current_stage,
        concept_text=payload.concept_text,
        direction_notes=payload.direction_notes,
        status="active",
        created_by=payload.created_by,
    )
    db.add(session)
    db.flush()

    if payload.concept_text:
        db.add(
            ChatMessage(
                session_id=session.id,
                role="user",
                message_text=payload.concept_text,
                citations_json=[],
            )
        )
        db.flush()

    enqueue_audit_log(
        db,
        event_type="session.created",
        entity_type="proposal_session",
        entity_id=str(session.id),
        actor_id=payload.created_by,
        payload={"competition_id": str(payload.competition_id), "stage": session.current_stage},
    )
    return get_session(db, session.id)


def get_session(db: Session, session_id: UUID) -> ProposalSessionRead:
    session = db.get(ProposalSession, session_id)
    if session is None:
        raise ValueError("session not found")
    messages = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at.asc())
    ).all()
    return ProposalSessionRead(
        id=session.id,
        competition_id=session.competition_id,
        title=session.title,
        current_stage=session.current_stage,
        concept_text=session.concept_text,
        direction_notes=session.direction_notes,
        status=session.status,
        created_by=session.created_by,
        created_at=session.created_at,
        updated_at=session.updated_at,
        messages=[_to_message_read(message) for message in messages],
    )


def _infer_stage(current_stage: str, requested_stage: Optional[str], message: str, concept_text: str) -> str:
    if requested_stage and requested_stage in STAGES:
        return requested_stage
    lowered = message.lower()
    if any(keyword in lowered for keyword in ["チーム", "体制", "メンバー", "誰に声をかける"]):
        return "teaming"
    if current_stage == "discovery" and len(concept_text) >= 80:
        return "concept"
    if current_stage in {"concept", "discovery"} and len(concept_text) >= 160:
        return "refine"
    return current_stage


def _extract_questions(combined_text: str) -> list[str]:
    questions: list[str] = []
    lowered = combined_text.lower()
    if not any(keyword in combined_text for keyword in ["対象", "誰", "住民", "観光客", "学生", "参加者", "事業者"]):
        questions.append("誰を最重要の対象に置くかを先に決めたいです。最優先の相手は誰ですか。")
    if not any(keyword in combined_text for keyword in ["実施", "施策", "プログラム", "イベント", "ワークショップ", "発信", "制作"]):
        questions.append("何を実施する案なのかがまだ粗いです。中核となる実施内容を一文で言うと何ですか。")
    if not any(keyword in combined_text for keyword in ["成果", "KPI", "効果", "変化", "回遊", "参加率"]):
        questions.append("成果の見立てが薄いので、何が起きたら成功とみなすかを教えてください。")
    if "予算" not in lowered and "費用" not in lowered:
        questions.append("予算感や使えるリソースの上限はありますか。")
    return questions[:3]


def _next_points(stage: str, weak_alignment: bool, include_team: bool) -> list[str]:
    points = {
        "discovery": ["対象者の定義", "解きたい課題の言語化", "応募条件の読み漏れ確認"],
        "concept": ["企画の芯になる一文", "差別化ポイント", "最初の実施イメージ"],
        "refine": ["実施導線の具体化", "KPI と効果測定", "リスクと代替案"],
        "teaming": ["必要役割の優先順位", "声がけ順序", "兼務の可否"],
        "draft": ["提案構成", "根拠資料", "レビュー観点"],
        "review": ["弱い論点の補強", "哲学整合の最終確認", "提出判断"],
        "finalize": ["共有範囲", "最終調整", "提出前確認"],
    }.get(stage, ["不足情報の確認", "根拠の補強", "次の判断材料の整理"])
    if weak_alignment:
        points = ["応募要件とのズレ修正"] + points
    if include_team and "必要役割の優先順位" not in points:
        points = points[:2] + ["必要役割の優先順位"]
    return points[:3]


def _analysis_for_message(
    *,
    competition: Competition,
    rules: list[PhilosophyRule],
    current_stage: str,
    message: str,
    concept_text: str,
    include_team_suggestions: bool,
) -> _ChatAnalysis:
    combined_text = "\n\n".join(part for part in [competition.summary, competition.requirements_text, concept_text, message] if part)
    requested_stage = _infer_stage(current_stage, None, message, concept_text)
    philosophy_score, philosophy_warnings = _philosophy_alignment(combined_text, rules)
    weak_alignment = False
    if competition.requirements_text:
        required_keywords = [token for token in competition.requirements_text.split() if len(token) >= 2]
        weak_alignment = len(required_keywords) > 0 and sum(1 for token in required_keywords[:12] if token in combined_text) <= 1

    questions = _extract_questions(combined_text)
    options = [
        "Option A: 対象者を絞り、参加後の変化を明確にする企画に寄せる。",
        "Option B: 既存の地域資源を再編集し、運営負荷を抑えつつ差別化する。",
        "Option C: 実証規模を小さく始め、KPI を取りやすい設計にして採択後の伸びしろを残す。",
    ]
    if include_team_suggestions:
        options[2] = "Option C: 体制先行で実現可能性を上げ、兼務を抑えた進め方に寄せる。"

    summary_parts = [
        f"現在のステージは `{requested_stage}` を想定しています。",
        "企画の面白さは人が決める前提で、方向性は固定しすぎず複数案で整理します。",
    ]
    if weak_alignment:
        summary_parts.append("応募要件との接続がまだ弱いので、まず要件とのズレを埋める質問を優先します。")
    elif philosophy_warnings:
        summary_parts.append("面白さはある一方で、哲学面で確認したい論点があります。")
    else:
        summary_parts.append("企画の核は見え始めているので、差別化の言語化と実装条件の具体化を進められます。")

    next_points = _next_points(requested_stage, weak_alignment, include_team_suggestions)
    return _ChatAnalysis(
        stage=requested_stage,
        philosophy_warnings=philosophy_warnings,
        questions=questions,
        next_points=next_points,
        options=options,
        summary=" ".join(summary_parts),
        weak_alignment=weak_alignment,
    )


def _assistant_message_text(
    *,
    analysis: _ChatAnalysis,
    search_citations: list[CitationRead],
    team_variants: list[TeamVariantRead],
) -> str:
    lines = [
        "## 企画整理",
        analysis.summary,
        "",
        "## 改善オプション",
    ]
    for option in analysis.options:
        lines.append(f"- {option}")

    if analysis.questions:
        lines.extend(["", "## 確認したいこと"])
        for question in analysis.questions:
            lines.append(f"- {question}")

    if analysis.philosophy_warnings:
        lines.extend(["", "## Philosophy Warning"])
        for warning in analysis.philosophy_warnings[:3]:
            lines.append(f"- {warning}")

    if team_variants:
        lines.extend(["", "## チーム案"])
        for variant in team_variants[:2]:
            member_names = ", ".join(
                assignment.member_name for assignment in variant.assignments if assignment.member_name
            ) or "候補不足"
            lines.append(f"- {variant.title}: {member_names}")

    lines.extend(["", "## 次の論点"])
    for point in analysis.next_points:
        lines.append(f"- {point}")

    if search_citations:
        lines.extend(["", "## 根拠"])
        for citation in search_citations[:2]:
            lines.append(f"- {citation.file_name}: {citation.snippet}")

    return "\n".join(lines)


def chat_with_session(db: Session, *, session_id: UUID, payload: SessionChatRequest) -> SessionChatResponse:
    session = db.get(ProposalSession, session_id)
    if session is None:
        raise ValueError("session not found")

    competition, rules = _competition_and_rules(db, session.competition_id)
    user_message = ChatMessage(
        session_id=session.id,
        role="user",
        message_text=payload.message,
        citations_json=[],
    )
    db.add(user_message)
    db.flush()

    updated_concept = "\n\n".join(part for part in [session.concept_text, payload.message] if part).strip()
    search_response = search_knowledge(
        db,
        query=f"{competition.title} {updated_concept}",
        competition_id=competition.id,
        access_scope=payload.access_scope,
        top_k=payload.top_k_citations,
        actor_id=payload.actor_id,
    )
    requested_stage = _infer_stage(session.current_stage, payload.requested_stage, payload.message, updated_concept)
    analysis = _analysis_for_message(
        competition=competition,
        rules=rules,
        current_stage=requested_stage,
        message=payload.message,
        concept_text=updated_concept,
        include_team_suggestions=payload.include_team_suggestions or requested_stage == "teaming",
    )

    team_variants: list[TeamVariantRead] = []
    if payload.include_team_suggestions or requested_stage == "teaming":
        team_response = generate_team_suggestions(
            db,
            competition_id=competition.id,
            actor_id=payload.actor_id,
            access_scope=payload.access_scope,
            persist_result=False,
        )
        team_variants = team_response.variants

    assistant_text = _assistant_message_text(
        analysis=analysis,
        search_citations=search_response.citations,
        team_variants=team_variants,
    )
    assistant_message = ChatMessage(
        session_id=session.id,
        role="assistant",
        message_text=assistant_text,
        citations_json=jsonable_encoder([citation.model_dump() for citation in search_response.citations]),
    )
    db.add(assistant_message)

    session.current_stage = requested_stage
    session.concept_text = updated_concept
    session.direction_notes = "\n".join(analysis.next_points)
    session.updated_at = datetime.now(timezone.utc)
    db.flush()

    enqueue_audit_log(
        db,
        event_type="chat.generated",
        entity_type="proposal_session",
        entity_id=str(session.id),
        actor_id=payload.actor_id,
        payload={
            "competition_id": str(session.competition_id),
            "stage": session.current_stage,
            "question_count": len(analysis.questions),
            "warning_count": len(analysis.philosophy_warnings),
            "team_variants": len(team_variants),
            "fallback_used": search_response.fallback_used,
        },
    )

    return SessionChatResponse(
        session_id=session.id,
        current_stage=session.current_stage,
        assistant_message=_to_message_read(assistant_message),
        philosophy_warnings=analysis.philosophy_warnings,
        questions=analysis.questions,
        next_points=analysis.next_points,
        team_suggestions=team_variants,
        fallback_used=search_response.fallback_used,
    )

