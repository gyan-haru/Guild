import io
import os
import unittest
from contextlib import redirect_stdout

from saga_scraping.ecosystem_site_utils import (
    is_placeholder_webhook_url,
    normalize_webhook_url,
    resolve_webhook_url,
    send_discord_notifications,
)


class WebhookResolutionTestCase(unittest.TestCase):
    def test_resolve_webhook_url_accepts_direct_url(self):
        url = "https://discord.com/api/webhooks/test/value"
        resolved, label = resolve_webhook_url(url)
        self.assertEqual(resolved, url)
        self.assertEqual(label, "Discord webhook URL")

    def test_normalize_webhook_url_strips_angle_brackets(self):
        url = "<https://discord.com/api/webhooks/test/value>"
        self.assertEqual(
            normalize_webhook_url(url),
            "https://discord.com/api/webhooks/test/value",
        )

    def test_resolve_webhook_url_reads_env_var_name(self):
        os.environ["TEST_DISCORD_WEBHOOK_URL"] = "<https://discord.com/api/webhooks/env/value>"
        resolved, label = resolve_webhook_url("TEST_DISCORD_WEBHOOK_URL")
        self.assertEqual(resolved, "https://discord.com/api/webhooks/env/value")
        self.assertEqual(label, "TEST_DISCORD_WEBHOOK_URL")

    def test_placeholder_webhook_url_is_detected(self):
        self.assertTrue(is_placeholder_webhook_url("https://example.invalid/webhooks/test"))
        self.assertFalse(is_placeholder_webhook_url("https://discord.com/api/webhooks/test/value"))

    def test_send_discord_notifications_skips_placeholder_url(self):
        stream = io.StringIO()
        records = [
            {
                "サイト名": "佐賀新聞",
                "種別": "記事",
                "公開日": "2026-04-08",
                "タイトル": "テスト",
                "要約": "要約です。",
                "リンク": "https://example.invalid/news/1",
            }
        ]

        with redirect_stdout(stream):
            send_discord_notifications(records, "https://example.invalid/webhooks/test")

        self.assertIn("ダミー値", stream.getvalue())


if __name__ == "__main__":
    unittest.main()
