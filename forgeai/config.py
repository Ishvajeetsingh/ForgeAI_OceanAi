import time
from collections.abc import MutableMapping
from typing import Any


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


def chat_json(messages, schema_hint=None, temperature: float = 0.1, max_tokens: int = 2048, extra_body: dict | None = None) -> dict:
    import openai
    from openai import OpenAI

    client = OpenAI(
        base_url="https://api.nvidia.com/v1",
        api_key=None,
    )

    completion_kwargs = {
        "model": "z-ai/glm-5.3-flash",
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    if extra_body is None:
        extra_body = {"chat_template_kwargs": {"enable_thinking": False}}
    completion_kwargs["extra_body"] = extra_body

    response = client.chat.completions.create(**completion_kwargs)
    msg = response.choices[0].message
    raw = msg.content or getattr(msg, "reasoning_content", None) or ""
    content = raw.strip()

    try:
        result = json.loads(content)
        if schema_hint is not None:
            from pydantic import BaseModel
            BaseModel.model_validate(result)
        return result
    except (json.JSONDecodeError, Exception):
        start = content.find("{")
        end = content.rfind("}") + 1
        if start >= 0 and end > start:
            result = json.loads(content[start:end])
            if schema_hint is not None:
                from pydantic import BaseModel
                BaseModel.model_validate(result)
            return result
        return {"answer": content, "citations": [], "used_tools": [], "refused": False, "confidence": 0.0}


import json