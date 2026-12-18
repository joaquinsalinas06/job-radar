"""Claude through your subscription (Claude Agent SDK + the logged-in Claude Code CLI).

Claude never gets file, shell or database tools: job posts are untrusted text. It gets
data in the prompt and returns JSON that the backend validates and applies.
"""
import asyncio
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator, Optional

import structlog

from apps.api.config import get_settings
from services.llm.base import AIClient
from services.ranking_config import load_ranking

logger = structlog.get_logger(__name__)

PROJECT_ROOT = Path(__file__).parent.parent.parent
_TIMEOUT = 600.0
_gate: Optional[tuple[object, asyncio.Semaphore]] = None


def _semaphore() -> asyncio.Semaphore:
    global _gate
    loop = asyncio.get_running_loop()
    if _gate is None or _gate[0] is not loop:
        _gate = (loop, asyncio.Semaphore(load_ranking().concurrency.get("claude", 2)))
    return _gate[1]


class ClaudeError(RuntimeError):
    pass


class QuotaStop(ClaudeError):
    """The quota ran out, or going on would be billed as extra usage."""


# Anything here would make the CLI bill an API account instead of your subscription.
_BILLING_ENV = (
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
)


def status_path() -> Path:
    return Path(get_settings().data_dir) / "claude_status.json"


def read_status() -> dict:
    try:
        return json.loads(status_path().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _remember(**values: object) -> None:
    data = {**read_status(), **values, "checked_at": datetime.now(timezone.utc).isoformat()}
    status_path().parent.mkdir(parents=True, exist_ok=True)
    status_path().write_text(json.dumps(data, default=str), encoding="utf-8")


def check_subscription(init: dict, config_dir: str = "") -> None:
    """The CLI says where its credential came from; "none" means your claude.ai login."""
    source = init.get("apiKeySource")
    if config_dir:
        _remember(batch_account={"api_key_source": source, "model": init.get("model"), "config_dir": config_dir})
    else:
        _remember(api_key_source=source, model=init.get("model"))
    if source not in (None, "none"):
        raise ClaudeError(f"Bloqueado: Claude usaría una API key ({source}) y eso gasta créditos")


async def _messages(prompt: str, *, schema: Optional[dict] = None, tools: tuple[str, ...] = (),
                    system: str = "", max_turns: int = 30, partial: bool = False,
                    model: str = "", config_dir: str = "") -> AsyncIterator[object]:
    from claude_agent_sdk import ClaudeAgentOptions, RateLimitEvent, SystemMessage, query

    for name in _BILLING_ENV:
        os.environ.pop(name, None)

    options = ClaudeAgentOptions(
        cwd=str(PROJECT_ROOT),
        setting_sources=["project"],  # loads .claude/skills on demand
        tools=list(tools),
        allowed_tools=list(tools),
        permission_mode="dontAsk",
        strict_mcp_config=True,
        max_turns=max_turns,
        model=model or load_ranking().claude_model,
        # another logged-in account (CLAUDE_CONFIG_DIR) for work you want billed to its quota
        env={"CLAUDE_CONFIG_DIR": os.path.expanduser(config_dir)} if config_dir else {},
        system_prompt=system or None,
        include_partial_messages=partial,
        output_format={"type": "json_schema", "schema": schema} if schema else None,
    )
    async with _semaphore():
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, SystemMessage) and message.subtype == "init":
                check_subscription(message.data, config_dir)
            elif isinstance(message, RateLimitEvent):
                info = message.rate_limit_info
                _remember(**{"batch_rate_limit" if config_dir else "rate_limit": {
                    k: getattr(info, k, None) for k in ("status", "utilization", "resets_at", "rate_limit_type")}})
                if info.rate_limit_type == "overage" or info.status == "rejected":
                    raise QuotaStop("Cuota agotada o cobro extra: me detengo para no gastar de más")
            yield message


def _checked(result):
    if result is None or result.is_error:
        detail = getattr(result, "result", None) or getattr(result, "subtype", "no result")
        raise ClaudeError(f"Claude failed: {str(detail)[:300]}")
    return result


async def _run(prompt: str, **kwargs):
    from claude_agent_sdk import ResultMessage

    async def consume():
        result = None
        async for message in _messages(prompt, **kwargs):
            if isinstance(message, ResultMessage):
                result = message
        return result

    return _checked(await asyncio.wait_for(consume(), timeout=_TIMEOUT))


async def stream_text(prompt: str, system: str, tools: tuple[str, ...] = ()) -> AsyncIterator[str]:
    """Yields the answer as it is written."""
    from claude_agent_sdk import ResultMessage, StreamEvent

    sent = False
    result = None
    async for message in _messages(prompt, system=system, tools=tools, max_turns=8, partial=True):
        if isinstance(message, StreamEvent):
            delta = message.event.get("delta", {})
            if delta.get("type") == "text_delta":
                sent = True
                yield delta["text"]
        elif isinstance(message, ResultMessage):
            result = message
    _checked(result)
    if not sent and result.result:
        yield result.result


async def run_skill(skill: str, payload: dict, schema: dict, tools: tuple[str, ...] = (),
                    model: str = "", config_dir: str = "") -> dict:
    """Invoke .claude/skills/<skill> with a JSON payload and get JSON back."""
    prompt = f"/{skill} {json.dumps(payload, ensure_ascii=False)}"
    result = await _run(prompt, schema=schema, tools=tools, model=model, config_dir=config_dir)
    output = result.structured_output
    if not isinstance(output, dict):
        raise ClaudeError(f"Claude returned no structured output for /{skill}")
    logger.info("claude.skill_done", skill=skill, turns=result.num_turns)
    return output


def claude_available() -> bool:
    return shutil.which("claude") is not None


class ClaudeClient(AIClient):
    async def chat(self, prompt: str, system: str = "") -> str:
        return (await _run(prompt, system=system, max_turns=3)).result or ""

    async def embed(self, text: str) -> list[float]:
        raise NotImplementedError("Claude has no embeddings; use get_embed_client()")

    async def is_available(self) -> bool:
        return claude_available()
