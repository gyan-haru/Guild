from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Competition, Evaluation, Member, MemberCollaborationNote, PhilosophyRule, TeamSuggestion
from app.schemas.search import CitationRead
from app.schemas.suggestion import RoleAssignmentRead, TeamSuggestionResponse, TeamVariantRead
from app.services.audit import enqueue_audit_log
from app.services.evaluations import (
    DOMAIN_GROUPS,
    SKILL_GROUPS,
    _availability_score,
    _competition_text,
    _infer_groups,
    _member_text,
    _philosophy_alignment,
)
from app.services.rag import search_knowledge

ROLE_DEFINITIONS = {
    "planner": {
        "label": "企画責任者",
        "keywords": ["企画", "コンセプト", "構想", "地域連携"],
        "member_types": ["planner", "director", "pm"],
        "always_include": True,
    },
    "pm": {
        "label": "PM / ディレクター",
        "keywords": ["進行", "PM", "ディレクション", "実施体制"],
        "member_types": ["pm", "director", "planner"],
        "always_include": True,
    },
    "design": {
        "label": "デザイン",
        "keywords": ["デザイン", "ビジュアル", "クリエイティブ", "冊子"],
        "member_types": ["designer", "creative"],
        "always_include": False,
    },
    "pr": {
        "label": "広報 / PR",
        "keywords": ["広報", "PR", "SNS", "発信", "広報設計"],
        "member_types": ["pr", "marketer", "designer"],
        "always_include": False,
    },
    "research": {
        "label": "リサーチ",
        "keywords": ["調査", "リサーチ", "分析", "ヒアリング"],
        "member_types": ["researcher", "planner", "pm"],
        "always_include": True,
    },
    "facilitation": {
        "label": "ファシリテーション",
        "keywords": ["ワークショップ", "対話", "ファシリ", "参加型"],
        "member_types": ["facilitator", "planner", "pm"],
        "always_include": False,
    },
    "operations": {
        "label": "実行オペレーション",
        "keywords": ["運営", "事務局", "オペレーション", "実施"],
        "member_types": ["operations", "pm", "coordinator"],
        "always_include": True,
    },
    "video": {
        "label": "映像 / 撮影",
        "keywords": ["映像", "動画", "撮影", "配信"],
        "member_types": ["videographer", "creative"],
        "always_include": False,
    },
}

VARIANT_STRATEGIES = {
    "stable": {
        "title": "安定実行型",
        "role_fit_weight": 0.40,
        "availability_weight": 0.25,
        "compatibility_weight": 0.25,
        "domain_weight": 0.10,
        "max_roles_per_member": 1,
    },
    "concept_first": {
        "title": "企画先行型",
        "role_fit_weight": 0.50,
        "availability_weight": 0.15,
        "compatibility_weight": 0.15,
        "domain_weight": 0.20,
        "max_roles_per_member": 1,
    },
    "lean": {
        "title": "最小構成型",
        "role_fit_weight": 0.40,
        "availability_weight": 0.20,
        "compatibility_weight": 0.15,
        "domain_weight": 0.25,
        "max_roles_per_member": 2,
    },
}


@dataclass
class _CandidateScore:
    member: Member
    role_key: str
    role_label: str
    role_fit_score: float
    availability_score: float
    domain_score: float
    philosophy_warning: Optional[str]
    excluded: bool
    rationale: str


def _role_requirements(competition: Competition) -> list[str]:
    text = _competition_text(competition)
    required = [role_key for role_key, meta in ROLE_DEFINITIONS.items() if meta["always_include"]]
    lowered = text.lower()
    for role_key, meta in ROLE_DEFINITIONS.items():
        if any(keyword.lower() in lowered for keyword in meta["keywords"]):
            if role_key not in required:
                required.append(role_key)
    return required


def _role_fit_score(role_key: str, competition_text: str, member: Member) -> float:
    role_meta = ROLE_DEFINITIONS[role_key]
    member_text = _member_text(member).lower()
    competition_lowered = competition_text.lower()
    keyword_hits = sum(1 for keyword in role_meta["keywords"] if keyword.lower() in member_text)
    type_bonus = 1.0 if member.member_type.lower() in role_meta["member_types"] else 0.55
    competition_bonus = 1.0 if any(keyword.lower() in competition_lowered for keyword in role_meta["keywords"]) else 0.65
    keyword_score = min(1.0, keyword_hits / max(1, len(role_meta["keywords"]) / 2))
    return (0.55 * keyword_score) + (0.25 * type_bonus) + (0.20 * competition_bonus)


def _domain_score(competition_text: str, member: Member) -> float:
    inferred_domains = _infer_groups(competition_text, DOMAIN_GROUPS)
    if not inferred_domains:
        return 0.55
    member_text = _member_text(member).lower()
    matches = sum(1 for domain in inferred_domains if domain in member_text)
    return min(1.0, max(0.0, matches / max(1, len(inferred_domains))))


def _member_philosophy_status(member: Member, rules: list[PhilosophyRule]) -> tuple[bool, Optional[str]]:
    alignment, warnings = _philosophy_alignment(_member_text(member), rules)
    if alignment < 0.35:
        return True, warnings[0] if warnings else "哲学整合性が低いため候補から外しました。"
    if warnings:
        return False, warnings[0]
    return False, None


def _compatibility_lookup(db: Session, member_ids: list[UUID]) -> dict[tuple[UUID, UUID], float]:
    if not member_ids:
        return {}
    stmt = select(MemberCollaborationNote).where(
        MemberCollaborationNote.member_id.in_(member_ids),
        MemberCollaborationNote.partner_member_id.in_(member_ids),
        MemberCollaborationNote.note_type.in_(["compatibility", "pairing", "collaboration"]),
    )
    notes = db.scalars(stmt).all()
    lookup: dict[tuple[UUID, UUID], float] = {}
    for note in notes:
        if note.partner_member_id is None:
            continue
        pair = tuple(sorted((note.member_id, note.partner_member_id), key=str))
        value = float(note.score) if note.score is not None else 0.5
        if pair in lookup:
            lookup[pair] = (lookup[pair] + value) / 2
        else:
            lookup[pair] = value
    return lookup


def _pair_compatibility(lookup: dict[tuple[UUID, UUID], float], left: UUID, right: UUID) -> float:
    if left == right:
        return 0.2
    return lookup.get(tuple(sorted((left, right), key=str)), 0.5)


def _candidate_pool(
    db: Session,
    *,
    competition: Competition,
    rules: list[PhilosophyRule],
) -> dict[str, list[_CandidateScore]]:
    competition_text = _competition_text(competition)
    active_members = db.scalars(select(Member).where(Member.is_active.is_(True))).all()
    pool: dict[str, list[_CandidateScore]] = {}
    for role_key in _role_requirements(competition):
        role_label = ROLE_DEFINITIONS[role_key]["label"]
        candidates: list[_CandidateScore] = []
        for member in active_members:
            availability_score = _availability_score(member)
            excluded, philosophy_warning = _member_philosophy_status(member, rules)
            role_fit = _role_fit_score(role_key, competition_text, member)
            domain_score = _domain_score(competition_text, member)
            if availability_score < 0.20:
                excluded = True
                philosophy_warning = philosophy_warning or "稼働余力が低いため候補から外しました。"
            rationale = f"{role_label} に必要な要素と `{member.name}` のスキル・実績の一致度をもとに算出しています。"
            candidates.append(
                _CandidateScore(
                    member=member,
                    role_key=role_key,
                    role_label=role_label,
                    role_fit_score=round(role_fit, 4),
                    availability_score=round(availability_score, 4),
                    domain_score=round(domain_score, 4),
                    philosophy_warning=philosophy_warning,
                    excluded=excluded,
                    rationale=rationale,
                )
            )
        pool[role_key] = sorted(
            candidates,
            key=lambda item: (item.excluded, -(item.role_fit_score + item.availability_score + item.domain_score)),
        )
    return pool


def _latest_evaluation(db: Session, competition_id: UUID) -> Optional[Evaluation]:
    stmt = (
        select(Evaluation)
        .where(Evaluation.competition_id == competition_id)
        .order_by(Evaluation.created_at.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def _role_assignment_to_schema(candidate: _CandidateScore, compatibility_score: float, final_score: float) -> RoleAssignmentRead:
    return RoleAssignmentRead(
        role_key=candidate.role_key,
        role_label=candidate.role_label,
        member_id=candidate.member.id,
        member_name=candidate.member.name,
        organization=candidate.member.organization,
        availability_score=round(candidate.availability_score, 4),
        compatibility_score=round(compatibility_score, 4),
        role_fit_score=round(candidate.role_fit_score, 4),
        final_score=round(final_score, 4),
        rationale=candidate.rationale,
        philosophy_warning=candidate.philosophy_warning,
    )


def _build_variant(
    *,
    variant_key: str,
    competition: Competition,
    required_roles: list[str],
    candidate_pool: dict[str, list[_CandidateScore]],
    compatibility_lookup: dict[tuple[UUID, UUID], float],
) -> TeamVariantRead:
    strategy = VARIANT_STRATEGIES[variant_key]
    usage_count: dict[UUID, int] = {}
    assignments: list[RoleAssignmentRead] = []
    warnings: list[str] = []
    missing_roles: list[str] = []

    for role_key in required_roles:
        candidates = candidate_pool.get(role_key, [])
        selected_candidate: Optional[_CandidateScore] = None
        selected_final_score = 0.0
        selected_compatibility = 0.5

        for candidate in candidates:
            if candidate.excluded:
                continue
            current_usage = usage_count.get(candidate.member.id, 0)
            if current_usage >= strategy["max_roles_per_member"]:
                continue

            pair_scores = [
                _pair_compatibility(compatibility_lookup, candidate.member.id, assignment.member_id)
                for assignment in assignments
                if assignment.member_id is not None
            ]
            compatibility_score = sum(pair_scores) / len(pair_scores) if pair_scores else 0.5
            final_score = (
                strategy["role_fit_weight"] * candidate.role_fit_score
                + strategy["availability_weight"] * candidate.availability_score
                + strategy["compatibility_weight"] * compatibility_score
                + strategy["domain_weight"] * candidate.domain_score
            )
            if variant_key != "lean" and current_usage > 0:
                final_score -= 0.15
            if selected_candidate is None or final_score > selected_final_score:
                selected_candidate = candidate
                selected_final_score = final_score
                selected_compatibility = compatibility_score

        if selected_candidate is None:
            missing_roles.append(ROLE_DEFINITIONS[role_key]["label"])
            warnings.append(f"{ROLE_DEFINITIONS[role_key]['label']} に適した候補が不足しています。")
            continue

        usage_count[selected_candidate.member.id] = usage_count.get(selected_candidate.member.id, 0) + 1
        assignments.append(
            _role_assignment_to_schema(
                selected_candidate,
                compatibility_score=selected_compatibility,
                final_score=selected_final_score,
            )
        )
        if selected_candidate.philosophy_warning:
            warnings.append(f"{selected_candidate.member.name}: {selected_candidate.philosophy_warning}")

    avg_score = sum(item.final_score for item in assignments) / max(1, len(assignments))
    if missing_roles:
        avg_score -= 0.12 * len(missing_roles)
    if len({item.member_id for item in assignments if item.member_id}) < len(assignments):
        warnings.append("同一人物が複数ロールを兼務しています。")
    if not assignments:
        warnings.append("候補メンバーが見つからないため、まずメンバー情報か協働ノートを補充してください。")

    risk_comments: list[str] = []
    if any(item.availability_score < 0.45 for item in assignments):
        risk_comments.append("稼働に余裕が少ない候補が含まれます。")
    if any(item.compatibility_score < 0.45 for item in assignments):
        risk_comments.append("相性スコアが弱い組み合わせが含まれます。")
    if not risk_comments:
        risk_comments.append("人間レビュー前提で、声がけ順序と兼務可否を確認してください。")

    summary = f"{competition.title} に対して `{strategy['title']}` の観点で組んだ候補チーム案です。"
    return TeamVariantRead(
        variant_key=variant_key,
        title=strategy["title"],
        summary=summary,
        team_score=round(max(0.0, min(1.0, avg_score)), 4),
        assignments=assignments,
        missing_roles=missing_roles,
        warnings=list(dict.fromkeys(warnings)),
        risk_comments=risk_comments,
    )


def generate_team_suggestions(
    db: Session,
    *,
    competition_id: UUID,
    project_id: Optional[UUID] = None,
    actor_id: Optional[str] = None,
    access_scope: str = "community",
    persist_result: bool = True,
) -> TeamSuggestionResponse:
    competition = db.get(Competition, competition_id)
    if competition is None:
        raise ValueError("competition not found")

    rules = db.scalars(select(PhilosophyRule).where(PhilosophyRule.is_active.is_(True))).all()
    required_roles = _role_requirements(competition)
    candidate_pool = _candidate_pool(db, competition=competition, rules=rules)
    compatibility_lookup = _compatibility_lookup(
        db,
        member_ids=[candidate.member.id for candidates in candidate_pool.values() for candidate in candidates],
    )
    variants = [
        _build_variant(
            variant_key=variant_key,
            competition=competition,
            required_roles=required_roles,
            candidate_pool=candidate_pool,
            compatibility_lookup=compatibility_lookup,
        )
        for variant_key in VARIANT_STRATEGIES
    ]

    search_response = search_knowledge(
        db,
        query=f"{competition.title} {competition.summary or ''} {competition.requirements_text or ''}",
        competition_id=competition.id,
        access_scope=access_scope,
        top_k=3,
        actor_id=actor_id,
    )
    latest_evaluation = _latest_evaluation(db, competition.id)
    version_no = (db.scalar(select(func.max(TeamSuggestion.version_no)).where(TeamSuggestion.competition_id == competition.id)) or 0) + 1
    now = datetime.now(timezone.utc)
    suggestion_id = None

    response = TeamSuggestionResponse(
        suggestion_id=None,
        competition_id=competition.id,
        evaluation_id=latest_evaluation.id if latest_evaluation else None,
        version_no=version_no,
        generated_at=now,
        required_roles=[ROLE_DEFINITIONS[role]["label"] for role in required_roles],
        variants=variants,
        citations=search_response.citations,
    )

    if persist_result:
        record = TeamSuggestion(
            competition_id=competition.id,
            evaluation_id=latest_evaluation.id if latest_evaluation else None,
            project_id=project_id,
            version_no=version_no,
            suggestion_json=jsonable_encoder(response.model_dump()),
            summary=" / ".join(f"{variant.title}: {variant.team_score:.2f}" for variant in variants),
        )
        db.add(record)
        db.flush()
        suggestion_id = record.id
        enqueue_audit_log(
            db,
            event_type="suggestion.created",
            entity_type="team_suggestion",
            entity_id=str(record.id),
            actor_id=actor_id,
            payload={
                "competition_id": str(competition.id),
                "project_id": str(project_id) if project_id else None,
                "version_no": version_no,
                "variant_count": len(variants),
            },
        )
        response.suggestion_id = suggestion_id

    return response
