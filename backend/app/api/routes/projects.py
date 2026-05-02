from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.project import (
    ProjectArchiveRequest,
    ProjectArchiveResponse,
    ProjectCreateRequest,
    ProjectCreateResponse,
    ProjectDeckRequest,
    ProjectDeckResponse,
    ProjectDetailRead,
    ProjectIdeaCreateRequest,
    ProjectIdeaCreateResponse,
    ProjectMeetingRequest,
    ProjectMeetingResponse,
    ProjectScheduleRequest,
    ProjectScheduleResponse,
    ProjectTeamSuggestionRequest,
    ProjectTeamSuggestionResponse,
)
from app.services.audit import record_audit_log_safe
from app.services.guild_archive import archive_project
from app.services.guild_decks import generate_project_deck
from app.services.guild_ideas import create_project_idea
from app.services.guild_meetings import create_project_meeting
from app.services.guild_schedule import generate_project_schedule
from app.services.guild_teams import generate_project_team_suggestions
from app.services.projects import create_project, get_project_detail, resolve_project_for_discord

router = APIRouter(prefix="/projects", tags=["guild-os projects"])


@router.post("", response_model=ProjectCreateResponse)
def create_project_route(
    payload: ProjectCreateRequest,
    db: Session = Depends(get_db),
) -> ProjectCreateResponse:
    try:
        response = create_project(db, payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="guild.project.create_failed",
            entity_type="project",
            actor_id=payload.created_by,
            entity_id=str(payload.opportunity_id),
            payload={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/resolve", response_model=ProjectDetailRead)
def resolve_project_route(
    discord_thread_id: Optional[str] = Query(default=None),
    discord_channel_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> ProjectDetailRead:
    try:
        return resolve_project_for_discord(
            db,
            discord_thread_id=discord_thread_id,
            discord_channel_id=discord_channel_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{project_id}", response_model=ProjectDetailRead)
def get_project_route(project_id: UUID, db: Session = Depends(get_db)) -> ProjectDetailRead:
    try:
        return get_project_detail(db, project_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{project_id}/team_suggestions", response_model=ProjectTeamSuggestionResponse)
def generate_project_team_suggestions_route(
    project_id: UUID,
    payload: ProjectTeamSuggestionRequest,
    db: Session = Depends(get_db),
) -> ProjectTeamSuggestionResponse:
    try:
        response = generate_project_team_suggestions(db, project_id=project_id, payload=payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="guild.team_suggestion.failed",
            entity_type="project",
            actor_id=payload.actor_id,
            entity_id=str(project_id),
            payload={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{project_id}/ideas", response_model=ProjectIdeaCreateResponse)
def create_project_idea_route(
    project_id: UUID,
    payload: ProjectIdeaCreateRequest,
    db: Session = Depends(get_db),
) -> ProjectIdeaCreateResponse:
    try:
        response = create_project_idea(db, project_id=project_id, payload=payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="guild.idea.failed",
            entity_type="project",
            actor_id=payload.created_by,
            entity_id=str(project_id),
            payload={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{project_id}/meetings", response_model=ProjectMeetingResponse)
def create_project_meeting_route(
    project_id: UUID,
    payload: ProjectMeetingRequest,
    db: Session = Depends(get_db),
) -> ProjectMeetingResponse:
    try:
        response = create_project_meeting(db, project_id=project_id, payload=payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="guild.meeting.failed",
            entity_type="project",
            entity_id=str(project_id),
            payload={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{project_id}/schedule", response_model=ProjectScheduleResponse)
def generate_project_schedule_route(
    project_id: UUID,
    payload: ProjectScheduleRequest,
    db: Session = Depends(get_db),
) -> ProjectScheduleResponse:
    try:
        response = generate_project_schedule(db, project_id=project_id, payload=payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="guild.schedule.failed",
            entity_type="project",
            entity_id=str(project_id),
            payload={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{project_id}/deck", response_model=ProjectDeckResponse)
def generate_project_deck_route(
    project_id: UUID,
    payload: ProjectDeckRequest,
    db: Session = Depends(get_db),
) -> ProjectDeckResponse:
    try:
        response = generate_project_deck(db, project_id=project_id, payload=payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="guild.deck.failed",
            entity_type="project",
            actor_id=payload.created_by,
            entity_id=str(project_id),
            payload={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{project_id}/archive", response_model=ProjectArchiveResponse)
def archive_project_route(
    project_id: UUID,
    payload: ProjectArchiveRequest,
    db: Session = Depends(get_db),
) -> ProjectArchiveResponse:
    try:
        response = archive_project(db, project_id=project_id, payload=payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="guild.archive.failed",
            entity_type="project",
            actor_id=payload.created_by,
            entity_id=str(project_id),
            payload={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
