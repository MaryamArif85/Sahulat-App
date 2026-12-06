"""LangGraph orchestration wiring, LangSmith tracing metadata, and session runner."""

from __future__ import annotations

import time
import uuid
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.graph import END, StateGraph
from langsmith import traceable

from sahulat.agents import (
    muhafiz_node,
    orchestrator_node,
    sehat_node,
    ustaad_node,
)
from sahulat.config import get_settings
from sahulat.guardrails import get_safe_logger, redact_dict, redact_pii
from sahulat.llm_factory import RotatingLLMClient
from sahulat.state import AgentState, SessionMemory, window_messages

logger = get_safe_logger("sahulat.graph")


def _scrub_message(msg: BaseMessage) -> BaseMessage:
    """Return a copy of a message with PII and API secrets redacted before tracing."""
    content = redact_pii(str(getattr(msg, "content", "")))
    if isinstance(msg, HumanMessage):
        return HumanMessage(content=content)
    if isinstance(msg, AIMessage):
        return AIMessage(content=content)
    return msg


def build_sahulat_graph(llm_client: RotatingLLMClient | None = None):
    """Compile the deterministic-first supervisor LangGraph workflow."""
    client = llm_client or RotatingLLMClient(temperature=0.1)

    workflow = StateGraph(AgentState)
    workflow.add_node("SahulatOrchestrator", lambda s: orchestrator_node(s, client))
    workflow.add_node("UstaadConcierge", lambda s: ustaad_node(s, client))
    workflow.add_node("SehatNavigator", lambda s: sehat_node(s, client))
    workflow.add_node("SahulatMuhafiz", lambda s: muhafiz_node(s, client))

    workflow.set_entry_point("SahulatOrchestrator")

    def _route_selector(state: AgentState) -> str:
        route = state.get("route", "refusal")
        if route == "home_services":
            return "UstaadConcierge"
        if route == "health":
            return "SehatNavigator"
        if route == "policy_support":
            return "SahulatMuhafiz"
        return END

    workflow.add_conditional_edges(
        "SahulatOrchestrator",
        _route_selector,
        {
            "UstaadConcierge": "UstaadConcierge",
            "SehatNavigator": "SehatNavigator",
            "SahulatMuhafiz": "SahulatMuhafiz",
            END: END,
        },
    )
    workflow.add_edge("UstaadConcierge", END)
    workflow.add_edge("SehatNavigator", END)
    workflow.add_edge("SahulatMuhafiz", END)

    return workflow.compile()


class SahulatConciergeRunner:
    """High-level session-aware runner wrapping the compiled LangGraph."""

    def __init__(self, llm_client: RotatingLLMClient | None = None) -> None:
        self.llm_client = llm_client or RotatingLLMClient(temperature=0.1)
        self.graph = build_sahulat_graph(self.llm_client)

    @traceable(name="SahulatConciergeTurn", run_type="chain")
    def run_turn(
        self,
        user_query: str,
        session_memory: SessionMemory | None = None,
        history: list[Any] | None = None,
    ) -> dict[str, Any]:
        """Execute a single user turn with PII-scrubbed LangSmith metadata."""
        settings = get_settings()
        t0 = time.perf_counter()
        run_id = uuid.uuid4()
        mem: SessionMemory = dict(session_memory or {})

        # Redact PII & secrets BEFORE entering LangGraph / LangSmith trace payloads
        safe_query = redact_pii(user_query)
        safe_history = [_scrub_message(m) for m in window_messages(list(history or []), max_messages=6)]
        safe_history = window_messages([*safe_history, HumanMessage(content=safe_query)], max_messages=6)

        initial_state: AgentState = {
            "messages": safe_history,
            "user_query": safe_query,
            "session_memory": mem,
            "tool_calls_log": [],
            "trace_metadata": {
                "run_id": str(run_id),
                "project": settings.langsmith_project,
                "langsmith_enabled": settings.langsmith_tracing,
            },
        }

        safe_meta = redact_dict(
            {
                "customer_id": mem.get("selected_customer_id", "C00001"),
                "area": mem.get("area", ""),
                "language": mem.get("language", "English"),
                "agent_name": "SahulatOrchestrator",
                "provider": self.llm_client.primary_provider,
                "active_key_index": 0,
                "estimated_tokens": 0,
                "latency_ms": 0.0,
            }
        )

        config = {
            "run_id": run_id,
            "run_name": "SahulatConciergeTurn",
            "tags": ["sahulat", "femhack-2026", settings.langsmith_project],
            "metadata": safe_meta,
        }

        result = self.graph.invoke(initial_state, config=config)
        total_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        trace_meta = dict(result.get("trace_metadata") or {})
        trace_meta.setdefault("agent_name", result.get("active_agent", "SahulatOrchestrator"))
        trace_meta.setdefault("provider", "deterministic_fallback")
        trace_meta.setdefault("model", trace_meta.get("provider", "deterministic_fallback"))
        trace_meta.setdefault("active_key_index", 0)
        trace_meta.setdefault("estimated_tokens", 0)
        trace_meta.setdefault("token_source", "none")
        trace_meta.setdefault("execution_mode", "deterministic_fallback")
        trace_meta["latency_ms"] = total_latency_ms
        trace_meta["run_id"] = str(run_id)
        trace_meta["langsmith_project"] = settings.langsmith_project
        trace_meta["langsmith_enabled"] = settings.langsmith_tracing
        trace_meta["pii_redacted"] = True

        if settings.langsmith_tracing:
            trace_meta["langsmith_url"] = (
                f"https://smith.langchain.com/o/default/projects/p/{settings.langsmith_project}/r/{run_id}"
            )
        else:
            trace_meta["langsmith_url"] = None

        logger.info(
            "Turn complete agent=%s route=%s mode=%s latency_ms=%.2f tokens=%s",
            trace_meta["agent_name"],
            result.get("route", "refusal"),
            trace_meta["execution_mode"],
            total_latency_ms,
            trace_meta["estimated_tokens"],
        )

        return {
            "response": result.get("final_response", ""),
            "active_agent": result.get("active_agent", "SahulatOrchestrator"),
            "route": result.get("route", "refusal"),
            "intent_reason": result.get("intent_reason", ""),
            "session_memory": result.get("session_memory", mem),
            "pending_confirmation": result.get("pending_confirmation"),
            "tool_calls_log": result.get("tool_calls_log", []),
            "trace_metadata": redact_dict(trace_meta),
            "messages": window_messages(list(result.get("messages") or []), max_messages=6),
        }
