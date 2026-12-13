"""The model layer.

Agents ask for a structured answer through `LLM.structured`. The default
implementation uses Agno with Groq. `MockLLM` answers without a model so the
app, the tests and the evals run with no API key.

Keeping this interface small is what lets the orchestration move from Agno to
LangGraph later without touching the agents' prompts or schemas.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Callable, TypeVar

from pydantic import BaseModel, ValidationError

from .config import PRICES, get_settings

T = TypeVar("T", bound=BaseModel)


@dataclass
class Usage:
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0

    @property
    def cost_usd(self) -> float:
        pin, pout = PRICES.get(self.model, (0.0, 0.0))
        return (self.tokens_in * pin + self.tokens_out * pout) / 1_000_000


class LLMError(RuntimeError):
    pass


class LLM:
    model: str = ""

    def structured(self, role: str, system: str, prompt: str, schema: type[T], mock: Callable[[], T] | None = None) -> tuple[T, Usage]:
        raise NotImplementedError


def _parse(content, schema: type[T]) -> T:
    if isinstance(content, schema):
        return content
    if isinstance(content, BaseModel):
        return schema.model_validate(content.model_dump())
    if isinstance(content, dict):
        return schema.model_validate(content)
    text = str(content or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise LLMError("The model did not return JSON.")
    return schema.model_validate(json.loads(text[start:end + 1]))


class AgnoGroqLLM(LLM):
    """Calls Groq through an Agno agent with a JSON output schema."""

    def __init__(self, model: str, api_key: str, retries: int = 1):
        self.model = model
        self.api_key = api_key
        self.retries = retries

    def structured(self, role, system, prompt, schema, mock=None):
        from agno.agent import Agent
        from agno.models.groq import Groq

        last_err: Exception | None = None
        for attempt in range(self.retries + 1):
            t0 = time.time()
            agent = Agent(
                name=role,
                model=Groq(id=self.model, api_key=self.api_key, temperature=0.2),
                instructions=system,
                output_schema=schema,
                use_json_mode=True,
                markdown=False,
            )
            try:
                out = agent.run(prompt if attempt == 0 else prompt + f"\n\nYour last answer was invalid: {last_err}. Reply with valid JSON only.")
                obj = _parse(out.content, schema)
                m = out.metrics
                usage = Usage(
                    model=self.model,
                    tokens_in=int(getattr(m, "input_tokens", 0) or 0),
                    tokens_out=int(getattr(m, "output_tokens", 0) or 0),
                    seconds=time.time() - t0,
                )
                return obj, usage
            except (ValidationError, LLMError, json.JSONDecodeError) as exc:
                last_err = exc
        raise LLMError(f"{role}: no valid answer after {self.retries + 1} attempts: {last_err}")


class MockLLM(LLM):
    """Returns the answer the caller's mock function builds. No network, no cost."""

    model = "mock"

    def structured(self, role, system, prompt, schema, mock=None):
        if mock is None:
            raise LLMError(f"No mock answer for {role}.")
        t0 = time.time()
        obj = mock()
        return obj, Usage(model="mock", tokens_in=len(system + prompt) // 4, tokens_out=len(obj.model_dump_json()) // 4, seconds=time.time() - t0)


def agent_llm() -> LLM:
    s = get_settings()
    return MockLLM() if s.mock else AgnoGroqLLM(s.agent_model, s.groq_api_key or "")


def improver_llm() -> LLM:
    s = get_settings()
    return MockLLM() if s.mock else AgnoGroqLLM(s.improver_model, s.groq_api_key or "")
