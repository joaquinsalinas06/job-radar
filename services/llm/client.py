# Backward-compat re-export — new code should import from services.llm.ollama
from services.llm.ollama import OllamaClient as OllamaClient  # noqa: F401
