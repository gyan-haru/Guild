from __future__ import annotations

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi import HTTPException

from app.api.routes.opportunities import (
    import_opportunities_route,
    list_opportunities_route,
    verify_guild_os_api_key,
)
from app.models import AuditLog, Competition
from app.schemas.opportunity import OpportunityImportItem, OpportunityImportRequest
from app.services.competitions import _competition_hash
from app.services.opportunities import _to_competition_item


class FakeScalarResult:
    def __init__(self, items: list[Any]) -> None:
        self.items = items

    def all(self) -> list[Any]:
        return self.items


class FakeSession:
    def __init__(
        self,
        *,
        scalar_results: list[Any] | None = None,
        scalars_results: list[list[Any]] | None = None,
    ) -> None:
        self.scalar_results = list(scalar_results or [])
        self.scalars_results = list(scalars_results or [])
        self.added: list[Any] = []
        self.committed = False
        self.rolled_back = False

    def scalar(self, statement: Any) -> Any:
        if self.scalar_results:
            return self.scalar_results.pop(0)
        return None

    def scalars(self, statement: Any) -> FakeScalarResult:
        if self.scalars_results:
            return FakeScalarResult(self.scalars_results.pop(0))
        return FakeScalarResult([])

    def add(self, instance: Any) -> None:
        self.added.append(instance)

    def flush(self) -> None:
        now = datetime.now(timezone.utc)
        for instance in self.added:
            if isinstance(instance, Competition):
                if instance.id is None:
                    instance.id = uuid4()
                instance.created_at = getattr(instance, "created_at", None) or now
                instance.updated_at = getattr(instance, "updated_at", None) or now
            if isinstance(instance, AuditLog):
                if instance.id is None:
                    instance.id = uuid4()
                instance.created_at = getattr(instance, "created_at", None) or now
                instance.payload_json = instance.payload_json or {}

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


def opportunity_item(**overrides: Any) -> OpportunityImportItem:
    data: dict[str, Any] = {
        "external_id": "saga-001",
        "type": "competition",
        "title": "地域回遊企画プロポーザル",
        "host": "佐賀県",
        "category": "community",
        "status": "discovered",
        "deadline_at": "2026-05-31T17:00:00+09:00",
        "budget_amount": 3000000,
        "summary": "地域回遊を促す企画募集",
        "requirements_text": "協働体制、KPI、広報設計が必要",
        "source_url": "https://example.com/opportunities/1",
        "attachments": [
            {
                "file_name": "requirements.pdf",
                "source_url": "https://example.com/opportunities/1/requirements.pdf",
            }
        ],
    }
    data.update(overrides)
    return OpportunityImportItem(**data)


def competition_fixture(
    *,
    competition_id: UUID | None = None,
    source_hash: str = "source-hash",
    title: str = "地域回遊企画プロポーザル",
    category: str | None = "community",
) -> Competition:
    now = datetime.now(timezone.utc)
    return Competition(
        id=competition_id or uuid4(),
        external_id="saga-001",
        title=title,
        host="佐賀県",
        category=category,
        status="discovered",
        deadline_at=now,
        summary="地域回遊を促す企画募集",
        requirements_text="協働体制、KPI、広報設計が必要",
        source_url="https://example.com/opportunities/1",
        source_hash=source_hash,
        created_at=now,
        updated_at=now,
    )


class OpportunityAdapterTests(unittest.TestCase):
    def test_import_opportunities_route_creates_competition_with_metadata_warnings(self) -> None:
        db = FakeSession(scalar_results=[None])
        payload = OpportunityImportRequest(
            source_name="discord_manual",
            notify_discord=True,
            actor_id="discord:123",
            items=[opportunity_item()],
        )

        response = import_opportunities_route(payload, _=None, db=db)  # type: ignore[arg-type]

        self.assertTrue(db.committed)
        self.assertFalse(db.rolled_back)
        self.assertEqual(response.created, 1)
        self.assertEqual(response.updated, 0)
        self.assertEqual(response.results[0].opportunity_id, response.results[0].competition_id)
        self.assertIn("notify_discord is accepted", response.warnings[0])
        self.assertIn("budget_amount is stored", response.warnings[1])
        self.assertIn("attachments are stored", response.warnings[2])

        created_competition = next(instance for instance in db.added if isinstance(instance, Competition))
        self.assertEqual(created_competition.title, "地域回遊企画プロポーザル")
        self.assertIn("機会種別: competition", created_competition.requirements_text)
        self.assertIn("予算: 3000000円", created_competition.requirements_text)
        self.assertIn("requirements.pdf", created_competition.requirements_text)

    def test_import_opportunities_route_updates_changed_existing_competition(self) -> None:
        existing = competition_fixture(source_hash="old-hash", title="旧タイトル")
        db = FakeSession(scalar_results=[existing])
        payload = OpportunityImportRequest(
            source_name="existing_scraper",
            actor_id="script",
            items=[opportunity_item(title="新タイトル", budget_amount=None, attachments=[])],
        )

        response = import_opportunities_route(payload, _=None, db=db)  # type: ignore[arg-type]

        self.assertTrue(db.committed)
        self.assertEqual(response.created, 0)
        self.assertEqual(response.updated, 1)
        self.assertEqual(existing.title, "新タイトル")
        self.assertNotEqual(existing.source_hash, "old-hash")

    def test_import_opportunities_route_marks_unchanged_existing_competition(self) -> None:
        item = opportunity_item(budget_amount=None, attachments=[])
        source_hash = _competition_hash(_to_competition_item(item))
        existing = competition_fixture(source_hash=source_hash)
        db = FakeSession(scalar_results=[existing])
        payload = OpportunityImportRequest(
            source_name="existing_scraper",
            actor_id="script",
            items=[item],
        )

        response = import_opportunities_route(payload, _=None, db=db)  # type: ignore[arg-type]

        self.assertTrue(db.committed)
        self.assertEqual(response.created, 0)
        self.assertEqual(response.updated, 0)
        self.assertEqual(response.unchanged, 1)

    def test_list_opportunities_route_maps_competitions_to_opportunities(self) -> None:
        competition = competition_fixture(category="press_release")
        db = FakeSession(scalar_results=[1], scalars_results=[[competition]])

        response = list_opportunities_route(
            db=db,  # type: ignore[arg-type]
            limit=20,
            offset=0,
            status=None,
            host=None,
            q=None,
        )

        self.assertEqual(response.total, 1)
        self.assertEqual(response.items[0].opportunity_id, competition.id)
        self.assertEqual(response.items[0].competition_id, competition.id)
        self.assertEqual(response.items[0].type, "press_release")

    def test_event_opportunity_keeps_event_type_through_competition_adapter(self) -> None:
        item = opportunity_item(type="event", category="calendar", deadline_at="2026-05-10T10:00:00+09:00")
        competition_item = _to_competition_item(item)

        self.assertEqual(competition_item.category, "event")

        competition = competition_fixture(category="event")
        db = FakeSession(scalar_results=[1], scalars_results=[[competition]])

        response = list_opportunities_route(
            db=db,  # type: ignore[arg-type]
            limit=20,
            offset=0,
            status=None,
            host=None,
            q=None,
        )

        self.assertEqual(response.items[0].type, "event")

    def test_verify_guild_os_api_key_rejects_invalid_key_when_configured(self) -> None:
        settings = SimpleNamespace(guild_os_api_key="secret")
        with patch("app.api.routes.opportunities.get_settings", return_value=settings):
            with self.assertRaises(HTTPException) as context:
                verify_guild_os_api_key(x_api_key="wrong")

        self.assertEqual(context.exception.status_code, 401)
        self.assertEqual(context.exception.detail, "invalid guild os api key")


if __name__ == "__main__":
    unittest.main()
