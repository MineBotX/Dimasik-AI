import unittest
from unittest.mock import Mock, patch

from assistant.gemini_search import GeminiWebSearch


class GeminiWebSearchTests(unittest.TestCase):
    def test_extracts_answer_and_grounded_sources(self):
        answer, sources = GeminiWebSearch._extract_candidate({
            "candidates": [{
                "content": {"parts": [{"text": "Проверенный ответ."}]},
                "groundingMetadata": {
                    "groundingChunks": [
                        {"web": {"uri": "https://example.com/a", "title": "Источник"}},
                        {"web": {"uri": "https://example.com/a", "title": "Дубликат"}},
                    ]
                },
            }]
        })
        self.assertEqual(answer, "Проверенный ответ.")
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["url"], "https://example.com/a")

    def test_does_not_claim_success_without_grounded_sources(self):
        with patch("assistant.gemini_search.requests.post") as post:
            response = Mock()
            response.raise_for_status.return_value = None
            response.json.return_value = {
                "candidates": [{
                    "content": {"parts": [{"text": "Ответ без источников"}]},
                    "groundingMetadata": {"groundingChunks": []},
                }]
            }
            post.return_value = response
            result = GeminiWebSearch("test-key").search("проверить факт")
        self.assertFalse(result["online"])
        self.assertIn("ссылки", result["error"])

    def test_rate_limit_returns_fallback_result(self):
        with patch("assistant.gemini_search.requests.post") as post:
            response = Mock()
            response.status_code = 429
            post.return_value = response
            result = GeminiWebSearch("test-key").search("новости")
        self.assertFalse(result["online"])
        self.assertIn("лимит", result["error"])

    def test_missing_key_disables_gemini(self):
        search = GeminiWebSearch("")
        self.assertFalse(search.enabled)
        self.assertFalse(search.search("тест")["online"])


if __name__ == "__main__":
    unittest.main()
