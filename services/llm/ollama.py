import structlog
from httpx import AsyncClient, ConnectError, TimeoutException

from apps.api.config import get_settings
from services.llm.base import AIClient

logger = structlog.get_logger(__name__)


class OllamaClient(AIClient):
    def __init__(self) -> None:
        settings = get_settings()
        self._base_url = settings.ollama_host
        self._embed_model = settings.ollama_embed_model
        self._chat_model = settings.ollama_chat_model

    async def embed(self, text: str) -> list[float]:
        async with AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{self._base_url}/api/embeddings",
                    json={"model": self._embed_model, "prompt": text},
                )
                response.raise_for_status()
                return response.json()["embedding"]
            except ConnectError:
                logger.error("ollama_unavailable", url=self._base_url, operation="embed")
                raise
            except TimeoutException:
                logger.error("ollama_timeout", operation="embed", timeout=30)
                raise

    async def chat(self, prompt: str, system: str = "") -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        async with AsyncClient(timeout=120.0) as client:
            try:
                response = await client.post(
                    f"{self._base_url}/api/chat",
                    json={"model": self._chat_model, "messages": messages, "stream": False},
                )
                response.raise_for_status()
                return response.json()["message"]["content"]
            except ConnectError:
                logger.error("ollama_unavailable", url=self._base_url, operation="chat")
                raise
            except TimeoutException:
                logger.error("ollama_timeout", operation="chat", timeout=120)
                raise

    async def is_available(self) -> bool:
        async with AsyncClient(timeout=5.0) as client:
            try:
                response = await client.get(f"{self._base_url}/api/tags")
                return response.status_code == 200
            except (ConnectError, TimeoutException):
                return False

    async def _health_check(self) -> bool:
        return await self.is_available()
