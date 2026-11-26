import os
import json
import re
import logging
from collections.abc import MutableMapping
from typing import Any

from dotenv import load_dotenv

# Load .env from workspace root
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY") or os.getenv("OPENAI_API_KEY")
NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
FORGEAI_MODEL = os.getenv("FORGEAI_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")
FORGEAI_FALLBACK_MODEL = os.getenv("FORGEAI_FALLBACK_MODEL", "minimaxai/minimax-m3.1-flash")
logger = logging.getLogger(__name__)


class BudgetTracker:
    def __init__(self):
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0
        self.latency_sec = 0.0
        self.llm_calls = 0

    def check_budget(self, max_tokens: int | None = None, max_seconds: float | None = None) -> bool:
        if max_tokens is not None and self.total_tokens >= max_tokens:
            return False
        if max_seconds is not None and self.latency_sec >= max_seconds:
            return False
        return True


def chat_json(messages, schema_hint=None, temperature: float = 0.1, max_tokens: int = 3000, extra_body: dict | None = None) -> dict:
    """Call NVIDIA's OpenAI-compatible API and parse a JSON response.

    Each configured model gets one attempt. API and parse failures are logged;
    the fallback model is tried before returning a non-empty structured result.
    """
    if not NVIDIA_API_KEY:
        logger.error("NVIDIA_API_KEY is not configured; cannot call chat completion API")
        return {"answer": "The language model is unavailable because no API key is configured.",
                "citations": [], "used_tools": [], "refused": False, "confidence": 0.0}

    from openai import OpenAI

    def parse_response(response: Any) -> dict:
        msg = response.choices[0].message
        content = (msg.content or "").strip()
        reasoning = (getattr(msg, "reasoning_content", None) or "").strip()
        raw = content or reasoning
        if not raw:
            raise ValueError("model returned an empty message")
        cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw, flags=re.IGNORECASE)
        try:
            result = json.loads(cleaned)
        except json.JSONDecodeError:
            start, end = cleaned.find("{"), cleaned.rfind("}")
            if start < 0:
                # Keep useful plain-text model output rather than discarding it.
                if not content:
                    raise ValueError("model returned reasoning without a final answer")
                result = {"answer": cleaned}
            else:
                # Models sometimes append commentary or a second JSON example.
                # Decode the first complete object and ignore trailing prose.
                result, _ = json.JSONDecoder().raw_decode(cleaned[start:])
        if not isinstance(result, dict):
            raise ValueError("model response JSON was not an object")
        if schema_hint is not None and hasattr(schema_hint, "model_validate"):
            schema_hint.model_validate(result)
        return result

    client = OpenAI(api_key=NVIDIA_API_KEY, base_url=NVIDIA_BASE_URL, timeout=30.0)
    models = list(dict.fromkeys(m for m in (FORGEAI_MODEL, FORGEAI_FALLBACK_MODEL) if m))
    last_error: Exception | None = None
    for model in models:
        kwargs = {"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        if extra_body:
            kwargs["extra_body"] = extra_body
        try:
            return parse_response(client.chat.completions.create(**kwargs))
        except Exception as exc:
            last_error = exc
            logger.warning("chat_json request failed for model %s: %s", model, exc)
            unsupported_body = extra_body and (
                getattr(exc, "status_code", None) == 400
                or any(term in str(exc).lower() for term in ("extra_body", "chat_template_kwargs", "unsupported parameter", "unknown parameter"))
            )
            if unsupported_body:
                # Some NVIDIA compatible endpoints reject template-specific body fields.
                kwargs.pop("extra_body", None)
                try:
                    return parse_response(client.chat.completions.create(**kwargs))
                except Exception as retry_exc:
                    last_error = retry_exc
                    logger.warning("chat_json retry without extra_body failed for model %s: %s", model, retry_exc)
    logger.error("chat_json failed for all configured models: %s", last_error)
    return {"answer": f"The language model request failed: {last_error}",
            "citations": [], "used_tools": [], "refused": False, "confidence": 0.0}


import json
