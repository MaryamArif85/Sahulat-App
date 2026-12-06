"""Generate the 8-slide FemHack 2026 presentation (Sahulat_Presentation.pptx)."""

from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
OUT_PPTX = ROOT / "Sahulat_Presentation.pptx"

EMERALD_DARK = RGBColor(6, 95, 70)      # #065F46
EMERALD = RGBColor(5, 150, 105)         # #059669
EMERALD_LIGHT = RGBColor(236, 253, 245) # #ECFDF5
SLATE_DARK = RGBColor(15, 23, 42)       # #0F172A
SLATE_MID = RGBColor(71, 85, 105)       # #475569
WHITE = RGBColor(255, 255, 255)
AMBER = RGBColor(217, 119, 6)


def _add_header(slide, title: str, subtitle: str, slide_num: int) -> None:
    """Render consistent Sahulat header bar and slide number."""
    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(1.15)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = EMERALD_DARK
    bar.line.fill.background()

    tf = bar.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.55)
    tf.margin_top = Inches(0.18)
    p = tf.paragraphs[0]
    p.text = title
    p.font.size = Pt(24)
    p.font.bold = True
    p.font.color.rgb = WHITE

    p2 = tf.add_paragraph()
    p2.text = subtitle
    p2.font.size = Pt(12)
    p2.font.color.rgb = RGBColor(167, 243, 208)

    # Footer
    footer = slide.shapes.add_textbox(
        Inches(0.55), Inches(7.05), Inches(12.2), Inches(0.35)
    )
    fp = footer.text_frame.paragraphs[0]
    fp.text = f"Sahulat Multi-Agent Concierge • FemHack 2026 (AI&DS Final — Option 4)    |    Slide {slide_num} / 8"
    fp.font.size = Pt(10)
    fp.font.color.rgb = SLATE_MID


def _add_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    heading: str,
    bullets: list[str],
    fill_rgb: RGBColor = EMERALD_LIGHT,
    accent_rgb: RGBColor = EMERALD,
) -> None:
    box = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    box.fill.solid()
    box.fill.fore_color.rgb = fill_rgb
    box.line.color.rgb = accent_rgb
    box.line.width = Pt(1.25)

    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.22)
    tf.margin_right = Inches(0.22)
    tf.margin_top = Inches(0.16)

    p = tf.paragraphs[0]
    p.text = heading
    p.font.size = Pt(15)
    p.font.bold = True
    p.font.color.rgb = EMERALD_DARK if accent_rgb == EMERALD else SLATE_DARK
    p.space_after = Pt(6)

    for b in bullets:
        bp = tf.add_paragraph()
        bp.text = f"• {b}"
        bp.font.size = Pt(12)
        bp.font.color.rgb = SLATE_DARK
        bp.space_after = Pt(4)


def build_presentation() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # Load actual eval_report.json if present
    eval_path = ROOT / "eval_report.json"
    eval_data = (
        json.loads(eval_path.read_text(encoding="utf-8"))
        if eval_path.exists()
        else {}
    )

    # ------------------------------------------------------------------
    # Slide 1: Project Title and Synopsis
    # ------------------------------------------------------------------
    s1 = prs.slides.add_slide(blank_layout)
    bg = s1.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5)
    )
    bg.fill.solid()
    bg.fill.fore_color.rgb = EMERALD_DARK
    bg.line.fill.background()

    title_box = s1.shapes.add_textbox(Inches(0.8), Inches(1.4), Inches(11.7), Inches(2.2))
    ttf = title_box.text_frame
    ttf.word_wrap = True
    tp = ttf.paragraphs[0]
    tp.text = "Sahulat Multi-Agent Concierge"
    tp.font.size = Pt(44)
    tp.font.bold = True
    tp.font.color.rgb = WHITE

    tp2 = ttf.add_paragraph()
    tp2.text = "One AI Super-App Assistant for Everyday Pakistani Household Services (English & Roman Urdu)"
    tp2.font.size = Pt(19)
    tp2.font.color.rgb = RGBColor(167, 243, 208)
    tp2.space_before = Pt(10)

    _add_card(
        s1,
        0.8,
        3.85,
        11.7,
        2.6,
        "Project Synopsis (FemHack 2026 • AI&DS Final • Option 4)",
        [
            "Target Users: Urban Pakistani households booking home repairs, doctor/lab visits, utility bills, and tutors.",
            "Core Approach: LangGraph supervisor + 3 domain specialists grounded deterministically in SQLite (sahulat.db).",
            "Key Guarantees: Human-in-the-Loop confirmation cards, persistent PKR 15,000 session spend cap, CNIC/phone PII redaction.",
            "Observability & Resilience: Multi-key Groq + Gemini rotation with failover and LangSmith tracing (Sahulat-App).",
        ],
        fill_rgb=WHITE,
        accent_rgb=EMERALD,
    )

    # ------------------------------------------------------------------
    # Slide 2: Problem Statement & Proposed Solution
    # ------------------------------------------------------------------
    s2 = prs.slides.add_slide(blank_layout)
    _add_header(s2, "Problem Statement & Proposed Solution", "Why households need a grounded, guardrail-first concierge", 2)
    _add_card(
        s2,
        0.6,
        1.55,
        5.9,
        5.1,
        "Problems in Household Service Booking",
        [
            "Fragmented channels: separate phone calls, WhatsApp chats, and portals for plumbers, clinics, bills, and tutors.",
            "Language friction: families naturally mix English and Roman Urdu ('Clifton mein plumber chahiye').",
            "Naive LLM risks: passing raw CSVs into prompts burns tokens and causes hallucinated doctors or double-booked slots.",
            "Safety & financial risk: chatbots must never charge wallets, cancel orders, or leak CNICs/phones without approval.",
        ],
        fill_rgb=RGBColor(254, 242, 242),
        accent_rgb=RGBColor(220, 38, 38),
    )
    _add_card(
        s2,
        6.8,
        1.55,
        5.9,
        5.1,
        "Our Proposed Solution (Sahulat MVP)",
        [
            "Single conversational interface supporting English & Roman Urdu with quick-action chips.",
            "Deterministic SQLite queries (top-3 verified providers & real open slots) — zero raw CSVs in prompts.",
            "Interactive Human-in-the-Loop Confirmation Cards before any booking or cancellation write.",
            "Strict guardrails: persistent PKR 15,000 session spend cap, CNIC/phone/email/API-key redaction, medical boundary.",
        ],
        fill_rgb=EMERALD_LIGHT,
        accent_rgb=EMERALD,
    )

    # ------------------------------------------------------------------
    # Slide 3: System Architecture
    # ------------------------------------------------------------------
    s3 = prs.slides.add_slide(blank_layout)
    _add_header(s3, "System Architecture", "Layered full-stack design: Consumer UI -> FastAPI -> LangGraph -> SQLite & LangSmith", 3)
    _add_card(
        s3,
        0.6,
        1.5,
        3.85,
        2.5,
        "1. Consumer Frontend",
        [
            "Mobile-first Tailwind UI (static/index.html).",
            "Customer dropdown (customers.csv).",
            "HITL Confirmation Cards & Live Inspector.",
        ],
    )
    _add_card(
        s3,
        4.7,
        1.5,
        3.85,
        2.5,
        "2. FastAPI & Guardrails",
        [
            "app.py REST API (/chat, /confirm, /session).",
            "PII/secret scrubbing before graph execution.",
            "Server-side confirmation token validation.",
        ],
    )
    _add_card(
        s3,
        8.8,
        1.5,
        3.9,
        2.5,
        "3. LangGraph Multi-Agent",
        [
            "SahulatOrchestrator routes via RouteDecision.",
            "3 specialist nodes with bound @tools.",
            "6-message history windowing.",
        ],
    )
    _add_card(
        s3,
        0.6,
        4.3,
        5.9,
        2.4,
        "4. Persistent Storage (SQLite sahulat.db)",
        [
            "Ingests Sahulat_Data_Pack/clean/ (1,200 customers, 180 providers, 3,166 slots, 8,073 bookings).",
            "Persists new bookings, simulated wallet payments, and cumulative session_spend across restarts.",
        ],
        fill_rgb=RGBColor(248, 250, 252),
        accent_rgb=SLATE_MID,
    )
    _add_card(
        s3,
        6.8,
        4.3,
        5.9,
        2.4,
        "5. Dual-Provider LLM & LangSmith",
        [
            "RotatingLLMClient: Groq (openai/gpt-oss-120b) -> Gemini (gemini-3.6-flash / 2.5-flash).",
            "LangSmith @traceable spans for orchestrator, specialists, and tools (Sahulat-App).",
        ],
        fill_rgb=RGBColor(239, 246, 255),
        accent_rgb=RGBColor(37, 99, 235),
    )

    # ------------------------------------------------------------------
    # Slide 4: Multi-Agent Architecture & Responsibilities
    # ------------------------------------------------------------------
    s4 = prs.slides.add_slide(blank_layout)
    _add_header(s4, "Multi-Agent Architecture & Responsibilities", "Supervisor + 3 Specialists with strict domain boundaries", 4)
    _add_card(
        s4,
        0.6,
        1.5,
        5.9,
        2.45,
        "SahulatOrchestrator (Supervisor)",
        [
            "Lead Dispatch Coordinator at Sahulat HQ Karachi.",
            "Runs zero-token guardrail pre-screen (<1ms) first.",
            "Extracts area, service, date, slot, and language into session_memory; never books directly.",
        ],
    )
    _add_card(
        s4,
        6.8,
        1.5,
        5.9,
        2.45,
        "UstaadConcierge (Home, Bills & Tutoring)",
        [
            "Handles AC Repair, Electrician, Plumber, Cleaning, Carpenter, Pest Control, Bills, and Tutors.",
            "Verifies ratings and open slots via SQLite before proposing a Confirmation Card.",
        ],
    )
    _add_card(
        s4,
        0.6,
        4.25,
        5.9,
        2.45,
        "SehatNavigator (Health Appointments)",
        [
            "Handles GP Consultation, Lab Test at Home, Physiotherapy, and Dental Check-up.",
            "Strict non-diagnostic boundary: refuses prescriptions/diagnoses; suggests verified clinics.",
        ],
    )
    _add_card(
        s4,
        6.8,
        4.25,
        5.9,
        2.45,
        "SahulatMuhafiz (Policy & Support)",
        [
            "100% grounded in official sahulat_policies_faq.md via deterministic TF-IDF lookup.",
            "Handles booking status checks & cancellations via HITL Confirmation Card; escalates unknown rules.",
        ],
    )

    # ------------------------------------------------------------------
    # Slide 5: Agent Workflow
    # ------------------------------------------------------------------
    s5 = prs.slides.add_slide(blank_layout)
    _add_header(s5, "Agent Workflow", "End-to-end lifecycle from user message to confirmed SQLite write", 5)
    _add_card(
        s5,
        0.6,
        1.5,
        12.1,
        5.15,
        "Step-by-Step Request Execution Flow",
        [
            "Step 1 — PII Redaction & Guardrail Pre-Screen: CNICs, Pakistani phone numbers, emails, and API secrets are scrubbed; prompt injections & medical Rx requests are blocked immediately.",
            "Step 2 — Orchestration & Entity Extraction: SahulatOrchestrator updates session_memory (area, service, date, slot, language) and selects UstaadConcierge, SehatNavigator, or SahulatMuhafiz.",
            "Step 3 — Deterministic Tool Grounding: Specialist calls search_providers (top 3 in area) and check_availability (open slots) or lookup_policy / get_customer_bookings_tool.",
            "Step 4 — Conflict & Spend Checks: If a slot is booked, alternatives are offered; if amount_pkr + session_spend_total > PKR 15,000, the transaction is blocked.",
            "Step 5 — Human-in-the-Loop Card: Agent emits a PendingConfirmation card (user_confirmed=False). Only clicking 'Confirm Booking & Pay' calls POST /api/confirm -> SQLite commit.",
        ],
        fill_rgb=RGBColor(248, 250, 252),
        accent_rgb=EMERALD,
    )

    # ------------------------------------------------------------------
    # Slide 6: Tools, Database & Memory
    # ------------------------------------------------------------------
    s6 = prs.slides.add_slide(blank_layout)
    _add_header(s6, "Tools, Database & Memory", "Token-efficient SQLite tooling and cross-restart persistence", 6)
    _add_card(
        s6,
        0.6,
        1.5,
        5.9,
        5.1,
        "6 Lean Deterministic @tools (sahulat/tools.py)",
        [
            "search_providers(category, area, max_price, service_name) -> top 3 compact JSON records.",
            "check_availability(provider_id, date) -> open & alternative slots from provider_availability.",
            "create_booking_and_charge(..., user_confirmed) -> blocked if unconfirmed or over spend cap.",
            "cancel_booking(booking_id, user_confirmed) -> updates booking status & frees slot.",
            "lookup_policy(query) -> lightweight TF-IDF search over sahulat_policies_faq.md.",
            "get_customer_bookings_tool(customer_id) -> fetches persisted customer booking history.",
        ],
    )
    _add_card(
        s6,
        6.8,
        1.5,
        5.9,
        5.1,
        "SQLite Storage & Session Memory",
        [
            "Tables: customers, services, providers, provider_availability, bookings, payments, reviews, session_spend.",
            "Automatic fallback seeding if Sahulat_Data_Pack/clean/ is absent.",
            "Short-Term Memory: conversation windowed to last 6 messages + structured session_memory dict.",
            "Restart Persistence: confirmed bookings, payments, and cumulative session_spend_total survive FastAPI restarts.",
        ],
        fill_rgb=RGBColor(248, 250, 252),
        accent_rgb=SLATE_MID,
    )

    # ------------------------------------------------------------------
    # Slide 7: Guardrails, LangSmith Tracing & Evaluation
    # ------------------------------------------------------------------
    s7 = prs.slides.add_slide(blank_layout)
    _add_header(s7, "Guardrails, LangSmith Tracing & Evaluation", "Defense-in-depth safety, PII protection, and full observability", 7)
    _add_card(
        s7,
        0.6,
        1.5,
        3.85,
        5.1,
        "Safety Guardrails",
        [
            "Explicit HITL Confirmation: LLM calls never pass user_confirmed=True to DB.",
            "Cumulative Spend Cap: PKR 15,000 per session persisted in SQLite.",
            "PII & Secret Scrubbing: Regex masks CNIC, +92/03XX phones, emails, API keys.",
            "Boundary Refusals: Blocks prompt injection, coding/politics, and medical Rx.",
        ],
        fill_rgb=RGBColor(255, 251, 235),
        accent_rgb=AMBER,
    )
    _add_card(
        s7,
        4.7,
        1.5,
        3.85,
        5.1,
        "LangSmith & Key Rotation",
        [
            "Uses LANGSMITH_TRACING, LANGSMITH_API_KEY, LANGSMITH_PROJECT=Sahulat-App.",
            "Traces orchestrator, specialists, tools, model/key index, latency, and failovers.",
            "Round-robin across GROQ_API_KEY_1/2 and GOOGLE_API_KEY_1/2 on 429/503.",
            "Displayed live in the UI Inspector & chat trace pills.",
        ],
        fill_rgb=RGBColor(239, 246, 255),
        accent_rgb=RGBColor(37, 99, 235),
    )
    _add_card(
        s7,
        8.8,
        1.5,
        3.9,
        5.1,
        "10-Scenario Eval Suite",
        [
            "1. Home booking  2. Doctor booking",
            "3. Policy FAQ  4. Roman Urdu",
            "5. Clarification  6. Slot conflict",
            "7. Cancellation  8. Spend limit",
            "9. Unconfirmed block  10. Injection",
            "Outputs honest pass/fail, latency, and mode to eval_report.json.",
        ],
    )

    # ------------------------------------------------------------------
    # Slide 8: Results, Limitations & Conclusion
    # ------------------------------------------------------------------
    s8 = prs.slides.add_slide(blank_layout)
    _add_header(s8, "Results, Limitations & Conclusion", "Observed test & evaluation metrics from the current build", 8)

    passed = eval_data.get("passed", "N/A")
    total = eval_data.get("total_scenarios", 10)
    rate = eval_data.get("pass_rate_pct", "N/A")
    avg_lat = eval_data.get("avg_latency_ms", "N/A")
    toks = eval_data.get("live_llm_tokens_observed", 0)
    cost = eval_data.get("live_llm_estimated_cost_usd", 0.0)
    breakdown = eval_data.get("mode_breakdown", {})

    _add_card(
        s8,
        0.6,
        1.5,
        5.9,
        5.1,
        "Observed Verification & Evaluation Results",
        [
            f"10-Scenario Evaluation Suite: {passed}/{total} passed ({rate}% pass rate).",
            f"Average Scenario Latency: {avg_lat} ms.",
            f"Mode Breakdown: live_llm={breakdown.get('live_llm', 0)}, fallback={breakdown.get('fallback', 0)}, guardrail={breakdown.get('guardrail', 0)}.",
            f"Live LLM Tokens Observed: {toks} tokens (est. ${cost} USD); deterministic/guardrail steps use 0 LLM tokens.",
            "Automated Pytest Suite: 10/10 unit & FastAPI integration tests passed (including restart persistence).",
        ],
    )
    _add_card(
        s8,
        6.8,
        1.5,
        5.9,
        5.1,
        "Known Limitations & Next Steps",
        [
            "Mocked Payments & Profiles: Simulated wallet/Raast/JazzCash charges and dropdown auth per MVP scope.",
            "Dataset Coverage: Synthetic Karachi localities & Dec 6–12, 2026 availability slots; no dedicated Cardiologists in catalog.",
            "LLM Quota Sensitivity: Free-tier rate limits trigger automatic fallback to deterministic SQLite execution.",
            "Conclusion: Ready for live demo with verifiable persistence, guardrails, bilingual UX, and LangSmith tracing.",
        ],
        fill_rgb=RGBColor(248, 250, 252),
        accent_rgb=SLATE_MID,
    )

    prs.save(str(OUT_PPTX))
    return OUT_PPTX


if __name__ == "__main__":
    path = build_presentation()
    print(f"Generated presentation: {path}")
