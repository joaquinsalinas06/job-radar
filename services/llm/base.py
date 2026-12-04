from abc import ABC, abstractmethod


class AIClient(ABC):
    @abstractmethod
    async def chat(self, prompt: str, system: str = "") -> str: ...

    @abstractmethod
    async def embed(self, text: str) -> list[float]: ...

    @abstractmethod
    async def is_available(self) -> bool: ...
