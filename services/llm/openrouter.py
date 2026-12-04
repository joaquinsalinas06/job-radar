import structlog
from httpx import AsyncClient, ConnectError, TimeoutException

from apps.api.config import get_settings
from services.llm.base import AIClient

logger = structlog.get_logger(__name__)

_BASE_URL = "https://openrouter.ai/api/v1"


class OpenRouterClient(AIClient):
    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.openrouter_api_key
        self._model = settings.openrouter_model

    async def chat(self, prompt: str, system: str = "") -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        async with AsyncClient(timeout=120.0) as client:
            try:
                response = await client.post(
                    f"{_BASE_URL}/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={"model": self._model, "messages": messages},
                )
                response.raise_for_status()
                return response.json()["choices"][0]["message"]["content"]
            except ConnectError:
                logger.error("openrouter_unavailable", operation="chat")
                raise
            except TimeoutException:
                logger.error("openrouter_timeout", operation="chat")
                raise

    async def embed(self, text: str) -> list[float]:
        async with AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{_BASE_URL}/embeddings",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={"model": "openai/text-embedding-3-small", "input": text},
                )
                response.raise_for_status()
                return response.json()["data"][0]["embedding"]
            except ConnectError:
                logger.error("openrouter_unavailable", operation="embed")
                raise
            except TimeoutException:
                logger.error("openrouter_timeout", operation="embed")
                raise

    async def is_available(self) -> bool:
        if not self._api_key:
            return False
        async with AsyncClient(timeout=5.0) as client:
            try:
                response = await client.get(
                    f"{_BASE_URL}/models",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                )
                return response.status_code == 200
            except (ConnectError, TimeoutException):
                return False
