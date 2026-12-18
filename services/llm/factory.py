from apps.api.config import get_settings
from services.llm.base import AIClient


def get_ai_client() -> AIClient:
    provider = get_settings().ai_provider
    match provider:
        case "claude":
            from services.llm.claude import ClaudeClient
            return ClaudeClient()
        case "gemini":
            from services.llm.gemini import GeminiClient
            return GeminiClient()
        case "openrouter":
            from services.llm.openrouter import OpenRouterClient
            return OpenRouterClient()
        case "groq":
            from services.llm.groq_client import GroqClient
            return GroqClient()
        case _:
            from services.llm.ollama import OllamaClient
            return OllamaClient()


def get_embed_client() -> AIClient:
    """Embeddings are always local: free, and the vector table is fixed at 768 dims."""
    from services.llm.ollama import OllamaClient

    return OllamaClient()
