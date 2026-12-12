"""Optional Gemini API web search using Google's Search grounding."""
from __future__ import annotations

import os
import requests


class GeminiWebSearch:
    """Ground answers with Google Search through the Gemini Developer API."""

    MODEL = "gemini-2.5-flash"
    ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, api_key: str | None = None, *, timeout: int = 45):
        self.api_key = str(api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
        self.timeout = max(5, min(120, int(timeout)))

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    @staticmethod
    def _extract_candidate(payload: dict) -> tuple[str, list[dict]]:
        candidates = payload.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini не вернул кандидатов ответа.")
        candidate = candidates[0]
        parts = (candidate.get("content") or {}).get("parts") or []
        answer = "\n".join(
            str(part.get("text", "")).strip()
            for part in parts
            if isinstance(part, dict) and part.get("text")
        ).strip()
        if not answer:
            raise ValueError("Gemini вернул пустой ответ.")
        metadata = candidate.get("groundingMetadata") or {}
        chunks = metadata.get("groundingChunks") or []
        sources = []
        seen = set()
        for chunk in chunks:
            web = chunk.get("web") if isinstance(chunk, dict) else None
            if not isinstance(web, dict):
                continue
            url = str(web.get("uri", "")).strip()
            title = str(web.get("title", "")).strip() or url
            if not url.startswith(("https://", "http://")) or url in seen:
                continue
            seen.add(url)
            sources.append({"title": title, "url": url, "snippet": ""})
        return answer, sources

    def search(self, query: str) -> dict:
        query = str(query or "").strip()
        if not query:
            return {"online": False, "error": "Пустой поисковый запрос."}
        if not self.enabled:
            return {"online": False, "error": "Не задан GEMINI_API_KEY."}

        prompt = (
            "Ответь по-русски на запрос пользователя, используя Google Search. "
            "Отделяй подтверждённые факты от предположений, учитывай актуальность "
            "источников и указывай даты, если они важны. Не выдумывай ссылки и факты. "
            "Если надёжных данных недостаточно или источники расходятся, прямо скажи об этом.\n\n"
            f"Запрос пользователя: {query}"
        )
        try:
            response = requests.post(
                self.ENDPOINT.format(model=self.MODEL),
                headers={
                    "x-goog-api-key": self.api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "tools": [{"google_search": {}}],
                    "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1800},
                },
                timeout=self.timeout,
            )
            if response.status_code in (401, 403):
                return {"online": False, "error": "Gemini отклонил API-ключ или доступ к API."}
            if response.status_code == 429:
                return {"online": False, "error": "Достигнут лимит Gemini API; переключаюсь на обычный поиск."}
            response.raise_for_status()
            payload = response.json()
            answer, sources = self._extract_candidate(payload)
            if sources:
                answer += "\n\nИсточники:\n" + "\n".join(
                    f"- {item['title']}: {item['url']}" for item in sources
                )
            else:
                # Grounding may be enabled but not actually used by the model.
                return {
                    "online": False,
                    "error": "Gemini не приложил проверяемые ссылки Google Search.",
                }
            return {
                "online": True,
                "engine": "Gemini + Google Search",
                "answer": answer,
                "results": sources,
            }
        except requests.Timeout:
            return {"online": False, "error": "Истекло время ожидания Gemini; переключаюсь на обычный поиск."}
        except requests.RequestException as exc:
            return {
                "online": False,
                "error": f"Gemini API недоступен ({exc.__class__.__name__}); переключаюсь на обычный поиск.",
            }
        except (ValueError, TypeError, KeyError):
            return {"online": False, "error": "Gemini вернул ответ в неожиданном формате."}
