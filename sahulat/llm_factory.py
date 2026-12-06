"""Dual-provider, multi-key Round-Robin & Failover LLM client factory."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from pydantic import BaseModel

from sahulat.config import get_settings
from sahulat.guardrails import get_safe_logger, redact_secrets

logger = get_safe_logger("sahulat.llm")


class AllProvidersExhaustedError(RuntimeError):
    """Raised when every configured key across Groq and Google Gemini fails."""


@dataclass
class KeySlot:
    """Represents a single provider API key slot."""

    provider: str  # "groq" | "google"
    key_index: int  # 1-based index for telemetry (never exposes raw secret)
    api_key: str
    model: str


@dataclass
class LLMCallMetadata:
    """Telemetry recorded from the most recent LLM invocation."""

    provider: str = "none"
    model: str = "none"
    active_key_index: int = 0
    latency_ms: float = 0.0
    estimated_tokens: int = 0
    token_source: str = "none"
    failovers: list[str] = field(default_factory=list)


def _collect_keys(provider: str) -> list[str]:
    """Read indexed (_1, _2, ...) and comma-separated keys for a provider."""
    keys: list[str] = []
    if provider == "groq":
        candidates = [
            os.getenv("GROQ_API_KEY_1", ""),
            os.getenv("GROQ_API_KEY_2", ""),
            os.getenv("GROQ_API_KEY_3", ""),
            os.getenv("GROQ_API_KEY", ""),
        ]
        csv_raw = os.getenv("GROQ_API_KEYS", "")
    else:
        candidates = [
            os.getenv("GOOGLE_API_KEY_1", ""),
            os.getenv("GOOGLE_API_KEY_2", ""),
            os.getenv("GOOGLE_API_KEY_3", ""),
            os.getenv("GOOGLE_API_KEY", ""),
            os.getenv("GEMINI_API_KEY", ""),
        ]
        csv_raw = os.getenv("GOOGLE_API_KEYS", "")

    if csv_raw:
        candidates.extend(csv_raw.split(","))

    seen: set[str] = set()
    for raw in candidates:
        cleaned = raw.strip()
        if cleaned and cleaned not in seen and not cleaned.startswith("your_"):
            seen.add(cleaned)
            keys.append(cleaned)
    return keys


def _is_retryable_error(exc: Exception) -> bool:
    """Determine if an exception warrants key rotation or provider failover."""
    msg = str(exc).lower()
    markers = (
        "429",
        "503",
        "rate limit",
        "ratelimit",
        "quota",
        "resource_exhausted",
        "resourceexhausted",
        "service unavailable",
        "overloaded",
        "temporarily unavailable",
        "timeout",
        "timed out",
        "invalid api key",
        "authentication",
        "401",
        "403",
        "404",
        "model_not_found",
        "not found",
    )
    return any(m in msg for m in markers)


def _estimate_tokens(messages: Any, response: Any) -> tuple[int, str]:
    """Read provider usage metadata when available, otherwise estimate ~4 chars/token."""
    try:
        usage = getattr(response, "usage_metadata", None)
        if isinstance(usage, dict) and usage.get("total_tokens"):
            return int(usage["total_tokens"]), "provider_usage"
        resp_meta = getattr(response, "response_metadata", {}) or {}
        token_usage = resp_meta.get("token_usage") or resp_meta.get("usage") or {}
        if isinstance(token_usage, dict) and token_usage.get("total_tokens"):
            return int(token_usage["total_tokens"]), "provider_usage"
    except Exception:
        pass

    in_chars = len(str(messages))
    out_chars = len(str(getattr(response, "content", response)))
    return max(1, (in_chars + out_chars) // 4), "char_estimate"


def _default_groq_builder(api_key: str, model: str, temperature: float) -> Any:
    from langchain_groq import ChatGroq

    return ChatGroq(api_key=api_key, model=model, temperature=temperature, max_retries=0)


def _default_google_builder(api_key: str, model: str, temperature: float) -> Any:
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        google_api_key=api_key, model=model, temperature=temperature, max_retries=0
    )


class _BoundRunnableWrapper:
    """Proxies invoke() on bound tools or structured output through RotatingLLMClient."""

    def __init__(
        self,
        parent: "RotatingLLMClient",
        transform_fn: Callable[[Any], Any],
    ) -> None:
        self._parent = parent
        self._transform_fn = transform_fn

    def invoke(self, input_data: Any, config: dict[str, Any] | None = None) -> Any:
        return self._parent.execute_with_rotation(
            input_data, transform_fn=self._transform_fn, config=config
        )


class RotatingLLMClient:
    """
    Thread-safe Round-Robin + Failover LLM wrapper supporting:
    - Groq (`openai/gpt-oss-120b`)
    - Google Gemini (`gemini-3.6-flash` with fallback model support)
    """

    def __init__(
        self,
        temperature: float = 0.1,
        primary_provider: str | None = None,
        groq_builder: Callable[[str, str, float], Any] | None = None,
        google_builder: Callable[[str, str, float], Any] | None = None,
    ) -> None:
        self.settings = get_settings()
        self.temperature = temperature
        self.primary_provider = (
            primary_provider or self.settings.primary_provider or "groq"
        ).lower()
        self._groq_builder = groq_builder or _default_groq_builder
        self._google_builder = google_builder or _default_google_builder
        self._lock = threading.Lock()
        self._rr_cursor: dict[str, int] = {"groq": 0, "google": 0}
        self._last_metadata = LLMCallMetadata()

        self._pools: dict[str, list[KeySlot]] = {
            "groq": [
                KeySlot("groq", idx + 1, key, self.settings.groq_model)
                for idx, key in enumerate(_collect_keys("groq"))
            ],
            "google": [
                KeySlot("google", idx + 1, key, self.settings.gemini_model)
                for idx, key in enumerate(_collect_keys("google"))
            ],
        }

    def has_configured_keys(self) -> bool:
        """Return True if at least one provider key is configured."""
        return bool(self._pools["groq"] or self._pools["google"])

    @property
    def last_metadata(self) -> LLMCallMetadata:
        """Return metadata from the last LLM call."""
        return self._last_metadata

    def _ordered_slots(self) -> list[KeySlot]:
        """
        Build an execution sequence starting with the primary provider (round-robin
        advanced on every call) followed by all secondary provider keys.
        """
        if self.primary_provider == "google":
            provider_order = ["google", "groq"]
        else:
            provider_order = ["groq", "google"]

        ordered: list[KeySlot] = []
        with self._lock:
            for prov in provider_order:
                pool = self._pools.get(prov, [])
                if not pool:
                    continue
                start = self._rr_cursor[prov] % len(pool)
                self._rr_cursor[prov] = (start + 1) % len(pool)
                rotated = pool[start:] + pool[:start]
                ordered.extend(rotated)
        return ordered

    def _build_model(self, slot: KeySlot, model_override: str | None = None) -> Any:
        target_model = model_override or slot.model
        if slot.provider == "groq":
            return self._groq_builder(slot.api_key, target_model, self.temperature)
        return self._google_builder(slot.api_key, target_model, self.temperature)

    def execute_with_rotation(
        self,
        messages: Any,
        transform_fn: Callable[[Any], Any] | None = None,
        config: dict[str, Any] | None = None,
    ) -> Any:
        """Invoke LLM with key-level round-robin and cross-provider failover."""
        slots = self._ordered_slots()
        if not slots:
            raise AllProvidersExhaustedError(
                "No GROQ_API_KEY_* or GOOGLE_API_KEY_* configured in environment."
            )

        failovers: list[str] = []
        last_exc: Exception | None = None

        for slot in slots:
            models_to_try = [slot.model]
            if (
                slot.provider == "google"
                and self.settings.gemini_fallback_model
                and self.settings.gemini_fallback_model != slot.model
            ):
                models_to_try.append(self.settings.gemini_fallback_model)

            for model_name in models_to_try:
                t0 = time.perf_counter()
                try:
                    llm = self._build_model(slot, model_override=model_name)
                    runnable = transform_fn(llm) if transform_fn else llm
                    response = (
                        runnable.invoke(messages, config=config)
                        if config
                        else runnable.invoke(messages)
                    )
                    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    tok_count, tok_src = _estimate_tokens(messages, response)
                    self._last_metadata = LLMCallMetadata(
                        provider=slot.provider,
                        model=model_name,
                        active_key_index=slot.key_index,
                        latency_ms=latency_ms,
                        estimated_tokens=tok_count,
                        token_source=tok_src,
                        failovers=failovers,
                    )
                    return response
                except Exception as exc:
                    last_exc = exc
                    failover_msg = redact_secrets(
                        f"{slot.provider}#key{slot.key_index}({model_name}): {type(exc).__name__}"
                    )
                    failovers.append(failover_msg)
                    logger.warning("LLM failover triggered: %s", failover_msg)
                    if not _is_retryable_error(exc):
                        break

        raise AllProvidersExhaustedError(
            redact_secrets(
                f"All configured keys/providers failed. Attempts: {'; '.join(failovers)}. Last error: {last_exc}"
            )
        )

    def invoke(self, messages: Any, config: dict[str, Any] | None = None) -> Any:
        """Direct invoke matching LangChain BaseChatModel interface."""
        return self.execute_with_rotation(messages, config=config)

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> _BoundRunnableWrapper:
        """Return a runnable wrapper that binds tools on whichever key/provider succeeds."""
        return _BoundRunnableWrapper(
            self, lambda llm: llm.bind_tools(tools, **kwargs)
        )

    def with_structured_output(
        self, schema: type[BaseModel] | dict[str, Any], **kwargs: Any
    ) -> _BoundRunnableWrapper:
        """Return a runnable wrapper that applies structured output per active key/provider."""
        return _BoundRunnableWrapper(
            self, lambda llm: llm.with_structured_output(schema, **kwargs)
        )


def get_llm_client(
    temperature: float = 0.1, primary_provider: str | None = None
) -> RotatingLLMClient:
    """Factory helper returning a configured RotatingLLMClient."""
    return RotatingLLMClient(
        temperature=temperature, primary_provider=primary_provider
    )
