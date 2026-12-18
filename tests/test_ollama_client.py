import pytest

from services.llm.client import OllamaClient


async def _ollama_running() -> bool:
    client = OllamaClient()
    return await client._health_check()


async def test_health_check_returns_bool():
    client = OllamaClient()
    result = await client._health_check()
    assert isinstance(result, bool)


async def test_embed_returns_floats():
    if not await _ollama_running():
        pytest.skip("Ollama not running")
    client = OllamaClient()
    embedding = await client.embed("Backend engineer with Python experience.")
    assert isinstance(embedding, list)
    assert len(embedding) > 0
    assert all(isinstance(v, float) for v in embedding)


async def test_chat_returns_string():
    import httpx

    tags = httpx.get("http://localhost:11434/api/tags", timeout=5).json()
    if not any(m["name"].startswith("llama3.1") for m in tags.get("models", [])):
        pytest.skip("chat model not pulled")
    if not await _ollama_running():
        pytest.skip("Ollama not running")
    client = OllamaClient()
    response = await client.chat("Say hello in one word.")
    assert isinstance(response, str)
    assert len(response) > 0
