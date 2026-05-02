from __future__ import annotations

import re
import string
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    ChatMessage,
    Competition,
    Evaluation,
    Member,
    ProposalDocument,
    ProposalSession,
    TeamSuggestion,
)
from app.schemas.proposal import ProposalDocumentRead, ProposalGenerateRequest, ProposalSectionRead
from app.schemas.search import CitationRead
from app.schemas.suggestion import TeamSuggestionResponse, TeamVariantRead
from app.services.audit import enqueue_audit_log
from app.services.evaluations import _competition_text, _infer_groups, DOMAIN_GROUPS
from app.services.rag import search_knowledge
from app.services.storage import save_proposal_bundle
from app.services.team_suggestions import generate_team_suggestions

EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
PHONE_PATTERN = re.compile(r"(?:\+?\d[\d\-() ]{8,}\d)")

SECTION_TITLES = [
    ("background", "背景と課題"),
    ("purpose", "提案目的"),
    ("execution", "実施内容"),
    ("team", "実施体制"),
    ("schedule", "スケジュール"),
    ("kpi", "KPI"),
    ("risk", "リスク管理"),
    ("track_record", "類似実績"),
    ("budget", "予算骨子"),
]


@dataclass
class _ProposalContext:
    competition: Competition
    session: ProposalSession
    evaluation: Optional[Evaluation]
    team_suggestion_id: Optional[UUID]
    team_response: TeamSuggestionResponse
    selected_variant: Optional[TeamVariantRead]
    search_citations: list[CitationRead]
    all_citations: list[CitationRead]
    fallback_used: bool
    member_by_id: dict[UUID, Member]
    active_members: list[Member]


def _latest_evaluation(db: Session, competition_id: UUID) -> Optional[Evaluation]:
    stmt = (
        select(Evaluation)
        .where(Evaluation.competition_id == competition_id)
        .order_by(Evaluation.created_at.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def _latest_team_suggestion(db: Session, competition_id: UUID) -> tuple[Optional[TeamSuggestion], Optional[TeamSuggestionResponse]]:
    stmt = (
        select(TeamSuggestion)
        .where(TeamSuggestion.competition_id == competition_id)
        .order_by(TeamSuggestion.created_at.desc())
        .limit(1)
    )
    record = db.scalar(stmt)
    if record is None:
        return None, None
    try:
        response = TeamSuggestionResponse.model_validate(record.suggestion_json)
        response.suggestion_id = record.id
        return record, response
    except Exception:
        return record, None


def _dedupe_citations(*groups: list[CitationRead]) -> list[CitationRead]:
    deduped: dict[str, CitationRead] = {}
    for group in groups:
        for citation in group:
            current = deduped.get(citation.citation_id)
            if current is None or citation.score > current.score:
                deduped[citation.citation_id] = citation
    return sorted(deduped.values(), key=lambda item: item.score, reverse=True)


def _selected_variant(team_response: TeamSuggestionResponse) -> Optional[TeamVariantRead]:
    if not team_response.variants:
        return None
    return sorted(team_response.variants, key=lambda item: (len(item.missing_roles), -item.team_score))[0]


def _mask_alias(index: int) -> str:
    if index < len(string.ascii_uppercase):
        suffix = string.ascii_uppercase[index]
    else:
        suffix = str(index + 1)
    return f"コミュニティメンバー{suffix}"


def _truncate(text: Optional[str], max_chars: int = 120) -> str:
    normalized = re.sub(r"\s+", " ", (text or "")).strip()
    if len(normalized) <= max_chars:
        return normalized
    return normalized[: max_chars - 1].rstrip() + "…"


def _extract_key_sentences(text: Optional[str], max_items: int = 3) -> list[str]:
    normalized = re.sub(r"\s+", " ", (text or "")).strip()
    if not normalized:
        return []
    parts = [item.strip() for item in re.split(r"[。.!?\n]+", normalized) if item.strip()]
    return parts[:max_items]


def _context_for_generation(db: Session, *, competition_id: UUID, request: ProposalGenerateRequest) -> _ProposalContext:
    competition = db.get(Competition, competition_id)
    if competition is None:
        raise ValueError("competition not found")

    session = db.get(ProposalSession, request.session_id)
    if session is None:
        raise ValueError("session not found")
    if session.competition_id != competition_id:
        raise ValueError("session does not belong to competition")

    evaluation = _latest_evaluation(db, competition_id)
    suggestion_record, suggestion_response = _latest_team_suggestion(db, competition_id)
    if suggestion_response is None:
        suggestion_response = generate_team_suggestions(
            db,
            competition_id=competition_id,
            actor_id=request.actor_id,
            access_scope=request.access_scope,
            persist_result=False,
        )

    query = " ".join(
        part
        for part in [
            competition.title,
            competition.summary,
            competition.requirements_text,
            session.concept_text,
            session.direction_notes,
        ]
        if part
    )
    search_response = search_knowledge(
        db,
        query=query or competition.title,
        competition_id=competition_id,
        access_scope=request.access_scope,
        top_k=request.top_k_citations,
        actor_id=request.actor_id,
    )

    evaluation_citations = [CitationRead.model_validate(item) for item in (evaluation.citations_json if evaluation else [])]
    all_citations = _dedupe_citations(search_response.citations, evaluation_citations, suggestion_response.citations)

    selected_variant = _selected_variant(suggestion_response)
    member_ids = [
        assignment.member_id
        for assignment in (selected_variant.assignments if selected_variant else [])
        if assignment.member_id is not None
    ]
    active_members = db.scalars(select(Member).where(Member.is_active.is_(True)).order_by(Member.name.asc())).all()
    member_by_id = {
        member.id: member
        for member in active_members
        if not member_ids or member.id in set(member_ids)
    }

    return _ProposalContext(
        competition=competition,
        session=session,
        evaluation=evaluation,
        team_suggestion_id=suggestion_record.id if suggestion_record else suggestion_response.suggestion_id,
        team_response=suggestion_response,
        selected_variant=selected_variant,
        search_citations=search_response.citations,
        all_citations=all_citations[: request.top_k_citations],
        fallback_used=search_response.fallback_used,
        member_by_id=member_by_id,
        active_members=active_members,
    )


def _section(section_key: str, title: str, body_markdown: str, input_summary: list[str], citations: list[CitationRead]) -> ProposalSectionRead:
    return ProposalSectionRead(
        section_key=section_key,
        title=title,
        body_markdown=body_markdown.strip(),
        input_summary=input_summary,
        citations=citations,
    )


def _background_section(context: _ProposalContext) -> ProposalSectionRead:
    competition = context.competition
    citations = context.all_citations[:2]
    challenge_sentences = _extract_key_sentences(competition.summary or competition.requirements_text, max_items=2)

    lines = []
    if challenge_sentences:
        lines.append(f"{competition.host} による `{competition.title}` では、" + " / ".join(challenge_sentences) + " を重要論点として扱っています。")
    else:
        lines.append(f"`{competition.title}` は、地域課題に対して具体的な実施計画と体制提示を求める案件です。")
    if competition.requirements_text:
        lines.append("現時点の要件読解では、協働体制、実施の具体性、成果指標の明確さが採択判断に影響しやすいと整理しました。")
    if citations:
        lines.append(f"主な根拠は `{citations[0].file_name}` にある要件記述です。")
    else:
        lines.append("引用可能な添付文書が十分ではないため、本文読解ベースの暫定整理として扱います。")

    return _section(
        "background",
        "背景と課題",
        "\n\n".join(lines),
        [
            f"competition.summary: {_truncate(competition.summary, 90) or '未設定'}",
            f"competition.requirements_text: {_truncate(competition.requirements_text, 90) or '未設定'}",
            f"search citations: {', '.join(citation.file_name for citation in citations) or 'なし'}",
        ],
        citations,
    )


def _purpose_section(context: _ProposalContext) -> ProposalSectionRead:
    competition = context.competition
    session = context.session
    evaluation = context.evaluation
    citations = context.all_citations[:1]

    lines = []
    if session.concept_text:
        lines.append(f"本提案は、{_truncate(session.concept_text, 160)} を核に据えます。")
    else:
        lines.append("本提案は、案件要件に沿って地域課題に対する実行可能な初動プランを提示することを目的とします。")

    if evaluation:
        lines.append(
            f"初期評価は `{evaluation.status}` で、score {float(evaluation.score):.2f} / confidence {float(evaluation.confidence):.2f} を踏まえ、強みを伸ばしつつ弱い論点を先回りで補う設計を目指します。"
        )
    else:
        lines.append("評価結果が未保存のため、目的設定は案件本文と対話セッションの内容を基準にした暫定版です。")

    lines.append(f"特に `{competition.title}` では、実施意義を明快にしつつ、応募後の運営負荷を現実的な範囲に収めることを重視します。")

    return _section(
        "purpose",
        "提案目的",
        "\n\n".join(lines),
        [
            f"session.concept_text: {_truncate(session.concept_text, 100) or '未設定'}",
            f"session.direction_notes: {_truncate(session.direction_notes, 90) or '未設定'}",
            f"evaluation: {evaluation.status if evaluation else '未生成'}",
        ],
        citations,
    )


def _execution_section(context: _ProposalContext) -> ProposalSectionRead:
    session = context.session
    competition = context.competition
    citations = context.all_citations[:2]
    concept_sentences = _extract_key_sentences(session.concept_text or session.direction_notes or competition.summary, max_items=2)

    lines = [
        "1. **要件再整理と実施設計**: 公募要件と現場条件を突き合わせ、対象者、参加導線、協働先の役割を確定します。",
        "2. **小さく試す実証フェーズ**: 本番前に小規模な導入または試行を置き、運営負荷と反応を確認します。",
        "3. **実施と改善**: 実施後に定量・定性の両面で振り返り、次回展開につなげる改善点まで整理します。",
    ]
    if concept_sentences:
        lines.insert(0, "企画の芯として、" + " / ".join(concept_sentences) + " を実施設計に反映します。")
    if _infer_groups(_competition_text(competition), DOMAIN_GROUPS):
        lines.append("地域性や対象者属性に応じて、協働先と広報導線を案件ごとに最適化します。")

    return _section(
        "execution",
        "実施内容",
        "\n".join(lines),
        [
            f"session.concept_text: {_truncate(session.concept_text, 110) or '未設定'}",
            f"competition.category: {competition.category or '未設定'}",
            f"search citations: {', '.join(citation.file_name for citation in citations) or 'なし'}",
        ],
        citations,
    )


def _team_section(context: _ProposalContext) -> ProposalSectionRead:
    selected_variant = context.selected_variant
    citations = context.team_response.citations[:2]
    if selected_variant is None or not selected_variant.assignments:
        body = (
            "現時点では候補体制の確定に必要な情報が不足しています。\n\n"
            "- 企画責任者\n"
            "- PM / ディレクション\n"
            "- 実行運営\n\n"
            "を最低限の必須役割として先に確保し、残りは案件特性に応じて追加する前提です。"
        )
        return _section(
            "team",
            "実施体制",
            body,
            [
                "team suggestion: 候補不足または未生成",
                "required roles: 企画責任者 / PM / 実行運営",
            ],
            citations,
        )

    lines = [f"主たる体制案は `{selected_variant.title}` を採用します。"]
    for assignment in selected_variant.assignments:
        role_line = f"- **{assignment.role_label}**: {assignment.member_name}"
        if assignment.organization:
            role_line += f"（{assignment.organization}）"
        role_line += f" / role fit {assignment.role_fit_score:.2f} / availability {assignment.availability_score:.2f}"
        lines.append(role_line)
    if selected_variant.missing_roles:
        lines.append("")
        lines.append("不足役割: " + " / ".join(selected_variant.missing_roles))
    if selected_variant.risk_comments:
        lines.append("")
        lines.append("体制上の注意: " + " / ".join(selected_variant.risk_comments[:2]))

    return _section(
        "team",
        "実施体制",
        "\n".join(lines),
        [
            f"team variant: {selected_variant.variant_key}",
            f"team score: {selected_variant.team_score:.2f}",
            "assignments: " + ", ".join(
                f"{assignment.role_label}={assignment.member_name}" for assignment in selected_variant.assignments
            ),
        ],
        citations,
    )


def _schedule_section(context: _ProposalContext) -> ProposalSectionRead:
    selected_variant = context.selected_variant
    includes_research = bool(selected_variant and any(item.role_key == "research" for item in selected_variant.assignments))
    includes_pr = bool(selected_variant and any(item.role_key == "pr" for item in selected_variant.assignments))

    phases = [
        ("Month 1", "要件整理 / 詳細設計", "対象者定義、協働先調整、実施導線の確定"),
        ("Month 2", "準備 / 試行", "試行版の実施、運営負荷の確認、修正反映"),
        ("Month 3", "本実施", "告知、参加導線運用、本番実施"),
        ("Month 4", "効果測定 / 報告", "KPI 集計、改善点整理、次回提案への接続"),
    ]
    if includes_research:
        phases[0] = ("Month 1", "要件整理 / リサーチ", "対象者ヒアリング、課題仮説整理、協働先調整")
    if includes_pr:
        phases[1] = ("Month 2", "準備 / 告知設計", "試行版の検証、告知導線設計、募集素材準備")

    lines = ["| フェーズ | 主目的 | 主な内容 |", "| --- | --- | --- |"]
    for phase, purpose, detail in phases:
        lines.append(f"| {phase} | {purpose} | {detail} |")

    return _section(
        "schedule",
        "スケジュール",
        "\n".join(lines),
        [
            f"session.stage: {context.session.current_stage}",
            f"team roles considered: {', '.join(item.role_key for item in (selected_variant.assignments if selected_variant else [])) or 'なし'}",
        ],
        context.all_citations[:1],
    )


def _kpi_section(context: _ProposalContext) -> ProposalSectionRead:
    competition_text = _competition_text(context.competition)
    inferred_domains = _infer_groups(competition_text, DOMAIN_GROUPS)
    kpis = [
        "- 参加者または接点数: 実施対象に応じて到達人数を記録する",
        "- 協働先数: 連携した事業者・団体・住民組織の数を追う",
        "- 実施後アクション率: 再参加、回遊、問い合わせなど次の行動を確認する",
    ]
    if "tourism" in inferred_domains:
        kpis[2] = "- 回遊率または再訪意向: 参加後の回遊行動や再訪意向を把握する"
    elif "education" in inferred_domains:
        kpis[2] = "- 学びの定着指標: 参加後アンケートや継続参加率を確認する"
    if context.selected_variant and any(item.role_key == "pr" for item in context.selected_variant.assignments):
        kpis.append("- 発信到達数: SNS や告知媒体の到達数を補助指標として記録する")

    return _section(
        "kpi",
        "KPI",
        "\n".join(kpis),
        [
            f"competition domain hints: {', '.join(inferred_domains) or 'なし'}",
            f"evaluation breakdown: {context.evaluation.score_breakdown_json if context.evaluation else '未生成'}",
        ],
        context.all_citations[:1],
    )


def _risk_section(context: _ProposalContext) -> ProposalSectionRead:
    blockers = list(context.evaluation.blockers_json if context.evaluation else [])
    warnings = list(context.selected_variant.warnings if context.selected_variant else [])
    risk_lines = []

    for risk in blockers[:3]:
        risk_lines.append(f"- **要件・方針リスク**: {risk} 対応として、提出前に要件整合レビューを入れます。")
    for warning in warnings[:2]:
        risk_lines.append(f"- **体制リスク**: {warning} 対応として、兼務可否と代替候補の確認を先に行います。")
    if context.fallback_used:
        risk_lines.append("- **根拠精度リスク**: embedding が fallback モードのため、引用の再確認を前提に扱います。")
    if not risk_lines:
        risk_lines.append("- **実行リスク**: 企画の面白さと実施負荷のバランスが崩れないよう、試行フェーズで検証します。")

    return _section(
        "risk",
        "リスク管理",
        "\n".join(risk_lines),
        [
            f"evaluation blockers: {len(blockers)}",
            f"team warnings: {len(warnings)}",
            f"fallback_used: {context.fallback_used}",
        ],
        context.all_citations[:2],
    )


def _track_record_section(context: _ProposalContext) -> ProposalSectionRead:
    selected_variant = context.selected_variant
    lines = []
    summaries = []
    if selected_variant:
        for assignment in selected_variant.assignments[:3]:
            if assignment.member_id is None:
                continue
            member = context.member_by_id.get(assignment.member_id)
            if member is None:
                continue
            experience = _truncate(member.experience_text, 120) or f"{assignment.role_label} に関連する実績情報は要追記"
            summaries.append(f"- {member.name}: {experience}")

    if summaries:
        lines.extend(summaries)
        lines.append("")
        lines.append("上記は初稿時点の整理であり、提出版では案件に近い実績だけを選び直して強調します。")
    else:
        lines.append("現時点では類似実績の詳細整理が不足しています。提出前に候補メンバーの関連事例を補記してください。")

    return _section(
        "track_record",
        "類似実績",
        "\n".join(lines),
        [
            "member experience_text: 実施体制候補のプロフィールを参照",
            f"selected team variant: {selected_variant.variant_key if selected_variant else '未確定'}",
        ],
        [],
    )


def _normalized_budget_ratios(selected_variant: Optional[TeamVariantRead]) -> list[tuple[str, int]]:
    categories = {
        "企画・PM": 22,
        "調査・設計": 16,
        "制作・広報": 14,
        "運営実施": 26,
        "効果測定・報告": 12,
        "予備費": 10,
    }
    if selected_variant:
        role_keys = {assignment.role_key for assignment in selected_variant.assignments}
        if "research" in role_keys:
            categories["調査・設計"] += 4
            categories["予備費"] -= 2
            categories["運営実施"] -= 2
        if {"design", "pr", "video"} & role_keys:
            categories["制作・広報"] += 4
            categories["企画・PM"] -= 2
            categories["予備費"] -= 2

    total = sum(categories.values())
    normalized = [(name, round((value / total) * 100)) for name, value in categories.items()]
    delta = 100 - sum(value for _, value in normalized)
    if delta:
        first_name, first_value = normalized[0]
        normalized[0] = (first_name, first_value + delta)
    return normalized


def _budget_section(context: _ProposalContext) -> ProposalSectionRead:
    ratios = _normalized_budget_ratios(context.selected_variant)
    lines = ["| 費目 | 目安配分 | 補足 |", "| --- | --- | --- |"]
    for name, ratio in ratios:
        note = {
            "企画・PM": "全体設計、調整、進行管理",
            "調査・設計": "対象理解、要件整理、施策設計",
            "制作・広報": "制作物、告知、記録",
            "運営実施": "現場運営、実施体制、事務局対応",
            "効果測定・報告": "KPI 集計、レポート、振り返り",
            "予備費": "不確定要素への調整枠",
        }[name]
        lines.append(f"| {name} | {ratio}% | {note} |")

    return _section(
        "budget",
        "予算骨子",
        "\n".join(lines),
        [
            f"selected roles: {', '.join(assignment.role_key for assignment in (context.selected_variant.assignments if context.selected_variant else [])) or 'なし'}",
            "budget style: 金額未確定のため配分比率で表現",
        ],
        context.all_citations[:1],
    )


def _build_sections(context: _ProposalContext) -> list[ProposalSectionRead]:
    builders = {
        "background": _background_section,
        "purpose": _purpose_section,
        "execution": _execution_section,
        "team": _team_section,
        "schedule": _schedule_section,
        "kpi": _kpi_section,
        "risk": _risk_section,
        "track_record": _track_record_section,
        "budget": _budget_section,
    }
    return [builders[key](context) for key, _title in SECTION_TITLES]


def _draft_summary(context: _ProposalContext, version_no: int) -> str:
    status = context.evaluation.status if context.evaluation else "draft_only"
    variant = context.selected_variant.title if context.selected_variant else "体制要確認"
    return (
        f"{context.competition.title} の提案書ドラフト v{version_no}。"
        f" 評価 {status} と体制案 `{variant}` を踏まえて Markdown で初稿化しました。"
    )


def _render_markdown(context: _ProposalContext, sections: list[ProposalSectionRead], version_no: int) -> str:
    header = [
        f"# {context.competition.title} 提案書ドラフト",
        "",
        f"- session: {context.session.title}",
        f"- version: v{version_no:03d}",
        f"- generated_at: {datetime.now(timezone.utc).isoformat()}",
        "",
    ]
    body = []
    for index, section in enumerate(sections, start=1):
        body.append(f"## {index}. {section.title}")
        body.append("")
        body.append(section.body_markdown)
        body.append("")
    return "\n".join(header + body).strip() + "\n"


def _collect_aliases(markdown_content: str, sections: list[ProposalSectionRead], active_members: list[Member], preferred_names: list[str]) -> tuple[dict[str, str], list[dict[str, str]]]:
    combined_text = "\n".join(
        [
            markdown_content,
            *[section.body_markdown for section in sections],
            *["\n".join(section.input_summary) for section in sections],
            *[citation.snippet for section in sections for citation in section.citations],
        ]
    )
    member_by_name = {member.name: member for member in active_members if member.name}
    alias_by_name: dict[str, str] = {}
    alias_refs: list[dict[str, str]] = []

    for preferred_name in preferred_names:
        if preferred_name in combined_text and preferred_name not in alias_by_name:
            alias = _mask_alias(len(alias_by_name))
            alias_by_name[preferred_name] = alias
            member = member_by_name.get(preferred_name)
            if member is not None:
                alias_refs.append({"member_id": str(member.id), "alias": alias})

    for member in active_members:
        if member.name in combined_text and member.name not in alias_by_name:
            alias = _mask_alias(len(alias_by_name))
            alias_by_name[member.name] = alias
            alias_refs.append({"member_id": str(member.id), "alias": alias})

    return alias_by_name, alias_refs


def _mask_text(text: str, alias_by_name: dict[str, str]) -> str:
    masked = EMAIL_PATTERN.sub("[masked-email]", text)
    masked = PHONE_PATTERN.sub("[masked-phone]", masked)
    for raw_name, alias in alias_by_name.items():
        masked = masked.replace(raw_name, alias)
    return masked


def _mask_citation(citation: CitationRead, alias_by_name: dict[str, str]) -> CitationRead:
    return CitationRead(
        citation_id=citation.citation_id,
        document_id=citation.document_id,
        competition_id=citation.competition_id,
        source_type=citation.source_type,
        document_role=citation.document_role,
        file_name=citation.file_name,
        source_url=citation.source_url,
        chunk_index=citation.chunk_index,
        snippet=_mask_text(citation.snippet, alias_by_name),
        score=citation.score,
        access_scope=citation.access_scope,
        metadata=citation.metadata,
    )


def _mask_sections(sections: list[ProposalSectionRead], alias_by_name: dict[str, str]) -> list[ProposalSectionRead]:
    masked_sections: list[ProposalSectionRead] = []
    for section in sections:
        masked_sections.append(
            ProposalSectionRead(
                section_key=section.section_key,
                title=section.title,
                body_markdown=_mask_text(section.body_markdown, alias_by_name),
                input_summary=[_mask_text(item, alias_by_name) for item in section.input_summary],
                citations=[_mask_citation(citation, alias_by_name) for citation in section.citations],
            )
        )
    return masked_sections


def generate_proposal_document(
    db: Session,
    *,
    competition_id: UUID,
    request: ProposalGenerateRequest,
) -> ProposalDocumentRead:
    context = _context_for_generation(db, competition_id=competition_id, request=request)
    current_version = db.scalar(select(func.max(ProposalDocument.version_no)).where(ProposalDocument.session_id == request.session_id)) or 0
    version_no = current_version + 1

    sections = _build_sections(context)
    markdown_content = _render_markdown(context, sections, version_no=version_no)

    preferred_names = [
        assignment.member_name
        for assignment in (context.selected_variant.assignments if context.selected_variant else [])
        if assignment.member_name
    ]
    alias_by_name, alias_refs = _collect_aliases(markdown_content, sections, context.active_members, preferred_names)
    masked_sections = _mask_sections(sections, alias_by_name)
    masked_markdown = _mask_text(markdown_content, alias_by_name)

    summary = _draft_summary(context, version_no)
    input_snapshot = {
        "competition_id": str(context.competition.id),
        "session_id": str(context.session.id),
        "evaluation_id": str(context.evaluation.id) if context.evaluation else None,
        "team_suggestion_id": str(context.team_suggestion_id) if context.team_suggestion_id else None,
        "team_variant_key": context.selected_variant.variant_key if context.selected_variant else None,
        "fallback_used": context.fallback_used,
        "masked_member_aliases": alias_refs,
        "citation_ids": [citation.citation_id for citation in context.all_citations],
    }
    storage_path, supporting_files = save_proposal_bundle(
        context.session.id,
        version_no,
        masked_markdown,
        [jsonable_encoder(section.model_dump()) for section in masked_sections],
        input_snapshot,
    )

    proposal = ProposalDocument(
        session_id=context.session.id,
        version_no=version_no,
        format=request.format,
        storage_path=storage_path,
        summary=summary,
    )
    db.add(proposal)
    db.flush()

    enqueue_audit_log(
        db,
        event_type="proposal.generated",
        entity_type="proposal_document",
        entity_id=str(proposal.id),
        actor_id=request.actor_id,
        payload={
            "competition_id": str(context.competition.id),
            "session_id": str(context.session.id),
            "version_no": version_no,
            "format": request.format,
            "sections": [section.title for section in masked_sections],
            "supporting_files": supporting_files,
            "fallback_used": context.fallback_used,
            "masked_aliases": alias_refs,
        },
    )

    return ProposalDocumentRead(
        id=proposal.id,
        competition_id=context.competition.id,
        session_id=context.session.id,
        version_no=version_no,
        format=proposal.format,
        storage_path=proposal.storage_path,
        summary=proposal.summary,
        created_at=proposal.created_at,
        markdown_content=masked_markdown,
        supporting_files=supporting_files,
        sections=masked_sections,
        fallback_used=context.fallback_used,
        masking_applied=True,
    )
