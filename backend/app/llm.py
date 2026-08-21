"""OpenAI wrapper: every agent call returns a validated Pydantic object.

Uses JSON mode + schema-in-prompt + one repair retry, which is robust across
SDK/model versions. Key comes from backend/.env (OPENAI_API_KEY).
"""
import json
import os
from pathlib import Path
from typing import TypeVar

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, ValidationError

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
T = TypeVar("T", bound=BaseModel)

_client: OpenAI | None = None


def client() -> OpenAI:
    global _client
    if _client is None:
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY missing - add it to backend/.env")
        _client = OpenAI()
    return _client


def call_structured(system: str, user: str, schema: type[T], temperature: float = 0.2) -> T:
    schema_json = json.dumps(schema.model_json_schema(), indent=None)
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content":
            f"{user}\n\nRespond ONLY with a JSON object matching this JSON schema "
            f"(no markdown, no commentary):\n{schema_json}"},
    ]
    last_err: Exception | None = None
    for _ in range(2):
        resp = client().chat.completions.create(
            model=MODEL, messages=messages,
            response_format={"type": "json_object"}, temperature=temperature)
        text = resp.choices[0].message.content or ""
        try:
            return schema.model_validate_json(text)
        except ValidationError as e:
            last_err = e
            messages.append({"role": "assistant", "content": text})
            messages.append({"role": "user", "content":
                             f"That JSON failed validation: {e}. Return corrected JSON only."})
    raise RuntimeError(f"LLM output failed validation twice: {last_err}")
