"""LangGraph state schema and conversation history windowing."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


def window_messages(messages: list[AnyMessage], max_messages: int = 6) -> list[AnyMessage]:
    """Keep only the most recent max_messages to cap LLM token burn and latency."""
    if len(messages) <= max_messages:
        return messages
    return messages[-max_messages:]


class SessionMemory(TypedDict, total=False):
    """Structured low-token session context persisted across turns."""

    selected_customer_id: str
    customer_name: str
    area: str
    language: str  # "English" | "Roman Urdu" | "Urdu"
    service_requested: str
    preferred_date: str
    preferred_slot: str
    max_price_pkr: float | None
    session_spend_total: float


class PendingConfirmation(TypedDict, total=False):
    """Structured payload rendered as an interactive HITL confirmation card in UI."""

    action_type: str  # "booking" | "cancel"
    customer_id: str
    provider_id: str
    provider_name: str
    service_id: str
    service_name: str
    area: str
    slot: str
    amount_pkr: float
    payment_method: str
    booking_id: str
    summary: str


class AgentState(TypedDict, total=False):
    """Shared state flowing through the SahulatOrchestrator LangGraph."""

    messages: Annotated[list[AnyMessage], add_messages]
    user_query: str
    route: str  # "home_services" | "health" | "policy_support" | "refusal"
    intent_reason: str
    active_agent: str
    session_memory: SessionMemory
    pending_confirmation: PendingConfirmation | None
    tool_calls_log: list[dict[str, Any]]
    trace_metadata: dict[str, Any]
    final_response: str
