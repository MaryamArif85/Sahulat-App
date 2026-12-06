"""FastAPI application server for the Sahulat Multi-Agent Concierge MVP."""

from __future__ import annotations

import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from sahulat.config import get_settings
from sahulat.db import (
    get_customer_bookings,
    get_customer_by_id,
    get_customers_sample,
    get_db_stats,
    get_session_state_db,
    init_db,
    save_session_state_db,
)
from sahulat.graph import SahulatConciergeRunner
from sahulat.guardrails import get_safe_logger
from sahulat.tools import cancel_booking_impl, create_booking_and_charge_impl

logger = get_safe_logger("sahulat.api")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

_SESSION_LOCK = threading.Lock()
_SESSIONS: dict[str, dict[str, Any]] = {}
_RUNNER: SahulatConciergeRunner | None = None


def get_runner() -> SahulatConciergeRunner:
    global _RUNNER
    if _RUNNER is None:
        _RUNNER = SahulatConciergeRunner()
    return _RUNNER


def _get_or_create_session(session_id: str, customer_id: str = "C00001") -> dict[str, Any]:
    with _SESSION_LOCK:
        if session_id not in _SESSIONS:
            cust = get_customer_by_id(customer_id) or {
                "customer_id": customer_id,
                "full_name": "Areeba Memon",
                "area": "North Nazimabad",
                "preferred_language": "Roman Urdu",
            }
            persisted = get_session_state_db(session_id, cust["customer_id"])
            _SESSIONS[session_id] = {
                "session_id": session_id,
                "session_memory": {
                    "selected_customer_id": cust["customer_id"],
                    "customer_name": cust["full_name"],
                    "area": (persisted["area"] if persisted and persisted.get("area") else cust.get("area")) or "",
                    "language": (persisted["language"] if persisted and persisted.get("language") else cust.get("preferred_language")) or "English",
                    "session_spend_total": float(persisted["total_spent_pkr"]) if persisted else 0.0,
                },
                "history": [],
                "pending_confirmations": {},
                "traces": [],
            }
        return _SESSIONS[session_id]


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    get_runner()
    yield


app = FastAPI(
    title="Sahulat Multi-Agent Concierge MVP",
    version="1.0.0",
    lifespan=lifespan,
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------


class SelectCustomerRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    customer_id: str = Field(..., min_length=1)


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    customer_id: str = Field(default="C00001")
    message: str = Field(..., min_length=1)


class ConfirmActionRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    confirmation_id: str = Field(..., min_length=1)
    confirm: bool = Field(...)
    payment_method: str = Field(default="Sahulat Wallet")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/")
def serve_home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    settings = get_settings()
    stats = get_db_stats()
    return {
        "status": "ok",
        "db_stats": stats,
        "spend_limit_pkr": settings.session_spend_limit_pkr,
        "primary_provider": settings.primary_provider,
        "langsmith_project": settings.langsmith_project,
        "langsmith_enabled": settings.langsmith_tracing,
    }


@app.get("/api/customers")
def list_customers() -> dict[str, Any]:
    return {"customers": get_customers_sample(limit=40)}


@app.get("/api/session/{session_id}")
def get_session_state(session_id: str, customer_id: str = "C00001") -> dict[str, Any]:
    sess = _get_or_create_session(session_id, customer_id)
    cid = sess["session_memory"]["selected_customer_id"]
    return {
        "session_id": session_id,
        "session_memory": sess["session_memory"],
        "spend_limit_pkr": get_settings().session_spend_limit_pkr,
        "bookings": get_customer_bookings(cid, limit=12),
        "traces": sess["traces"][-8:][::-1],
    }


@app.post("/api/session/select_customer")
def select_customer(req: SelectCustomerRequest) -> dict[str, Any]:
    cust = get_customer_by_id(req.customer_id)
    if not cust:
        raise HTTPException(status_code=404, detail="Customer profile not found.")
    persisted = get_session_state_db(req.session_id, cust["customer_id"])
    with _SESSION_LOCK:
        _SESSIONS[req.session_id] = {
            "session_id": req.session_id,
            "session_memory": {
                "selected_customer_id": cust["customer_id"],
                "customer_name": cust["full_name"],
                "area": (persisted["area"] if persisted and persisted.get("area") else cust.get("area")) or "",
                "language": (persisted["language"] if persisted and persisted.get("language") else cust.get("preferred_language")) or "English",
                "session_spend_total": float(persisted["total_spent_pkr"]) if persisted else 0.0,
            },
            "history": [],
            "pending_confirmations": {},
            "traces": [],
        }
        sess = _SESSIONS[req.session_id]
    return {
        "session_memory": sess["session_memory"],
        "spend_limit_pkr": get_settings().session_spend_limit_pkr,
        "bookings": get_customer_bookings(cust["customer_id"], limit=12),
        "traces": [],
    }


@app.post("/api/chat")
def chat_endpoint(req: ChatRequest) -> dict[str, Any]:
    sess = _get_or_create_session(req.session_id, req.customer_id)
    runner = get_runner()

    turn_result = runner.run_turn(
        user_query=req.message,
        session_memory=sess["session_memory"],
        history=sess["history"],
    )

    confirmation_payload = None
    pending_card = turn_result.get("pending_confirmation")
    if pending_card:
        conf_id = uuid.uuid4().hex[:12]
        confirmation_payload = {**pending_card, "confirmation_id": conf_id}
        with _SESSION_LOCK:
            sess["pending_confirmations"][conf_id] = pending_card

    with _SESSION_LOCK:
        sess["session_memory"] = turn_result["session_memory"]
        sess["history"] = turn_result["messages"]
        sess["traces"].append(
            {
                **turn_result["trace_metadata"],
                "route": turn_result["route"],
                "tool_calls": turn_result["tool_calls_log"],
            }
        )

    cid = sess["session_memory"]["selected_customer_id"]
    save_session_state_db(
        session_id=req.session_id,
        customer_id=cid,
        total_spent_pkr=float(sess["session_memory"].get("session_spend_total", 0.0)),
        area=sess["session_memory"].get("area", ""),
        language=sess["session_memory"].get("language", "English"),
    )
    return {
        "response": turn_result["response"],
        "active_agent": turn_result["active_agent"],
        "route": turn_result["route"],
        "pending_confirmation": confirmation_payload,
        "session_memory": sess["session_memory"],
        "spend_limit_pkr": get_settings().session_spend_limit_pkr,
        "bookings": get_customer_bookings(cid, limit=12),
        "trace": sess["traces"][-1],
        "traces": sess["traces"][-8:][::-1],
    }


@app.post("/api/confirm")
def confirm_action(req: ConfirmActionRequest) -> dict[str, Any]:
    sess = _get_or_create_session(req.session_id)
    with _SESSION_LOCK:
        pending = sess["pending_confirmations"].pop(req.confirmation_id, None)

    if not pending:
        raise HTTPException(
            status_code=404,
            detail="Confirmation card expired or already processed.",
        )

    cid = sess["session_memory"]["selected_customer_id"]

    if not req.confirm:
        return {
            "status": "cancelled_by_user",
            "message": "Action cancelled. No booking or wallet charge was executed.",
            "session_memory": sess["session_memory"],
            "bookings": get_customer_bookings(cid, limit=12),
        }

    action_type = pending.get("action_type", "booking")
    if action_type == "cancel":
        res = cancel_booking_impl(
            booking_id=pending["booking_id"],
            user_confirmed=True,
        )
        if res.get("status") == "cancelled":
            msg = f"Booking `{res['booking_id']}` has been cancelled and recorded in Sahulat."
        else:
            msg = res.get("message") or res.get("error") or "Cancellation update completed."
        return {
            "status": res.get("status", "ok"),
            "result": res,
            "message": msg,
            "session_memory": sess["session_memory"],
            "bookings": get_customer_bookings(cid, limit=12),
        }

    # Booking + Wallet Charge
    current_spend = float(sess["session_memory"].get("session_spend_total", 0.0))
    res = create_booking_and_charge_impl(
        customer_id=pending["customer_id"],
        provider_id=pending["provider_id"],
        service_id=pending["service_id"],
        slot=pending["slot"],
        amount_pkr=float(pending["amount_pkr"]),
        user_confirmed=True,
        area=pending.get("area", ""),
        payment_method=req.payment_method or pending.get("payment_method", "Sahulat Wallet"),
        session_spend_total=current_spend,
    )

    if res.get("status") == "confirmed":
        new_spend = round(current_spend + float(res["amount_pkr"]), 2)
        with _SESSION_LOCK:
            sess["session_memory"]["session_spend_total"] = new_spend
        save_session_state_db(
            session_id=req.session_id,
            customer_id=cid,
            total_spent_pkr=new_spend,
            area=sess["session_memory"].get("area", ""),
            language=sess["session_memory"].get("language", "English"),
        )
        logger.info(
            "Booking confirmed booking_id=%s customer=%s spend_total=%.2f",
            res["booking_id"],
            cid,
            new_spend,
        )
        msg = (
            f"Confirmed! Booking **{res['booking_id']}** for {res['service_name']} with "
            f"{res['provider_name']} on `{res['slot']}` is booked. "
            f"Payment **{res['payment_id']}** (PKR {res['amount_pkr']:,.0f} via {res['payment_method']}) succeeded."
        )
    else:
        msg = res.get("error", "Could not finalize booking.")

    return {
        "status": res.get("status", "error"),
        "result": res,
        "message": msg,
        "session_memory": sess["session_memory"],
        "spend_limit_pkr": get_settings().session_spend_limit_pkr,
        "bookings": get_customer_bookings(cid, limit=12),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
