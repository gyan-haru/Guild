import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from saga_scraping.discord_reaction_bot_utils import (
    build_daily_summary_chunks,
    derive_message_title,
    load_local_project_env,
    parse_emoji_csv,
    parse_env_assignment,
    resolve_message_reference,
)


class DiscordReactionBotUtilsTests(unittest.TestCase):
    def test_parse_emoji_csv_uses_unique_trimmed_values(self) -> None:
        self.assertEqual(parse_emoji_csv(" 👍, ❤️,👍 ,🔥 "), ["👍", "❤️", "🔥"])

    def test_resolve_message_reference_accepts_url(self) -> None:
        channel_id, message_id = resolve_message_reference(
            "https://discord.com/channels/111/222/333",
            fallback_channel_id=999,
        )
        self.assertEqual(channel_id, 222)
        self.assertEqual(message_id, 333)

    def test_resolve_message_reference_accepts_plain_message_id(self) -> None:
        channel_id, message_id = resolve_message_reference("333", fallback_channel_id=222)
        self.assertEqual(channel_id, 222)
        self.assertEqual(message_id, 333)

    def test_derive_message_title_collapses_whitespace(self) -> None:
        self.assertEqual(
            derive_message_title("  新しい\n  企画   を作る  ", "fallback"),
            "新しい 企画 を作る",
        )

    def test_build_daily_summary_chunks_orders_by_supporter_count(self) -> None:
        chunks = build_daily_summary_chunks(
            [
                {
                    "title": "企画A",
                    "supporter_count": 3,
                    "total_reactions": 4,
                    "reaction_counts": [{"emoji": "👍", "count": 4}],
                    "supporter_names": ["田中", "佐藤", "山田"],
                    "jump_url": "https://discord.com/channels/1/2/3",
                },
                {
                    "title": "企画B",
                    "supporter_count": 5,
                    "total_reactions": 5,
                    "reaction_counts": [{"emoji": "🔥", "count": 5}],
                    "supporter_names": ["a", "b", "c", "d", "e"],
                    "jump_url": "https://discord.com/channels/1/2/4",
                },
            ],
            report_date=dt.date(2026, 4, 11),
            top_limit=10,
        )
        self.assertIn("1. 企画B", chunks[0])
        self.assertIn("2. 企画A", chunks[0])

    def test_parse_env_assignment_supports_export_and_quotes(self) -> None:
        key, value = parse_env_assignment('export DISCORD_BOT_TOKEN="abc\\n123"')
        self.assertEqual(key, "DISCORD_BOT_TOKEN")
        self.assertEqual(value, "abc\n123")

    def test_load_local_project_env_reads_dotenv_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / ".env").write_text(
                "APP_ENV=development\nDISCORD_BOT_TOKEN=from_env\nDISCORD_DAILY_SUMMARY_HOUR=9\n",
                encoding="utf-8",
            )
            (root / ".env.development").write_text(
                "DISCORD_DAILY_SUMMARY_HOUR=10\n",
                encoding="utf-8",
            )
            (root / ".env.local").write_text(
                "DISCORD_DAILY_SUMMARY_CHANNEL_ID=123\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {}, clear=True):
                load_local_project_env(root)
                self.assertEqual(os.environ["DISCORD_BOT_TOKEN"], "from_env")
                self.assertEqual(os.environ["DISCORD_DAILY_SUMMARY_HOUR"], "10")
                self.assertEqual(os.environ["DISCORD_DAILY_SUMMARY_CHANNEL_ID"], "123")

    def test_load_local_project_env_overrides_empty_shell_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / ".env").write_text(
                "DISCORD_BOT_TOKEN=from_env\nDISCORD_DAILY_SUMMARY_CHANNEL_ID=456\n",
                encoding="utf-8",
            )
            with patch.dict(
                os.environ,
                {
                    "DISCORD_BOT_TOKEN": "",
                    "DISCORD_DAILY_SUMMARY_CHANNEL_ID": "",
                },
                clear=True,
            ):
                load_local_project_env(root)
                self.assertEqual(os.environ["DISCORD_BOT_TOKEN"], "from_env")
                self.assertEqual(os.environ["DISCORD_DAILY_SUMMARY_CHANNEL_ID"], "456")


if __name__ == "__main__":
    unittest.main()
