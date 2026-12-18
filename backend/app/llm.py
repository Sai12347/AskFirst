from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Optional, Type, TypeVar

import httpx
from pydantic import BaseModel

from app.schemas import RunCost, UsageRecord

T = TypeVar("T", bound=BaseModel)

# Approximate USD per 1M tokens (input, output). Gemini free tier is $0,
# but we still track paid-equivalent reference pricing for transparency.
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.0-flash": (0.10, 0.40),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "claude-3-5-haiku-latest": (0.80, 4.00),
    "claude-3-5-sonnet-latest": (3.00, 15.00),
    "mock-discovery-v1": (0.0, 0.0),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(model, (0.15, 0.60))
    return round((input_tokens * in_rate + output_tokens * out_rate) / 1_000_000, 6)


def _extract_json_block(text: str) -> str:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


class LLMClient:
    """Model-agnostic LLM wrapper supporting Gemini, OpenAI, Anthropic, and deterministic Mock."""

    def __init__(self, provider: Optional[str] = None, model: Optional[str] = None) -> None:
        raw_provider = (provider or os.getenv("LLM_PROVIDER") or "gemini").strip().lower()
        self.provider = raw_provider
        self.model = model or self._default_model(raw_provider)

        # Auto-fallback to mock if selected live provider has no API key configured
        if self.provider != "mock" and not self._has_api_key(self.provider):
            self.provider = "mock"
            self.model = "mock-discovery-v1"

    @staticmethod
    def _default_model(provider: str) -> str:
        if provider == "gemini":
            return os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        if provider == "openai":
            return os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        if provider == "anthropic":
            return os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest")
        return "mock-discovery-v1"

    @staticmethod
    def _has_api_key(provider: str) -> bool:
        if provider == "gemini":
            return bool(os.getenv("GEMINI_API_KEY"))
        if provider == "openai":
            return bool(os.getenv("OPENAI_API_KEY"))
        if provider == "anthropic":
            return bool(os.getenv("ANTHROPIC_API_KEY"))
        return True

    def complete_json(
        self,
        *,
        stage: str,
        system_prompt: str,
        user_prompt: str,
        response_model: Type[T],
        run_cost: RunCost,
        mock_factory: Optional[Any] = None,
    ) -> T:
        started = time.perf_counter()

        if self.provider == "mock":
            if mock_factory is None:
                raise RuntimeError(f"No mock_factory provided for stage={stage}")
            payload = mock_factory()
            in_tok = max(60, len(system_prompt + user_prompt) // 4)
            out_tok = max(40, len(json.dumps(payload)) // 4)
            parsed = response_model.model_validate(payload)
        else:
            try:
                raw_text, in_tok, out_tok = self._call_provider(system_prompt, user_prompt)
                json_str = _extract_json_block(raw_text)
                parsed = response_model.model_validate_json(json_str)
            except Exception:
                if mock_factory is None:
                    raise
                payload = mock_factory()
                in_tok = max(60, len(system_prompt + user_prompt) // 4)
                out_tok = max(40, len(json.dumps(payload)) // 4)
                parsed = response_model.model_validate(payload)

        latency_ms = int((time.perf_counter() - started) * 1000)
        cost = estimate_cost_usd(self.model, in_tok, out_tok)
        rec = UsageRecord(
            stage=stage,
            provider=self.provider,
            model=self.model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            latency_ms=latency_ms,
        )
        run_cost.calls.append(rec)
        run_cost.total_input_tokens += in_tok
        run_cost.total_output_tokens += out_tok
        run_cost.total_cost_usd = round(run_cost.total_cost_usd + cost, 6)
        return parsed

    def complete_text(
        self,
        *,
        stage: str,
        system_prompt: str,
        user_prompt: str,
        run_cost: RunCost,
        mock_factory: Optional[Any] = None,
    ) -> str:
        started = time.perf_counter()

        if self.provider == "mock":
            if mock_factory is None:
                raise RuntimeError(f"No mock_factory provided for stage={stage}")
            text = str(mock_factory()).strip()
            in_tok = max(60, len(system_prompt + user_prompt) // 4)
            out_tok = max(12, len(text) // 4)
        else:
            try:
                raw_text, in_tok, out_tok = self._call_provider(system_prompt, user_prompt, json_mode=False)
                text = raw_text.strip()
            except Exception:
                if mock_factory is None:
                    raise
                text = str(mock_factory()).strip()
                in_tok = max(60, len(system_prompt + user_prompt) // 4)
                out_tok = max(12, len(text) // 4)

        latency_ms = int((time.perf_counter() - started) * 1000)
        cost = estimate_cost_usd(self.model, in_tok, out_tok)
        rec = UsageRecord(
            stage=stage,
            provider=self.provider,
            model=self.model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            latency_ms=latency_ms,
        )
        run_cost.calls.append(rec)
        run_cost.total_input_tokens += in_tok
        run_cost.total_output_tokens += out_tok
        run_cost.total_cost_usd = round(run_cost.total_cost_usd + cost, 6)
        return text

    def _call_provider(
        self, system_prompt: str, user_prompt: str, json_mode: bool = True
    ) -> tuple[str, int, int]:
        if self.provider == "gemini":
            return self._call_gemini(system_prompt, user_prompt, json_mode=json_mode)
        if self.provider == "openai":
            return self._call_openai(system_prompt, user_prompt, json_mode=json_mode)
        if self.provider == "anthropic":
            return self._call_anthropic(system_prompt, user_prompt)
        raise ValueError(f"Unsupported LLM_PROVIDER: {self.provider}")

    def _call_gemini(
        self, system_prompt: str, user_prompt: str, json_mode: bool = True
    ) -> tuple[str, int, int]:
        api_key = os.environ["GEMINI_API_KEY"]
        gen_config: dict[str, Any] = {"temperature": 0.2}
        if json_mode:
            gen_config["responseMimeType"] = "application/json"
        body = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": gen_config,
        }
        candidates = [self.model]
        for fallback_model in ("gemini-2.5-flash", "gemini-2.0-flash"):
            if fallback_model not in candidates:
                candidates.append(fallback_model)

        last_err: Optional[Exception] = None
        with httpx.Client(timeout=25.0) as client:
            for model_name in candidates:
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model_name}:generateContent?key={api_key}"
                )
                try:
                    resp = client.post(url, json=body)
                    if resp.status_code in (400, 404):
                        last_err = httpx.HTTPStatusError(
                            f"Model {model_name} unavailable ({resp.status_code})",
                            request=resp.request,
                            response=resp,
                        )
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    self.model = model_name
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    usage = data.get("usageMetadata", {})
                    return text, int(usage.get("promptTokenCount", 0)), int(usage.get("candidatesTokenCount", 0))
                except Exception as exc:
                    last_err = exc
                    continue
        if last_err is not None:
            raise last_err
        raise RuntimeError("Gemini request failed.")

    def _call_openai(
        self, system_prompt: str, user_prompt: str, json_mode: bool = True
    ) -> tuple[str, int, int]:
        api_key = os.environ["OPENAI_API_KEY"]
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}"}
        body: dict[str, Any] = {
            "model": self.model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return text, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))

    def _call_anthropic(self, system_prompt: str, user_prompt: str) -> tuple[str, int, int]:
        api_key = os.environ["ANTHROPIC_API_KEY"]
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        body = {
            "model": self.model,
            "max_tokens": 2048,
            "temperature": 0.2,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
        text = data["content"][0]["text"]
        usage = data.get("usage", {})
        return text, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
