import unittest

from saga_scraping.content_taxonomy import classify_action_type, classify_competition_genre, classify_search_topics, webhook_env_name


class ContentTaxonomyTestCase(unittest.TestCase):
    def test_classify_search_topics_detects_ai_and_education(self):
        topics = classify_search_topics(
            "生成AI活用人材育成セミナーを開催します",
            "学校現場と企業向けにAI活用研修を行います。",
        )

        self.assertIn("AI", topics)
        self.assertIn("教育", topics)

    def test_classify_action_type_prioritizes_question_answer(self):
        action_type = classify_action_type(
            "【質問回答】公募型プロポーザルに関する質問への回答",
            source_type="proposal",
        )

        self.assertEqual(action_type, "question_answer")

    def test_webhook_env_name_uses_expected_suffix(self):
        self.assertEqual(webhook_env_name("PRESS", "result"), "PRESS_RESULT_WEBHOOK_URL")

    def test_classify_competition_genre_detects_it_dx(self):
        genre = classify_competition_genre(
            "業務システム刷新に関する公募型プロポーザル",
            "クラウド環境への移行とデータ活用を目的とする。",
            source_type="proposal",
        )

        self.assertEqual(genre, "IT・DX")


if __name__ == "__main__":
    unittest.main()
