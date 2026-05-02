import json
import os
import unittest

from saga_scraping.llm_enrichment import (
    local_violations,
    missing_required_env,
    normalize_extraction_result,
    parse_model_json,
)


class LlmEnrichmentTestCase(unittest.TestCase):
    def test_parse_model_json_accepts_code_fence(self):
        raw = """```json
        {"keep": true}
        ```"""

        self.assertEqual(parse_model_json(raw), {"keep": True})

    def test_missing_required_env_reports_absent_names(self):
        previous = os.environ.pop("OPENAI_API_KEY", None)
        try:
            self.assertEqual(missing_required_env(["OPENAI_API_KEY"]), ["OPENAI_API_KEY"])
        finally:
            if previous is not None:
                os.environ["OPENAI_API_KEY"] = previous

    def test_normalize_extraction_result_reuses_raw_fields(self):
        candidate = {
            "keep": True,
            "site_name": "ignored",
            "source_url": "ignored",
            "content_type": "press_release",
            "municipality": "伊万里市",
            "published_date": None,
            "title": "ignored",
            "short_summary_ja": "高校生向け企業訪問ツアーの事業者募集です。",
            "tags": ["高校生", "募集"],
            "confidence": 0.91,
            "evidence_sentences": ["高校生向け企業訪問ツアーを企画運営する事業者を募集します。"],
            "missing_fields": [],
            "needs_review": False,
        }
        raw_payload = {
            "site_name": "press_imari",
            "source_url": "https://example.invalid/news/123",
            "title": "高校生向け企業訪問ツアーの参加事業者を募集",
            "published_date": "2026-04-05",
            "clean_text": "dummy body",
        }

        normalized = normalize_extraction_result(candidate, raw_payload)

        self.assertEqual(normalized["site_name"], "press_imari")
        self.assertEqual(normalized["source_url"], "https://example.invalid/news/123")
        self.assertEqual(normalized["title"], "高校生向け企業訪問ツアーの参加事業者を募集")
        self.assertEqual(normalized["published_date"], "2026-04-05")

    def test_local_violations_flags_missing_municipality_for_press_sites(self):
        item = {
            "keep": True,
            "site_name": "press_imari",
            "source_url": "https://example.invalid/news/123",
            "content_type": "press_release",
            "municipality": None,
            "published_date": "2026-04-05",
            "title": "高校生向け企業訪問ツアーの参加事業者を募集",
            "short_summary_ja": "高校生向け企業訪問ツアーの事業者を募集しています。",
            "tags": ["高校生"],
            "confidence": 0.9,
            "evidence_sentences": ["高校生向け企業訪問ツアーを企画運営する事業者を募集します。"],
            "missing_fields": [],
            "needs_review": False,
        }

        self.assertIn("municipality_missing", local_violations(item, 0.78))


if __name__ == "__main__":
    unittest.main()
