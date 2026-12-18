from __future__ import annotations

import concurrent.futures
import json
import os
import re
import time
from typing import Any, Optional, Type, TypeVar

import httpx
from pydantic import BaseModel

from app.schemas import RunCost, UsageRecord

T = TypeVar("T", bound=BaseModel)

# Approximate USD per 1M tokens (input, output).
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.0-flash": (0.10, 0.40),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "claude-3-5-haiku-latest": (0.80, 4.00),
    "claude-3-5-sonnet-latest": (3.00, 15.00),
    "llama-3.3-70b-versatile": (0.59, 0.79),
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
    """Model-agnostic LLM wrapper supporting Gemini, OpenAI, Anthropic, Groq, Mock, and Fastest-Wins Racing."""

    def __init__(self, provider: Optional[str] = None, model: Optional[str] = None) -> None:
        raw_provider = (provider or os.getenv("LLM_PROVIDER") or "gemini").strip().lower()
        self.race_mode = raw_provider == "race" or os.getenv("LLM_RACE_MODE", "").lower() in {"1", "true", "yes"}
        self.candidates: list[tuple[str, str, str]] = self._discover_candidates()

        if raw_provider == "mock":
            self.provider = "mock"
            self.model = "mock-discovery-v1"
            self.race_mode = False
            return

        if self.race_mode and len(self.candidates) >= 2:
            self.provider = "race"
            self.model = " vs ".join(f"{p}:{m}" for p, m, _ in self.candidates)
            return

        self.provider = raw_provider if raw_provider != "race" else (self.candidates[0][0] if self.candidates else "mock")
        self.model = model or self._default_model(self.provider)

        if self.provider != "mock" and not self._has_api_key(self.provider):
            if self.candidates:
                self.provider, self.model, _ = self.candidates[0]
            else:
                self.provider = "mock"
                self.model = "mock-discovery-v1"

    @staticmethod
    def _default_model(provider: str) -> str:
        if provider in ("gemini", "gemini2"):
            return os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        if provider == "openai":
            return os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        if provider == "anthropic":
            return os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest")
        if provider == "groq":
            return os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        return "mock-discovery-v1"

    @staticmethod
    def _has_api_key(provider: str) -> bool:
        mapping = {
            "gemini": "GEMINI_API_KEY",
            "gemini2": "GEMINI_API_KEY_2",
            "openai": "OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "groq": "GROQ_API_KEY",
        }
        env_var = mapping.get(provider)
        return bool(os.getenv(env_var)) if env_var else True

    def _discover_candidates(self) -> list[tuple[str, str, str]]:
        """Return list of (provider_id, model_name, api_key) for every configured live key."""
        found: list[tuple[str, str, str]] = []
        if os.getenv("GEMINI_API_KEY"):
            found.append(("gemini", self._default_model("gemini"), os.environ["GEMINI_API_KEY"]))
        if os.getenv("GEMINI_API_KEY_2"):
            found.append(("gemini2", os.getenv("GEMINI_MODEL_2", self._default_model("gemini")), os.environ["GEMINI_API_KEY_2"]))
        if os.getenv("GROQ_API_KEY"):
            found.append(("groq", self._default_model("groq"), os.environ["GROQ_API_KEY"]))
        if os.getenv("OPENAI_API_KEY"):
            found.append(("openai", self._default_model("openai"), os.environ["OPENAI_API_KEY"]))
        if os.getenv("ANTHROPIC_API_KEY"):
            found.append(("anthropic", self._default_model("anthropic"), os.environ["ANTHROPIC_API_KEY"]))
        return found

    def _race_providers(
        self, system_prompt: str, user_prompt: str, json_mode: bool
    ) -> tuple[str, str, str, int, int]:
        """Fire all configured providers in parallel and return the first valid response."""
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=len(self.candidates))
        futures = {
            pool.submit(self._call_single, prov, mod, key, system_prompt, user_prompt, json_mode): (prov, mod)
            for prov, mod, key in self.candidates
        }
        last_err: Optional[Exception] = None
        pending = set(futures.keys())
        try:
            while pending:
                done, pending = concurrent.futures.wait(
                    pending, return_when=concurrent.futures.FIRST_COMPLETED
                )
                for fut in done:
                    prov, mod = futures[fut]
                    try:
                        text, used_model, in_tok, out_tok = fut.result()
                        if json_mode:
                            # Validate JSON extractability before declaring winner
                            json.loads(_extract_json_block(text))
                        for p in pending:
                            p.cancel()
                        return text, prov, used_model, in_tok, out_tok
                    except Exception as exc:
                        last_err = exc
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

        if last_err is not None:
            raise last_err
        raise RuntimeError("All raced LLM providers failed.")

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
        used_provider = self.provider
        used_model = self.model

        if self.provider == "mock":
            if mock_factory is None:
                raise RuntimeError(f"No mock_factory provided for stage={stage}")
            payload = mock_factory()
            in_tok = max(60, len(system_prompt + user_prompt) // 4)
            out_tok = max(40, len(json.dumps(payload)) // 4)
            parsed = response_model.model_validate(payload)
        else:
            try:
                if self.race_mode and len(self.candidates) >= 2:
                    raw_text, used_provider, used_model, in_tok, out_tok = self._race_providers(
                        system_prompt, user_prompt, json_mode=True
                    )
                else:
                    raw_text, used_model, in_tok, out_tok = self._call_single(
                        self.provider, self.model, self._key_for(self.provider), system_prompt, user_prompt, True
                    )
                json_str = _extract_json_block(raw_text)
                parsed = response_model.model_validate_json(json_str)
            except Exception:
                if mock_factory is None:
                    raise
                used_provider = "mock-fallback"
                used_model = "mock-discovery-v1"
                payload = mock_factory()
                in_tok = max(60, len(system_prompt + user_prompt) // 4)
                out_tok = max(40, len(json.dumps(payload)) // 4)
                parsed = response_model.model_validate(payload)

        latency_ms = int((time.perf_counter() - started) * 1000)
        cost = estimate_cost_usd(used_model, in_tok, out_tok)
        rec = UsageRecord(
            stage=stage,
            provider=used_provider,
            model=used_model,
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
        used_provider = self.provider
        used_model = self.model

        if self.provider == "mock":
            if mock_factory is None:
                raise RuntimeError(f"No mock_factory provided for stage={stage}")
            text = str(mock_factory()).strip()
            in_tok = max(60, len(system_prompt + user_prompt) // 4)
            out_tok = max(12, len(text) // 4)
        else:
            try:
                if self.race_mode and len(self.candidates) >= 2:
                    raw_text, used_provider, used_model, in_tok, out_tok = self._race_providers(
                        system_prompt, user_prompt, json_mode=False
                    )
                else:
                    raw_text, used_model, in_tok, out_tok = self._call_single(
                        self.provider, self.model, self._key_for(self.provider), system_prompt, user_prompt, False
                    )
                text = raw_text.strip()
            except Exception:
                if mock_factory is None:
                    raise
                used_provider = "mock-fallback"
                used_model = "mock-discovery-v1"
                text = str(mock_factory()).strip()
                in_tok = max(60, len(system_prompt + user_prompt) // 4)
                out_tok = max(12, len(text) // 4)

        latency_ms = int((time.perf_counter() - started) * 1000)
        cost = estimate_cost_usd(used_model, in_tok, out_tok)
        rec = UsageRecord(
            stage=stage,
            provider=used_provider,
            model=used_model,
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

    @staticmethod
    def _key_for(provider: str) -> str:
        mapping = {
            "gemini": "GEMINI_API_KEY",
            "gemini2": "GEMINI_API_KEY_2",
            "openai": "OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "groq": "GROQ_API_KEY",
        }
        return os.environ[mapping[provider]]

    def _call_single(
        self,
        provider: str,
        model: str,
        api_key: str,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool,
    ) -> tuple[str, str, int, int]:
        if provider in ("gemini", "gemini2"):
            return self._call_gemini(model, api_key, system_prompt, user_prompt, json_mode=json_mode)
        if provider == "openai":
            return self._call_openai_compat(
                "https://api.openai.com/v1/chat/completions", model, api_key, system_prompt, user_prompt, json_mode
            )
        if provider == "groq":
            return self._call_openai_compat(
                "https://api.groq.com/openai/v1/chat/completions", model, api_key, system_prompt, user_prompt, json_mode
            )
        if provider == "anthropic":
            return self._call_anthropic(model, api_key, system_prompt, user_prompt)
        raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")

    def _call_gemini(
        self, model: str, api_key: str, system_prompt: str, user_prompt: str, json_mode: bool = True
    ) -> tuple[str, str, int, int]:
        gen_config: dict[str, Any] = {"temperature": 0.2}
        if json_mode:
            gen_config["responseMimeType"] = "application/json"
        body = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": gen_config,
        }
        candidates = [model]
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
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    usage = data.get("usageMetadata", {})
                    return text, model_name, int(usage.get("promptTokenCount", 0)), int(usage.get("candidatesTokenCount", 0))
                except Exception as exc:
                    last_err = exc
                    continue
        if last_err is not None:
            raise last_err
        raise RuntimeError("Gemini request failed.")

    @staticmethod
    def _call_openai_compat(
        url: str, model: str, api_key: str, system_prompt: str, user_prompt: str, json_mode: bool = True
    ) -> tuple[str, str, int, int]:
        headers = {"Authorization": f"Bearer {api_key}"}
        body: dict[str, Any] = {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        with httpx.Client(timeout=25.0) as client:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return text, model, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))

    @staticmethod
    def _call_anthropic(
        model: str, api_key: str, system_prompt: str, user_prompt: str
    ) -> tuple[str, str, int, int]:
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        body = {
            "model": model,
            "max_tokens": 2048,
            "temperature": 0.2,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        with httpx.Client(timeout=25.0) as client:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
        text = data["content"][0]["text"]
        usage = data.get("usage", {})
        return text, model, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
