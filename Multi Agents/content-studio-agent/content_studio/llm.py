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

from .config import FALLBACK_PRICE, PRICES, get_settings

T = TypeVar("T", bound=BaseModel)


@dataclass
class Usage:
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0

    @property
    def cost_usd(self) -> float:
        pin, pout = PRICES.get(self.model, FALLBACK_PRICE)
        return (self.tokens_in * pin + self.tokens_out * pout) / 1_000_000


class LLMError(RuntimeError):
    def __init__(self, msg: str, usage: "Usage | None" = None):
        super().__init__(msg)
        self.usage = usage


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


# Groq retires models now and then. When the configured one is gone, ask Groq what
# this key can use and pick the best chat model, in this order of preference.
MODEL_PREFERENCE = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "meta-llama/llama-4-maverick-17b-128e-instruct",
                    "qwen/qwen3-32b", "meta-llama/llama-4-scout-17b-16e-instruct", "openai/gpt-oss-20b", "llama-3.1-8b-instant"]
NOT_CHAT = ("whisper", "guard", "tts", "orpheus", "playai", "embed", "safeguard")
_resolved: dict[tuple[str, str], str] = {}  # (key fingerprint, configured model) -> model that works


def list_models(api_key: str) -> list[str]:
    """Model ids this Groq key can use."""
    import httpx

    r = httpx.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {api_key}"}, timeout=15)
    r.raise_for_status()
    return [m["id"] for m in r.json().get("data", []) if m.get("active", True)]


def pick_model(available: list[str], avoid: str = "") -> str | None:
    chat = [m for m in available if m != avoid and not any(x in m.lower() for x in NOT_CHAT)]
    for m in MODEL_PREFERENCE:
        if m in chat:
            return m
    return chat[0] if chat else None


class AgnoGroqLLM(LLM):
    """Calls Groq through an Agno agent with a JSON output schema."""

    def __init__(self, model: str, api_key: str, retries: int = 1):
        self.model = model
        self.api_key = api_key
        self.retries = retries

    def _fingerprint(self) -> str:
        import hashlib

        return hashlib.sha256(self.api_key.encode()).hexdigest()[:12]

    def structured(self, role, system, prompt, schema, mock=None):
        from agno.agent import Agent
        from agno.models.groq import Groq
        from agno.run.base import RunStatus

        configured = self.model
        self.model = _resolved.get((self._fingerprint(), configured), configured)
        switched = False
        last_err: Exception | None = None
        spent = Usage(model=self.model)
        t0 = time.time()
        attempt = 0
        while attempt <= self.retries:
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
                m = out.metrics
                spent.tokens_in += int(getattr(m, "input_tokens", 0) or 0)
                spent.tokens_out += int(getattr(m, "output_tokens", 0) or 0)
                # Agno does not raise on a provider error: it returns status=error with the error text as content.
                if getattr(out, "status", None) == RunStatus.error:
                    msg = str(out.content)[:500]
                    if "model_not_found" in msg and not switched:
                        # The model was retired or this key can't use it: switch to one it can. This costs no retry.
                        try:
                            better = pick_model(list_models(self.api_key), avoid=self.model)
                        except Exception as exc:
                            raise LLMError(f"{role}: the model {self.model} is not available to this key, and the list of models could not be read: {exc}. "
                                           "Set AGENT_MODEL in the secrets to a model from console.groq.com/docs/models.", spent) from exc
                        if not better:
                            raise LLMError(f"{role}: Groq lists no usable chat model for this key.", spent)
                        _resolved[(self._fingerprint(), configured)] = better
                        self.model, spent.model, switched = better, better, True
                        continue
                    if attempt < self.retries and ("rate_limit" in msg or "429" in msg or "503" in msg):
                        time.sleep(5 * (attempt + 1))
                        last_err = LLMError(msg)
                        attempt += 1
                        continue
                    raise LLMError(f"{role}: the model call failed: {msg}", spent)
                obj = _parse(out.content, schema)
                spent.seconds = time.time() - t0
                return obj, spent
            except (ValidationError, json.JSONDecodeError) as exc:
                last_err = exc
            except LLMError as exc:
                if exc.usage is not None:
                    raise
                last_err = exc
            attempt += 1
        spent.seconds = time.time() - t0
        raise LLMError(f"{role}: no valid answer after {self.retries + 1} attempts: {last_err}", spent)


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
