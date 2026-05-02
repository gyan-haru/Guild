from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Competition, Evaluation, Member, PhilosophyRule
from app.schemas.evaluation import EvaluationRead, EvaluationRequest
from app.schemas.search import CitationRead
from app.services.audit import enqueue_audit_log
from app.services.embeddings import extract_tokens, keyword_overlap_score
from app.services.rag import search_knowledge

SKILL_GROUPS = {
    "planning": ["企画", "計画", "構想", "プロジェクト", "strategy", "planner"],
    "design": ["デザイン", "ui", "visual", "ブランド", "クリエイティブ"],
    "research": ["調査", "リサーチ", "分析", "ヒアリング", "research"],
    "pr": ["広報", "pr", "sns", "発信", "プロモーション"],
    "facilitation": ["ファシリ", "ワークショップ", "対話", "進行"],
    "operations": ["運営", "オペレーション", "事務局", "実行"],
    "video": ["映像", "動画", "撮影", "編集"],
}

DOMAIN_GROUPS = {
    "community": ["地域", "コミュニティ", "住民", "まちづくり"],
    "tourism": ["観光", "回遊", "旅行"],
    "education": ["教育", "学校", "学び"],
    "welfare": ["福祉", "ケア", "子育て"],
    "culture": ["文化", "芸術", "アート"],
}

RISK_KEYWORDS = {
    "critical": ["個人情報提供", "自動採用", "自動選考", "契約締結", "報酬未定"],
    "warning": ["無償", "成果保証", "短納期", "再委託禁止"],
}


def _round_score(value: float) -> Decimal:
    return Decimal(str(max(0.0, min(1.0, value)))).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _competition_text(competition: Competition) -> str:
    return "\n".join(
        part
        for part in [
            competition.title,
            competition.host,
            competition.category,
            competition.summary,
            competition.requirements_text,
        ]
        if part
    )


def _member_text(member: Member) -> str:
    values = [
        member.name,
        member.member_type,
        member.organization,
        " ".join(member.skills_json or []),
        " ".join(member.interests_json or []),
        member.experience_text,
    ]
    return "\n".join(part for part in values if part)


def _infer_groups(text: str, mapping: dict[str, list[str]]) -> list[str]:
    lowered = text.lower()
    return [name for name, keywords in mapping.items() if any(keyword.lower() in lowered for keyword in keywords)]


def _availability_score(member: Member) -> float:
    availability = member.availability_json or {}
    status = str(availability.get("status", "unknown")).lower()
    hours = availability.get("hours_per_week")
    status_score = {
        "available": 1.0,
        "partial": 0.65,
        "busy": 0.3,
        "unavailable": 0.0,
        "unknown": 0.45,
    }.get(status, 0.45)
    if isinstance(hours, int):
        if hours >= 10:
            hour_score = 1.0
        elif hours >= 5:
            hour_score = 0.7
        elif hours > 0:
            hour_score = 0.5
        else:
            hour_score = 0.2
    else:
        hour_score = 0.45
    return (status_score * 0.7) + (hour_score * 0.3)


def _deadline_score(competition: Competition) -> tuple[float, list[str]]:
    if competition.deadline_at is None:
        return 0.5, ["締切情報が不足しているため人手確認が必要です。"]

    now = datetime.now(timezone.utc)
    deadline = competition.deadline_at
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)
    days_left = (deadline - now).total_seconds() / 86400
    if days_left < 0:
        return 0.0, ["締切を過ぎている可能性があります。"]
    if days_left < 3:
        return 0.2, ["締切まで3日未満のため初期判断だけで進めるのは危険です。"]
    if days_left < 7:
        return 0.45, ["締切が近いため短期体制の確認が必要です。"]
    if days_left < 14:
        return 0.65, []
    if days_left < 30:
        return 0.85, []
    return 0.95, []


def _philosophy_alignment(text: str, rules: list[PhilosophyRule]) -> tuple[float, list[str]]:
    blockers: list[str] = []
    lowered = text.lower()
    score = 0.85 if rules else 0.7

    for severity, keywords in RISK_KEYWORDS.items():
        for keyword in keywords:
            if keyword.lower() in lowered:
                blockers.append(f"案件本文に `{keyword}` が含まれており、哲学・運用面の確認が必要です。")
                score -= 0.35 if severity == "critical" else 0.15

    for rule in rules:
        keywords = [token for token in extract_tokens(f"{rule.name} {rule.description}") if len(token) >= 2]
        overlap = [token for token in keywords if token.lower() in lowered]
        if overlap and rule.severity.lower() in {"high", "critical"}:
            blockers.append(f"哲学ルール `{rule.name}` と重なる論点 ({', '.join(overlap[:3])}) があります。")
            score -= 0.12

    return max(0.0, min(1.0, score)), blockers


def _skill_match(text: str, members: list[Member]) -> tuple[float, dict[str, list[str]]]:
    required_groups = _infer_groups(text, SKILL_GROUPS)
    if not required_groups:
        return 0.55, {}

    matched: dict[str, list[str]] = {}
    active_members = [member for member in members if member.is_active]
    for group in required_groups:
        group_keywords = SKILL_GROUPS[group]
        group_members = []
        for member in active_members:
            member_text = _member_text(member).lower()
            if any(keyword.lower() in member_text for keyword in group_keywords):
                group_members.append(member.name)
        if group_members:
            matched[group] = group_members

    return len(matched) / max(1, len(required_groups)), matched


def _track_record_match(text: str, members: list[Member]) -> float:
    active_members = [member for member in members if member.is_active]
    if not active_members:
        return 0.0
    scores = [keyword_overlap_score(text, _member_text(member)) for member in active_members]
    return max(scores) if scores else 0.0


def _capacity_fit(members: list[Member], matched_members: dict[str, list[str]]) -> float:
    active_members = [member for member in members if member.is_active]
    if not active_members:
        return 0.0

    prioritized_names = {name for names in matched_members.values() for name in names}
    prioritized_members = [member for member in active_members if member.name in prioritized_names] or active_members
    scores = sorted((_availability_score(member) for member in prioritized_members), reverse=True)
    top_scores = scores[:3] or scores
    return sum(top_scores) / max(1, len(top_scores))


def _strategic_fit(text: str, members: list[Member], competition: Competition) -> float:
    inferred_domains = set(_infer_groups(text, DOMAIN_GROUPS))
    if competition.category:
        inferred_domains.add(competition.category.lower())

    if not members:
        return 0.0
    if not inferred_domains:
        return 0.55

    member_matches = 0
    for member in members:
        member_text = _member_text(member).lower()
        if any(domain in member_text for domain in inferred_domains):
            member_matches += 1
    return min(1.0, member_matches / max(1, len(inferred_domains)))


def _build_explanation(
    *,
    competition: Competition,
    status: str,
    total_score: float,
    confidence: float,
    blockers: list[str],
    matched_members: dict[str, list[str]],
    citations: list[CitationRead],
    fallback_used: bool,
) -> str:
    parts = [
        f"案件 `{competition.title}` の初期評価は `{status}` です。",
        f"総合スコアは {total_score:.2f}、confidence は {confidence:.2f} です。",
    ]

    if matched_members:
        coverage = ", ".join(f"{group}: {', '.join(names[:2])}" for group, names in matched_members.items())
        parts.append(f"必要スキルに対して候補メンバーの一致が見られます ({coverage})。")
    else:
        parts.append("メンバーの一致根拠が弱く、スキル適合は人手確認が必要です。")

    if citations:
        top = citations[0]
        parts.append(f"主な根拠文書は `{top.file_name}` の該当箇所です。")
    else:
        parts.append("引用可能な文書根拠が少ないため断定は避けるべきです。")

    if blockers:
        parts.append("注意点: " + " / ".join(blockers[:3]))

    if fallback_used:
        parts.append("embedding は fallback モードで生成しているため、検索精度は本番接続時より保守的です。")

    return " ".join(parts)


def create_evaluation(
    db: Session,
    *,
    competition_id: UUID,
    request: EvaluationRequest,
) -> EvaluationRead:
    competition = db.get(Competition, competition_id)
    if competition is None:
        raise ValueError("competition not found")

    members = db.scalars(select(Member).where(Member.is_active.is_(True))).all()
    rules = db.scalars(select(PhilosophyRule).where(PhilosophyRule.is_active.is_(True))).all()
    competition_text = _competition_text(competition)

    search_query = " ".join(part for part in [competition.title, competition.summary, competition.requirements_text] if part)
    search_response = search_knowledge(
        db,
        query=search_query or competition.title,
        competition_id=competition.id,
        access_scope=request.access_scope,
        top_k=request.top_k_citations,
        actor_id=request.actor_id,
    )

    skill_match, matched_members = _skill_match(competition_text, members)
    track_record_match = _track_record_match(competition_text, members)
    capacity_fit = _capacity_fit(members, matched_members)
    deadline_feasibility, deadline_blockers = _deadline_score(competition)
    philosophy_alignment, philosophy_blockers = _philosophy_alignment(competition_text, rules)
    strategic_fit = _strategic_fit(competition_text, members, competition)

    breakdown = {
        "skill_match": round(skill_match, 4),
        "track_record_match": round(track_record_match, 4),
        "capacity_fit": round(capacity_fit, 4),
        "deadline_feasibility": round(deadline_feasibility, 4),
        "philosophy_alignment": round(philosophy_alignment, 4),
        "strategic_fit": round(strategic_fit, 4),
    }

    total_score = (
        (0.30 * skill_match)
        + (0.20 * track_record_match)
        + (0.15 * capacity_fit)
        + (0.10 * deadline_feasibility)
        + (0.15 * philosophy_alignment)
        + (0.10 * strategic_fit)
    )

    completeness = sum(
        1
        for value in [competition.title, competition.summary, competition.requirements_text, competition.deadline_at]
        if value
    ) / 4
    citation_factor = min(1.0, len(search_response.citations) / max(1, request.top_k_citations))
    member_factor = min(1.0, len(members) / 5)
    fallback_penalty = 0.15 if search_response.fallback_used else 0.0
    confidence = max(0.05, min(0.99, (0.45 * completeness) + (0.35 * citation_factor) + (0.20 * member_factor) - fallback_penalty))

    blockers = deadline_blockers + philosophy_blockers
    if total_score >= 0.72 and confidence >= 0.45 and not any("締切" in blocker for blocker in blockers):
        status = "applicable"
    elif total_score >= 0.45:
        status = "discuss"
    else:
        status = "not_recommended"

    if confidence < 0.35 and status == "applicable":
        status = "discuss"
        blockers.append("根拠文書が少ないため、人間レビュー前提で要検討に下げています。")

    if philosophy_alignment < 0.35 or deadline_feasibility <= 0.2:
        status = "not_recommended"

    if status == "applicable":
        recommended_next_action = "人間レビューに回し、候補メンバーへの打診可否を確認してください。"
    elif status == "discuss":
        recommended_next_action = "不足根拠と制約条件を確認し、必要なら追加資料を取り込んで再評価してください。"
    else:
        recommended_next_action = "応募判断を保留し、締切や哲学上の blocker を先に解消できるか確認してください。"

    explanation = _build_explanation(
        competition=competition,
        status=status,
        total_score=total_score,
        confidence=confidence,
        blockers=blockers,
        matched_members=matched_members,
        citations=search_response.citations,
        fallback_used=search_response.fallback_used,
    )

    evaluation = Evaluation(
        competition_id=competition.id,
        score=_round_score(total_score),
        status=status,
        score_breakdown_json=jsonable_encoder(breakdown),
        confidence=_round_score(confidence),
        summary=explanation,
        blockers_json=jsonable_encoder(blockers),
        citations_json=jsonable_encoder([citation.model_dump() for citation in search_response.citations]),
        recommended_next_action=recommended_next_action,
        created_by=request.actor_id or "system",
    )
    db.add(evaluation)
    db.flush()

    enqueue_audit_log(
        db,
        event_type="evaluation.created",
        entity_type="evaluation",
        entity_id=str(evaluation.id),
        actor_id=request.actor_id,
        payload={
            "competition_id": str(competition.id),
            "status": status,
            "score": float(evaluation.score),
            "confidence": float(evaluation.confidence),
            "fallback_used": search_response.fallback_used,
            "citations": len(search_response.citations),
        },
    )

    return EvaluationRead(
        id=evaluation.id,
        competition_id=evaluation.competition_id,
        score=float(evaluation.score),
        status=evaluation.status,
        explanation=evaluation.summary,
        confidence=float(evaluation.confidence),
        score_breakdown_json=evaluation.score_breakdown_json,
        blockers_json=evaluation.blockers_json,
        citations_json=[CitationRead.model_validate(item) for item in evaluation.citations_json],
        recommended_next_action=evaluation.recommended_next_action,
        created_by=evaluation.created_by,
        created_at=evaluation.created_at,
    )


def list_evaluations(
    db: Session,
    *,
    limit: int,
    offset: int,
    competition_id: Optional[UUID] = None,
    status: Optional[str] = None,
) -> tuple[list[EvaluationRead], int]:
    stmt = select(Evaluation)
    if competition_id:
        stmt = stmt.where(Evaluation.competition_id == competition_id)
    if status:
        stmt = stmt.where(Evaluation.status == status)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Evaluation.created_at.desc()).offset(offset).limit(limit)).all()
    items = [
        EvaluationRead(
            id=row.id,
            competition_id=row.competition_id,
            score=float(row.score),
            status=row.status,
            explanation=row.summary,
            confidence=float(row.confidence),
            score_breakdown_json=row.score_breakdown_json,
            blockers_json=row.blockers_json,
            citations_json=[CitationRead.model_validate(item) for item in row.citations_json],
            recommended_next_action=row.recommended_next_action,
            created_by=row.created_by,
            created_at=row.created_at,
        )
        for row in rows
    ]
    return items, total

