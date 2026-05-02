from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Competition, CompetitionDocument, DocumentChunk
from app.schemas.document import CompetitionDocumentImportRequest, CompetitionDocumentImportResponse
from app.schemas.search import CitationRead, SearchResponse
from app.services.audit import enqueue_audit_log
from app.services.embeddings import cosine_similarity, extract_tokens, generate_embedding, keyword_overlap_score
from app.services.storage import save_competition_document


@dataclass
class _CandidateChunk:
    citation_id: str
    document_id: Optional[UUID]
    competition_id: Optional[UUID]
    source_type: str
    document_role: str
    file_name: str
    source_url: Optional[str]
    chunk_index: int
    snippet: str
    content_text: str
    access_scope: str
    metadata: dict[str, Any]
    embedding: list[float]


def _hash_content(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text)


def _parse_content(content: str, file_type: str) -> str:
    lowered = (file_type or "").lower()
    if "html" in lowered:
        content = _strip_html(content)
    return re.sub(r"\n{3,}", "\n\n", content).strip()


def _load_document_content(request: CompetitionDocumentImportRequest) -> str:
    if request.content is not None:
        return request.content
    if not request.file_path:
        raise ValueError("content or file_path is required")
    file_path = Path(request.file_path).expanduser()
    if not file_path.exists():
        raise FileNotFoundError(f"Document file not found: {file_path}")
    return file_path.read_text(encoding="utf-8")


def chunk_text(text: str) -> list[str]:
    settings = get_settings()
    max_chars = settings.chunk_size_chars
    overlap = settings.chunk_overlap_chars
    normalized = text.strip()
    if not normalized:
        return []

    sections = [section.strip() for section in re.split(r"\n\s*\n+", normalized) if section.strip()]
    chunks: list[str] = []
    current = ""
    for section in sections:
        candidate = section if not current else f"{current}\n\n{section}"
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
        if len(section) <= max_chars:
            current = section
            continue

        start = 0
        while start < len(section):
            end = start + max_chars
            chunks.append(section[start:end])
            if end >= len(section):
                break
            start = max(0, end - overlap)
        current = ""

    if current:
        chunks.append(current)
    return chunks


def _competition_body_text(competition: Competition) -> str:
    parts = [
        competition.title,
        f"主催者: {competition.host}" if competition.host else None,
        f"カテゴリ: {competition.category}" if competition.category else None,
        competition.summary,
        competition.requirements_text,
    ]
    return "\n\n".join(part for part in parts if part)


def _allowed_scopes(requested_scope: str) -> list[str]:
    if requested_scope == "public":
        return ["public"]
    if requested_scope == "community":
        return ["public", "community"]
    return [requested_scope]


def ingest_competition_document(
    db: Session,
    *,
    competition: Competition,
    request: CompetitionDocumentImportRequest,
) -> CompetitionDocumentImportResponse:
    raw_content = _load_document_content(request)
    parsed_text = _parse_content(raw_content, request.file_type)
    if not parsed_text:
        raise ValueError("parsed document text is empty")

    content_hash = _hash_content(parsed_text)
    stmt = (
        select(CompetitionDocument)
        .where(
            CompetitionDocument.competition_id == competition.id,
            CompetitionDocument.file_name == request.file_name,
            CompetitionDocument.document_role == request.document_role,
        )
        .limit(1)
    )
    existing = db.scalar(stmt)
    storage_path = save_competition_document(competition.id, request.file_name, raw_content)

    if existing and existing.content_hash == content_hash:
        enqueue_audit_log(
            db,
            event_type="document.ingest.unchanged",
            entity_type="competition_document",
            entity_id=str(existing.id),
            actor_id=request.actor_id,
            payload={"competition_id": str(competition.id), "file_name": request.file_name},
        )
        return CompetitionDocumentImportResponse(
            document_id=existing.id,
            competition_id=competition.id,
            action="unchanged",
            chunk_count=db.query(DocumentChunk).filter(DocumentChunk.document_id == existing.id).count(),
            fallback_used=False,
            file_name=existing.file_name,
            access_scope=existing.access_scope,
            storage_path=existing.storage_path,
        )

    action = "created"
    if existing is None:
        document = CompetitionDocument(
            competition_id=competition.id,
            document_role=request.document_role,
            file_name=request.file_name,
            file_type=request.file_type,
            storage_path=storage_path,
            parsed_text=parsed_text,
            access_scope=request.access_scope,
            source_url=request.source_url,
            content_hash=content_hash,
            metadata_json=request.metadata,
        )
        db.add(document)
        db.flush()
    else:
        action = "updated"
        document = existing
        document.document_role = request.document_role
        document.file_name = request.file_name
        document.file_type = request.file_type
        document.storage_path = storage_path
        document.parsed_text = parsed_text
        document.access_scope = request.access_scope
        document.source_url = request.source_url
        document.content_hash = content_hash
        document.metadata_json = request.metadata
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
        db.flush()

    chunks = chunk_text(parsed_text)
    fallback_used = False
    for chunk_index, chunk in enumerate(chunks):
        embedding = generate_embedding(chunk)
        fallback_used = fallback_used or embedding.fallback_used
        db.add(
            DocumentChunk(
                document_id=document.id,
                competition_id=competition.id,
                chunk_index=chunk_index,
                content_text=chunk,
                embedding_json=embedding.vector,
                token_count=len(extract_tokens(chunk)),
                access_scope=request.access_scope,
                metadata_json={
                    **request.metadata,
                    "source_type": "competition_document",
                    "document_role": request.document_role,
                    "file_name": request.file_name,
                },
            )
        )
    db.flush()

    enqueue_audit_log(
        db,
        event_type="document.ingest.completed",
        entity_type="competition_document",
        entity_id=str(document.id),
        actor_id=request.actor_id,
        payload={
            "competition_id": str(competition.id),
            "action": action,
            "chunk_count": len(chunks),
            "fallback_used": fallback_used,
            "document_role": request.document_role,
            "file_name": request.file_name,
        },
    )
    return CompetitionDocumentImportResponse(
        document_id=document.id,
        competition_id=competition.id,
        action=action,
        chunk_count=len(chunks),
        fallback_used=fallback_used,
        file_name=document.file_name,
        access_scope=document.access_scope,
        storage_path=document.storage_path,
    )


def _competition_body_candidates(
    db: Session,
    *,
    competition_id: Optional[UUID],
    access_scope: str,
) -> list[_CandidateChunk]:
    stmt = select(Competition)
    if competition_id:
        stmt = stmt.where(Competition.id == competition_id)
    competitions = db.scalars(stmt).all()
    candidates: list[_CandidateChunk] = []
    for competition in competitions:
        body = _competition_body_text(competition)
        for chunk_index, chunk in enumerate(chunk_text(body)):
            embedding = generate_embedding(chunk)
            candidates.append(
                _CandidateChunk(
                    citation_id=f"competition-body:{competition.id}:{chunk_index}",
                    document_id=None,
                    competition_id=competition.id,
                    source_type="competition_body",
                    document_role="competition_body",
                    file_name="competition_body.txt",
                    source_url=competition.source_url,
                    chunk_index=chunk_index,
                    snippet=chunk[:240],
                    content_text=chunk,
                    access_scope=access_scope,
                    metadata={"title": competition.title, "host": competition.host},
                    embedding=embedding.vector,
                )
            )
    return candidates


def _document_chunk_candidates(
    db: Session,
    *,
    competition_id: Optional[UUID],
    access_scope: str,
) -> list[_CandidateChunk]:
    allowed_scopes = _allowed_scopes(access_scope)
    stmt = (
        select(DocumentChunk, CompetitionDocument)
        .join(CompetitionDocument, CompetitionDocument.id == DocumentChunk.document_id)
        .where(DocumentChunk.access_scope.in_(allowed_scopes))
    )
    if competition_id:
        stmt = stmt.where(DocumentChunk.competition_id == competition_id)
    rows = db.execute(stmt).all()
    candidates: list[_CandidateChunk] = []
    for chunk, document in rows:
        candidates.append(
            _CandidateChunk(
                citation_id=f"document:{chunk.id}",
                document_id=document.id,
                competition_id=document.competition_id,
                source_type="competition_document",
                document_role=document.document_role,
                file_name=document.file_name,
                source_url=document.source_url,
                chunk_index=chunk.chunk_index,
                snippet=chunk.content_text[:240],
                content_text=chunk.content_text,
                access_scope=chunk.access_scope,
                metadata=chunk.metadata_json or {},
                embedding=list(chunk.embedding_json or []),
            )
        )
    return candidates


def search_knowledge(
    db: Session,
    *,
    query: str,
    competition_id: Optional[UUID] = None,
    access_scope: str = "community",
    top_k: Optional[int] = None,
    actor_id: Optional[str] = None,
) -> SearchResponse:
    limit = top_k or get_settings().search_top_k
    query_embedding = generate_embedding(query)

    candidates = _document_chunk_candidates(db, competition_id=competition_id, access_scope=access_scope)
    candidates.extend(_competition_body_candidates(db, competition_id=competition_id, access_scope=access_scope))

    scored: list[tuple[float, _CandidateChunk]] = []
    for candidate in candidates:
        vector_score = cosine_similarity(query_embedding.vector, candidate.embedding)
        keyword_score = keyword_overlap_score(query, candidate.content_text)
        combined_score = (0.75 * vector_score) + (0.25 * keyword_score)
        if combined_score <= 0:
            continue
        scored.append((combined_score, candidate))

    scored.sort(key=lambda item: item[0], reverse=True)
    citations = [
        CitationRead(
            citation_id=candidate.citation_id,
            document_id=candidate.document_id,
            competition_id=candidate.competition_id,
            source_type=candidate.source_type,
            document_role=candidate.document_role,
            file_name=candidate.file_name,
            source_url=candidate.source_url,
            chunk_index=candidate.chunk_index,
            snippet=candidate.snippet,
            score=round(score, 4),
            access_scope=candidate.access_scope,
            metadata=candidate.metadata,
        )
        for score, candidate in scored[:limit]
    ]

    if not citations:
        answer = "関連文書が未登録か、根拠として十分な一致が見つからないため、断定できません。まず案件本文または添付文書を登録してください。"
    elif citations[0].score < 0.2:
        answer = "関連文書は見つかりましたが、根拠の一致度が弱いため断定できません。引用箇所を人間が確認して判断してください。"
    else:
        snippets = [f"{citation.file_name}: {citation.snippet}" for citation in citations[:2]]
        answer = "関連文書から次の根拠が確認できます。 " + " / ".join(snippets)

    enqueue_audit_log(
        db,
        event_type="search.executed",
        entity_type="knowledge_search",
        actor_id=actor_id,
        payload={
            "query": query,
            "competition_id": str(competition_id) if competition_id else None,
            "access_scope": access_scope,
            "total_hits": len(citations),
            "fallback_used": query_embedding.fallback_used,
        },
    )
    return SearchResponse(
        query=query,
        answer=answer,
        total_hits=len(citations),
        fallback_used=query_embedding.fallback_used,
        citations=citations,
    )

