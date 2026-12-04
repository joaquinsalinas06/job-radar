import structlog
from httpx import AsyncClient, ConnectError, TimeoutException

from apps.api.config import get_settings
from services.llm.base import AIClient

logger = structlog.get_logger(__name__)

_CHAT_MODEL = "gemini-1.5-flash"
_EMBED_MODEL = "text-embedding-004"
_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiClient(AIClient):
    def __init__(self) -> None:
        self._api_key = get_settings().gemini_api_key

    async def chat(self, prompt: str, system: str = "") -> str:
        contents = []
        if system:
            contents.append({"role": "user", "parts": [{"text": system}]})
            contents.append({"role": "model", "parts": [{"text": "Understood."}]})
        contents.append({"role": "user", "parts": [{"text": prompt}]})

        async with AsyncClient(timeout=120.0) as client:
            try:
                response = await client.post(
                    f"{_BASE_URL}/models/{_CHAT_MODEL}:generateContent",
                    params={"key": self._api_key},
                    json={"contents": contents},
                )
                response.raise_for_status()
                data = response.json()
                return data["candidates"][0]["content"]["parts"][0]["text"]
            except ConnectError:
                logger.error("gemini_unavailable", operation="chat")
                raise
            except TimeoutException:
                logger.error("gemini_timeout", operation="chat")
                raise

    async def embed(self, text: str) -> list[float]:
        async with AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{_BASE_URL}/models/{_EMBED_MODEL}:embedContent",
                    params={"key": self._api_key},
                    json={"model": f"models/{_EMBED_MODEL}", "content": {"parts": [{"text": text}]}},
                )
                response.raise_for_status()
                return response.json()["embedding"]["values"]
            except ConnectError:
                logger.error("gemini_unavailable", operation="embed")
                raise
            except TimeoutException:
                logger.error("gemini_timeout", operation="embed")
                raise

    async def is_available(self) -> bool:
        if not self._api_key:
            return False
        async with AsyncClient(timeout=5.0) as client:
            try:
                response = await client.get(
                    f"{_BASE_URL}/models",
                    params={"key": self._api_key},
                )
                return response.status_code == 200
            except (ConnectError, TimeoutException):
                return False
