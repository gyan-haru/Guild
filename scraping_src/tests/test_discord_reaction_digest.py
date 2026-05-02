import datetime as dt
import json
import tempfile
import unittest
from unittest import mock

import saga_scraping.script_discord_reaction_digest as digest
from saga_scraping.script_discord_reaction_digest import (
    build_codex_review_payloads,
    build_digest_payloads,
    build_discord_schedule_payloads,
    build_fallback_item,
    build_google_event_payload,
    build_calendar_supporters,
    GoogleCalendarAppsScriptClient,
    extract_milestones,
    find_date_candidates_for_keywords,
    build_milestone,
    build_role_mention_fallback_content,
    build_role_mentions,
    build_user_mentions,
    derive_message_title,
    event_key_for_candidate,
    extract_message_text,
    extract_message_urls,
    extract_urls_from_text,
    inspect_google_calendar_configuration,
    normalize_lookup_url,
    parse_time_from_text,
    prepare_discord_schedule_items,
    quote_message_content,
    supporter_has_any_role,
    summarize_reactions,
)


class DiscordReactionDigestTests(unittest.TestCase):
    def test_normalize_lookup_url_normalizes_scheme_and_trailing_slash(self) -> None:
        self.assertEqual(
            normalize_lookup_url("HTTPS://Example.com/path/"),
            "https://example.com/path",
        )

    def test_extract_urls_from_text_keeps_unique_urls(self) -> None:
        urls = extract_urls_from_text("URL: https://example.com/a https://example.com/a")
        self.assertEqual(urls, ["https://example.com/a"])

    def test_extract_message_text_includes_embed_fields(self) -> None:
        text = extract_message_text(
            {
                "content": "",
                "embeds": [
                    {
                        "title": "佐賀県コンペ新着",
                        "description": "締切 令和8年5月18日",
                        "fields": [{"name": "詳細", "value": "https://example.com/proposal"}],
                    }
                ],
            }
        )
        self.assertIn("佐賀県コンペ新着", text)
        self.assertIn("締切 令和8年5月18日", text)
        self.assertIn("https://example.com/proposal", text)

    def test_extract_message_urls_includes_embed_url(self) -> None:
        urls = extract_message_urls(
            {
                "content": "",
                "embeds": [{"url": "https://example.com/proposal", "title": "案件"}],
            }
        )
        self.assertEqual(urls, ["https://example.com/proposal"])

    def test_derive_message_title_prefers_bracketed_title(self) -> None:
        title = derive_message_title("通知区分: 募集\n【実証事業の公募】\nURL: https://example.com")
        self.assertEqual(title, "実証事業の公募")

    def test_summarize_reactions_filters_tracked_emoji(self) -> None:
        reactions, total = summarize_reactions(
            {
                "reactions": [
                    {"emoji": {"id": None, "name": "👍"}, "count": 3},
                    {"emoji": {"id": None, "name": "👎"}, "count": 2},
                ]
            },
            ["👍"],
        )
        self.assertEqual(reactions, [{"emoji": "👍", "count": 3}])
        self.assertEqual(total, 3)

    def test_build_fallback_item_uses_live_deadline(self) -> None:
        item = build_fallback_item(
            {
                "content": "【事業募集】\n締切 2099-04-30\nURL: https://example.com/proposal",
            },
            dt.date(2026, 4, 12),
        )
        self.assertIsNotNone(item)
        self.assertEqual(item["url"], "https://example.com/proposal")

    def test_build_fallback_item_uses_embed_when_content_is_empty(self) -> None:
        item = build_fallback_item(
            {
                "content": "",
                "embeds": [
                    {
                        "title": "佐賀県コンペ新着",
                        "description": "締切 令和8年5月18日",
                        "url": "https://example.com/proposal",
                    }
                ],
            },
            dt.date(2026, 4, 13),
        )
        self.assertIsNotNone(item)
        self.assertEqual(item["url"], "https://example.com/proposal")
        self.assertEqual(item["title"], "佐賀県コンペ新着")

    def test_quote_message_content_uses_quote_prefix(self) -> None:
        quote = quote_message_content("1行目\n\n2行目", 100)
        self.assertEqual(quote, "> 1行目\n> 2行目")

    def test_build_user_mentions_caps_to_max_users(self) -> None:
        mention_text, mention_ids, extra_count = build_user_mentions(
            [
                {"id": "1", "role_ids": ["a"]},
                {"id": "2", "role_ids": ["a"]},
                {"id": "3", "role_ids": ["b"]},
            ],
            role_ids={"a", "b"},
            max_users=2,
            enabled=True,
        )
        self.assertEqual(mention_ids, ["1", "2"])
        self.assertEqual(extra_count, 1)
        self.assertIn("<@1> <@2>", mention_text)

    def test_supporter_has_any_role(self) -> None:
        self.assertTrue(supporter_has_any_role({"role_ids": ["1", "2"]}, {"2"}))
        self.assertFalse(supporter_has_any_role({"role_ids": ["1", "2"]}, {"3"}))

    def test_should_send_digest_notifications_defaults_to_automation_context(self) -> None:
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertFalse(digest.should_send_digest_notifications())

        with mock.patch.dict("os.environ", {"SCRAPING_RUN_CONTEXT": "automation"}, clear=True):
            self.assertTrue(digest.should_send_digest_notifications())

    def test_should_send_digest_notifications_supports_mode_override(self) -> None:
        with mock.patch.dict("os.environ", {"DISCORD_REACTION_DIGEST_NOTIFY_MODE": "always"}, clear=True):
            self.assertTrue(digest.should_send_digest_notifications())

        with mock.patch.dict(
            "os.environ",
            {
                "DISCORD_REACTION_DIGEST_NOTIFY_MODE": "off",
                "SCRAPING_RUN_CONTEXT": "automation",
            },
            clear=True,
        ):
            self.assertFalse(digest.should_send_digest_notifications())

    def test_build_calendar_supporters_filters_roles(self) -> None:
        supporters = [
            {"id": "1", "name": "a", "role_ids": ["10"]},
            {"id": "2", "name": "b", "role_ids": ["20"]},
        ]
        filtered = build_calendar_supporters(supporters, {"20"})
        self.assertEqual([supporter["id"] for supporter in filtered], ["2"])

    def test_build_role_mentions(self) -> None:
        mention_text, role_ids = build_role_mentions({"20", "10"}, enabled=True)
        self.assertEqual(role_ids, ["10", "20"])
        self.assertEqual(mention_text, "<@&10> <@&20>")

    def test_build_role_mention_fallback_content(self) -> None:
        content = "【1/1】 テスト案件\n通知先ロール: <@&10> <@&20>\n本文"
        fallback = build_role_mention_fallback_content(content)
        self.assertIn("通知先ロール: (Botにロールメンション権限がないため省略)", fallback)
        self.assertNotIn("<@&10>", fallback)

    def test_parse_time_from_text(self) -> None:
        self.assertEqual(parse_time_from_text("令和8年4月20日 午後2時30分"), (14, 30))

    def test_build_milestone_handles_datetime_context(self) -> None:
        milestone = build_milestone(
            code="presentation",
            label="プレゼン",
            date_text="令和8年4月20日",
            context="プレゼンテーション 令和8年4月20日 午後2時30分 会場 佐賀県庁",
            default_year=2026,
        )
        self.assertIsNotNone(milestone)
        self.assertFalse(milestone["all_day"])
        self.assertEqual(milestone["location"], "佐賀県庁")

    def test_find_date_candidates_for_keywords_returns_multiple_matches(self) -> None:
        text = (
            "現地説明会 令和8年4月20日 14:00 会場 佐賀県庁\n"
            "オンライン説明会 令和8年4月22日 10:00\n"
            "プレゼンテーション 令和8年5月1日 13:00"
        )
        candidates = find_date_candidates_for_keywords(
            text,
            digest.BRIEFING_KEYWORDS,
            default_year=2026,
            max_results=3,
        )
        self.assertEqual([candidate["date_text"] for candidate in candidates], ["令和8年4月20日", "令和8年4月22日"])

    def test_extract_milestones_returns_multiple_briefings_and_presentations(self) -> None:
        candidate = {
            "message_content": "募集投稿",
            "item": {
                "title": "県内実証プロジェクト",
                "summary": "",
                "published_date": dt.date(2026, 4, 13),
                "deadline_date": None,
                "url": "https://example.com/proposal",
            },
        }
        source_text = (
            "説明会 令和8年4月20日 14:00 会場 佐賀県庁\n"
            "説明会 令和8年4月22日 10:00 オンライン\n"
            "企画提案書提出期限 令和8年4月30日\n"
            "プレゼンテーション 令和8年5月8日 13:30 会場 唐津市役所\n"
            "プレゼンテーション 令和8年5月10日 09:00 会場 唐津市役所"
        )
        with mock.patch.object(digest, "compose_source_text", return_value=(source_text, ["https://example.com/spec.pdf"])):
            milestones = extract_milestones(candidate)

        self.assertEqual(
            [(milestone["code"], milestone["date_text"]) for milestone in milestones],
            [
                ("briefing", "令和8年4月20日"),
                ("briefing", "令和8年4月22日"),
                ("submission", "令和8年4月30日"),
                ("presentation", "令和8年5月8日"),
                ("presentation", "令和8年5月10日"),
            ],
        )
        self.assertTrue(all(milestone["attachment_urls"] == ["https://example.com/spec.pdf"] for milestone in milestones))

    def test_prepare_discord_schedule_items_flags_deadline_only_for_codex_review(self) -> None:
        candidates = [
            {
                "title": "日程あり案件",
                "item": {"published_date": dt.date(2026, 4, 13), "url": "https://example.com/a"},
                "message_content": "",
            },
            {
                "title": "締切のみ案件",
                "item": {"published_date": dt.date(2026, 4, 13), "url": "https://example.com/b"},
                "message_content": "",
            },
        ]
        with mock.patch.object(
            digest,
            "extract_milestones",
            side_effect=[
                [
                    {
                        "code": "briefing",
                        "label": "説明会",
                        "date_text": "令和8年4月20日",
                        "start_date": dt.date(2026, 4, 20),
                        "start_datetime": dt.datetime(2026, 4, 20, 14, 0),
                        "all_day": False,
                        "location": "佐賀県庁",
                        "context": "",
                    }
                ],
                [
                    {
                        "code": "deadline",
                        "label": "締切",
                        "date_text": "令和8年5月18日",
                        "start_date": dt.date(2026, 5, 18),
                        "all_day": True,
                        "location": "",
                        "context": "",
                    }
                ],
            ],
        ):
            items = prepare_discord_schedule_items(candidates, report_date=dt.date(2026, 4, 13), limit=10)

        self.assertFalse(items[0]["needs_codex_review"])
        self.assertTrue(items[1]["needs_codex_review"])

    def test_build_discord_schedule_payloads_contains_schedule_lines(self) -> None:
        schedule_items = [
            {
                "candidate": {
                    "title": "日程あり案件",
                    "region": "佐賀県",
                    "source_label": "Discord投稿",
                    "supporter_count": 2,
                    "total_reactions": 2,
                    "url": "https://example.com/a",
                    "jump_url": "https://discord.com/channels/1/2/3",
                },
                "milestones": [
                    {
                        "code": "briefing",
                        "label": "説明会",
                        "start_date": dt.date(2026, 4, 20),
                        "start_datetime": dt.datetime(2026, 4, 20, 14, 0),
                        "all_day": False,
                        "location": "佐賀県庁",
                    }
                ],
                "needs_codex_review": False,
            }
        ]
        with mock.patch.object(digest, "SCHEDULE_ROLE_IDS", {"555"}):
            payloads = build_discord_schedule_payloads(schedule_items, report_date=dt.date(2026, 4, 13))

        self.assertIn("Discordコンペスケジュール", payloads[0]["content"])
        self.assertEqual(payloads[0]["allowed_mentions"]["roles"], ["555"])
        self.assertIn("2026-04-20 14:00", payloads[1]["content"])
        self.assertIn("場所: 佐賀県庁", payloads[1]["content"])

    def test_build_codex_review_payloads_only_includes_incomplete_items(self) -> None:
        schedule_items = [
            {
                "candidate": {
                    "title": "締切のみ案件",
                    "message_content": "募集要項の確認が必要です",
                    "url": "https://example.com/b",
                    "jump_url": "https://discord.com/channels/1/2/4",
                },
                "milestones": [
                    {
                        "code": "deadline",
                        "label": "締切",
                        "start_date": dt.date(2026, 5, 18),
                        "all_day": True,
                        "location": "",
                    }
                ],
                "needs_codex_review": True,
            },
            {
                "candidate": {"title": "日程あり案件", "jump_url": "https://discord.com/channels/1/2/3"},
                "milestones": [],
                "needs_codex_review": False,
            },
        ]
        with mock.patch.object(digest, "CODEX_REVIEW_ROLE_IDS", {"999"}):
            payloads = build_codex_review_payloads(
                schedule_items,
                report_date=dt.date(2026, 4, 13),
                max_items=5,
            )

        self.assertEqual(payloads[0]["allowed_mentions"]["roles"], ["999"])
        self.assertIn("Codex確認依頼", payloads[0]["content"])
        self.assertIn("締切のみ案件", payloads[1]["content"])
        self.assertNotIn("日程あり案件", "\n".join(payload["content"] for payload in payloads))

    def test_build_digest_payloads_contains_mentions_quote_deadline_and_counts(self) -> None:
        with mock.patch.object(digest, "REMINDER_ROLE_IDS", set()):
            payloads = build_digest_payloads(
                [
                    {
                        "title": "県内実証プロジェクト",
                        "region": "佐賀県",
                        "source_label": "コンペ",
                        "deadline_text": "2026-04-30",
                        "deadline_kind": "提案書提出締切",
                        "deadline_date": dt.date(2026, 4, 30),
                        "reaction_counts": [{"emoji": "👍", "count": 4}],
                        "total_reactions": 4,
                        "supporter_count": 4,
                        "supporters": [
                            {"id": "111", "name": "A", "role_ids": []},
                            {"id": "222", "name": "B", "role_ids": []},
                        ],
                        "message_content": "【県内実証プロジェクト】\n詳細はこちら\nURL: https://example.com/proposal",
                        "url": "https://example.com/proposal",
                        "jump_url": "https://discord.com/channels/1/2/3",
                    }
                ],
                report_date=dt.date(2026, 4, 12),
                top_limit=10,
            )
        self.assertEqual(len(payloads), 2)
        self.assertIn("県内実証プロジェクト", payloads[1]["content"])
        self.assertIn("反応人数 4名", payloads[1]["content"])
        self.assertIn("期限: 2026-04-30 (あと18日)", payloads[1]["content"])
        self.assertIn("リマインド対象: <@111> <@222>", payloads[1]["content"])
        self.assertIn("> 【県内実証プロジェクト】", payloads[1]["content"])
        self.assertEqual(payloads[1]["allowed_mentions"]["users"], ["111", "222"])

    def test_build_digest_payloads_mentions_roles_when_configured(self) -> None:
        with mock.patch.object(digest, "REMINDER_ROLE_IDS", {"555"}):
            payloads = digest.build_digest_payloads(
                [
                    {
                        "title": "県内実証プロジェクト",
                        "region": "佐賀県",
                        "source_label": "コンペ",
                        "deadline_text": "2026-04-30",
                        "deadline_kind": "提案書提出締切",
                        "deadline_date": dt.date(2026, 4, 30),
                        "reaction_counts": [{"emoji": "👍", "count": 4}],
                        "total_reactions": 4,
                        "supporter_count": 4,
                        "supporters": [
                            {"id": "111", "name": "A", "role_ids": []},
                            {"id": "222", "name": "B", "role_ids": []},
                        ],
                        "message_content": "【県内実証プロジェクト】\n詳細はこちら\nURL: https://example.com/proposal",
                        "url": "https://example.com/proposal",
                        "jump_url": "https://discord.com/channels/1/2/3",
                    }
                ],
                report_date=dt.date(2026, 4, 12),
                top_limit=10,
            )

        self.assertIn("通知先ロール: <@&555>", payloads[1]["content"])
        self.assertEqual(payloads[1]["allowed_mentions"]["roles"], ["555"])

    def test_build_google_event_payload_uses_all_day_when_time_unknown(self) -> None:
        payload = build_google_event_payload(
            {
                "title": "県内実証プロジェクト",
                "jump_url": "https://discord.com/channels/1/2/3",
                "url": "https://example.com/proposal",
                "calendar_supporters": [{"name": "A"}],
            },
            {
                "code": "submission",
                "label": "資料提出締切",
                "date_text": "2026-04-30",
                "start_date": dt.date(2026, 4, 30),
                "all_day": True,
                "location": "",
                "context": "提案書提出締切 2026-04-30",
                "attachment_urls": ["https://example.com/spec.pdf"],
            },
        )
        self.assertEqual(payload["start"], {"date": "2026-04-30"})
        self.assertIn("https://example.com/spec.pdf", payload["description"])

    def test_inspect_google_calendar_configuration_reports_ready(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            service_account_path = f"{tmpdir}/service-account.json"
            with open(service_account_path, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "client_email": "bot@example.iam.gserviceaccount.com",
                        "private_key": "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----\n",
                        "token_uri": "https://oauth2.googleapis.com/token",
                    },
                    handle,
                )

            with mock.patch.object(digest, "GOOGLE_CALENDAR_ENABLED", True), mock.patch.object(
                digest, "GOOGLE_CALENDAR_SYNC_METHOD", "service_account"
            ), mock.patch.object(
                digest, "GOOGLE_CALENDAR_ID", "calendar@example.com"
            ), mock.patch.object(digest, "CALENDAR_ROLE_IDS", {"10"}), mock.patch.object(
                digest, "GOOGLE_CALENDAR_SERVICE_ACCOUNT_FILE", service_account_path
            ):
                status = inspect_google_calendar_configuration()

        self.assertTrue(status["ready"])
        self.assertIn("Google Calendar同期設定OK", status["summary"])

    def test_inspect_google_calendar_configuration_reports_missing_service_account(self) -> None:
        with mock.patch.object(digest, "GOOGLE_CALENDAR_ENABLED", True), mock.patch.object(
            digest, "GOOGLE_CALENDAR_SYNC_METHOD", "service_account"
        ), mock.patch.object(
            digest, "GOOGLE_CALENDAR_ID", "calendar@example.com"
        ), mock.patch.object(digest, "CALENDAR_ROLE_IDS", {"10"}), mock.patch.object(
            digest, "GOOGLE_CALENDAR_SERVICE_ACCOUNT_FILE", "missing-service-account.json"
        ):
            status = inspect_google_calendar_configuration()

        self.assertFalse(status["ready"])
        self.assertIn("未準備", status["summary"])

    def test_inspect_google_calendar_configuration_reports_apps_script_ready(self) -> None:
        with mock.patch.object(digest, "GOOGLE_CALENDAR_ENABLED", True), mock.patch.object(
            digest, "GOOGLE_CALENDAR_SYNC_METHOD", "apps_script"
        ), mock.patch.object(digest, "GOOGLE_CALENDAR_APPS_SCRIPT_URL", "https://script.google.com/macros/s/x/exec"), mock.patch.object(
            digest, "GOOGLE_CALENDAR_APPS_SCRIPT_SECRET", "secret"
        ), mock.patch.object(
            digest, "CALENDAR_ROLE_IDS", {"10"}
        ), mock.patch.object(
            digest, "GOOGLE_CALENDAR_ID", "calendar@example.com"
        ):
            status = inspect_google_calendar_configuration()

        self.assertTrue(status["ready"])
        self.assertIn("method apps_script", status["summary"])

    def test_google_calendar_apps_script_client_upserts_and_deletes(self) -> None:
        class FakeResponse:
            content = b'{"ok": true, "eventId": "event-1"}'

            def raise_for_status(self) -> None:
                return None

            def json(self) -> dict:
                return {"ok": True, "eventId": "event-1"}

        class FakeSession:
            def __init__(self) -> None:
                self.headers = {}
                self.requests = []

            def post(self, url, json, timeout):
                self.requests.append({"url": url, "json": json, "timeout": timeout})
                return FakeResponse()

        client = GoogleCalendarAppsScriptClient(
            "https://script.google.com/macros/s/x/exec",
            calendar_id="calendar@example.com",
            secret="secret",
        )
        fake_session = FakeSession()
        client.session = fake_session

        inserted = client.insert_event({"summary": "予定"})
        updated = client.update_event("event-1", {"summary": "予定更新"})
        client.delete_event("event-1")

        self.assertEqual(inserted["id"], "event-1")
        self.assertEqual(updated["id"], "event-1")
        self.assertEqual([request["json"]["action"] for request in fake_session.requests], ["upsert", "upsert", "delete"])
        self.assertEqual(fake_session.requests[0]["json"]["secret"], "secret")
        self.assertEqual(fake_session.requests[0]["json"]["calendarId"], "calendar@example.com")

    def test_event_key_for_candidate_is_stable(self) -> None:
        key = event_key_for_candidate(
            {"title": "案件", "url": "https://example.com/x", "jump_url": "https://discord.com/channels/1/2/3"},
            {"code": "submission", "date_text": "2026-04-30"},
        )
        self.assertEqual(len(key), 32)


if __name__ == "__main__":
    unittest.main()
