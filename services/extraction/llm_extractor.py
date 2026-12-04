import json
import re
from pathlib import Path

import structlog
from jinja2 import Environment, FileSystemLoader

from services.llm.base import AIClient
from services.llm.factory import get_ai_client

logger = structlog.get_logger(__name__)

_TEMPLATES_DIR = Path(__file__).parent.parent.parent / "templates" / "prompts"
_jinja_env = Environment(loader=FileSystemLoader(str(_TEMPLATES_DIR)), autoescape=False)


def _render(template_name: str, **kwargs: object) -> str:
    return _jinja_env.get_template(template_name).render(**kwargs)


def _parse_json_list(raw: str) -> list[str]:
    cleaned = re.sub(r"```(?:json)?\s*|\s*```", "", raw).strip()
    try:
        result = json.loads(cleaned)
        if isinstance(result, list):
            return [str(item) for item in result]
    except (json.JSONDecodeError, ValueError):
        pass
    return []


def _validate_against_source(items: list[str], description: str) -> list[str]:
    desc_lower = description.lower()
    return [item for item in items if item.lower() in desc_lower]


async def extract_stack(description: str, client: AIClient | None = None) -> list[str]:
    c = client or get_ai_client()
    prompt = _render("extract_stack.j2", description=description[:4000])
    try:
        raw = await c.chat(prompt)
        items = _parse_json_list(raw)
        validated = _validate_against_source(items, description)
        logger.info("stack_extracted", total=len(items), validated=len(validated))
        return validated
    except Exception as exc:
        logger.error("stack_extraction_failed", error=str(exc))
        return []


async def extract_ats_keywords(description: str, client: AIClient | None = None) -> list[str]:
    c = client or get_ai_client()
    prompt = _render("extract_keywords.j2", description=description[:4000])
    try:
        raw = await c.chat(prompt)
        items = _parse_json_list(raw)
        logger.info("keywords_extracted", count=len(items))
        return items
    except Exception as exc:
        logger.error("keywords_extraction_failed", error=str(exc))
        return []
