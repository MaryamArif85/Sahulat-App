"""Deterministic SQLite-backed @tool functions for Sahulat agents."""

from __future__ import annotations

import json
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from langchain_core.tools import tool

from sahulat.db import get_connection, get_customer_bookings, load_policy_text
from sahulat.guardrails import check_spend_limit, require_confirmation

# Lightweight synonym map to normalize user phrases into canonical services.csv names
SERVICE_SYNONYMS: dict[str, str] = {
    "ac": "AC Repair",
    "ac repair": "AC Repair",
    "ac technician": "AC Repair",
    "air conditioner": "AC Repair",
    "cooling": "AC Repair",
    "electrician": "Electrician",
    "bijli": "Electrician",
    "wiring": "Electrician",
    "ups": "Electrician",
    "switch": "Electrician",
    "plumber": "Plumber",
    "plumbing": "Plumber",
    "leak": "Plumber",
    "pipe": "Plumber",
    "tap": "Plumber",
    "cleaning": "Deep Cleaning",
    "deep cleaning": "Deep Cleaning",
    "safai": "Deep Cleaning",
    "cleaner": "Deep Cleaning",
    "carpenter": "Carpenter",
    "wood": "Carpenter",
    "furniture": "Carpenter",
    "pest": "Pest Control",
    "pest control": "Pest Control",
    "termite": "Pest Control",
    "cockroach": "Pest Control",
    "gp": "GP Consultation",
    "doctor": "GP Consultation",
    "physician": "GP Consultation",
    "general physician": "GP Consultation",
    "consultation": "GP Consultation",
    "tabiyat": "GP Consultation",
    "bukhar": "GP Consultation",
    "lab": "Lab Test at Home",
    "lab test": "Lab Test at Home",
    "blood test": "Lab Test at Home",
    "diagnostic": "Lab Test at Home",
    "physio": "Physiotherapy Session",
    "physiotherapy": "Physiotherapy Session",
    "physiotherapist": "Physiotherapy Session",
    "dentist": "Dental Check-up",
    "dental": "Dental Check-up",
    "tooth": "Dental Check-up",
    "electricity": "Electricity Bill",
    "k-electric": "Electricity Bill",
    "ke bill": "Electricity Bill",
    "mobile": "Mobile Top-up",
    "topup": "Mobile Top-up",
    "top-up": "Mobile Top-up",
    "load": "Mobile Top-up",
    "internet": "Internet Bill",
    "wifi": "Internet Bill",
    "gas": "Gas Bill",
    "ssgc": "Gas Bill",
    "math": "Home Tutor (Math)",
    "tutor": "Home Tutor (Math)",
    "quran": "Quran Tutor",
    "qari": "Quran Tutor",
    "coding": "Coding Class",
}

AREA_ALIASES: dict[str, str] = {
    "gulshan": "Gulshan-e-Iqbal",
    "gulshan e iqbal": "Gulshan-e-Iqbal",
    "johar": "Gulistan-e-Johar",
    "jauhar": "Gulistan-e-Johar",
    "gulistan e johar": "Gulistan-e-Johar",
    "dha": "DHA",
    "defence": "DHA",
    "clifton": "Clifton",
    "pechs": "PECHS",
    "nazimabad": "Nazimabad",
    "north nazimabad": "North Nazimabad",
    "fb area": "FB Area",
    "federal b area": "FB Area",
    "saddar": "Saddar",
    "korangi": "Korangi",
    "malir": "Malir",
    "lyari": "Lyari",
}


def normalize_area(raw_area: str | None) -> str:
    """Normalize shorthand Karachi locality names to canonical dataset values."""
    if not raw_area:
        return ""
    cleaned = re.sub(r"\s+", " ", raw_area.strip())
    key = cleaned.lower().replace("-", " ")
    if key in AREA_ALIASES:
        return AREA_ALIASES[key]
    for alias, canonical in AREA_ALIASES.items():
        if alias in key:
            return canonical
    return cleaned


def normalize_service_name(raw_service: str | None) -> str:
    """Map colloquial English/Roman Urdu service phrases to canonical service_name."""
    if not raw_service:
        return ""
    cleaned = re.sub(r"\s+", " ", raw_service.strip().lower())
    if cleaned in SERVICE_SYNONYMS:
        return SERVICE_SYNONYMS[cleaned]
    for kw, canonical in SERVICE_SYNONYMS.items():
        if kw in cleaned:
            return canonical
    return raw_service.strip()


def search_providers_impl(
    category: str,
    area: str,
    max_price: float | None = None,
    service_name: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Query SQLite for top 3 verified providers matching category, area, and price."""
    canon_area = normalize_area(area)
    canon_service = normalize_service_name(service_name)

    with get_connection(db_path) as conn:
        sql = """
            SELECT
                p.provider_id AS id,
                p.provider_name AS name,
                p.service_id,
                COALESCE(p.service_name, s.service_name) AS service_name,
                p.category,
                p.rating_avg AS rating,
                COALESCE(p.min_price_pkr, s.min_price_pkr) AS min_price_pkr,
                COALESCE(p.max_price_pkr, s.max_price_pkr) AS max_price_pkr,
                ROUND((COALESCE(p.min_price_pkr, s.min_price_pkr) + COALESCE(p.max_price_pkr, s.max_price_pkr)) / 2.0, 0) AS fee_pkr,
                p.areas_served,
                p.verified
            FROM providers p
            JOIN services s ON p.service_id = s.service_id
            WHERE 1=1
        """
        params: list[Any] = []

        if category:
            sql += " AND LOWER(p.category) = LOWER(?)"
            params.append(category.strip())

        if canon_service:
            sql += " AND LOWER(COALESCE(p.service_name, s.service_name)) LIKE ?"
            params.append(f"%{canon_service.lower()}%")

        if canon_area:
            sql += " AND LOWER(p.areas_served) LIKE ?"
            params.append(f"%{canon_area.lower()}%")

        if max_price is not None:
            sql += " AND COALESCE(p.min_price_pkr, s.min_price_pkr) <= ?"
            params.append(float(max_price))

        sql += " ORDER BY p.verified DESC, p.rating_avg DESC, p.years_experience DESC LIMIT 3"
        rows = conn.execute(sql, params).fetchall()

        results: list[dict[str, Any]] = []
        for r in rows:
            fee = float(r["fee_pkr"])
            if max_price is not None and fee > float(max_price):
                fee = float(r["min_price_pkr"])
            results.append(
                {
                    "id": r["id"],
                    "name": r["name"],
                    "service_id": r["service_id"],
                    "service_name": r["service_name"],
                    "rating": round(float(r["rating"]), 2),
                    "fee_pkr": int(fee),
                    "min_price_pkr": int(r["min_price_pkr"]),
                    "max_price_pkr": int(r["max_price_pkr"]),
                    "area": canon_area or r["areas_served"].split(";")[0],
                    "verified": bool(r["verified"]),
                }
            )
        return results


def check_availability_impl(
    provider_id: str,
    date: str,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Query provider_availability for open slots on the given YYYY-MM-DD date."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT date, slot
            FROM provider_availability
            WHERE provider_id = ? AND date = ? AND is_booked = 0
            ORDER BY slot ASC
            """,
            (provider_id.strip(), date.strip()),
        ).fetchall()

        if rows:
            return {
                "provider_id": provider_id,
                "date": date,
                "available_slots": [r["slot"] for r in rows],
            }

        # Helpful hint: return next available dates if requested date is booked/empty
        alt_rows = conn.execute(
            """
            SELECT date, slot
            FROM provider_availability
            WHERE provider_id = ? AND is_booked = 0
            ORDER BY date ASC, slot ASC
            LIMIT 6
            """,
            (provider_id.strip(),),
        ).fetchall()
        return {
            "provider_id": provider_id,
            "date": date,
            "available_slots": [],
            "alternative_slots": [
                {"date": r["date"], "slot": r["slot"]} for r in alt_rows
            ],
        }


def create_booking_and_charge_impl(
    customer_id: str,
    provider_id: str,
    service_id: str,
    slot: str,
    amount_pkr: float,
    user_confirmed: bool,
    area: str = "",
    payment_method: str = "Sahulat Wallet",
    session_spend_total: float = 0.0,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """
    Deterministic booking + simulated wallet payment writer.
    Enforces BOTH user_confirmed==True and SESSION_SPEND_LIMIT_PKR guardrails.
    """
    ok_conf, conf_msg = require_confirmation(user_confirmed, action="booking and payment")
    if not ok_conf:
        return {"status": "blocked", "error": conf_msg}

    ok_spend, spend_msg = check_spend_limit(
        amount_pkr=float(amount_pkr),
        session_spend_total=float(session_spend_total),
    )
    if not ok_spend:
        return {"status": "blocked", "error": spend_msg}

    # Parse slot string ("YYYY-MM-DD HH:MM" or "YYYY-MM-DD")
    parts = slot.strip().split()
    scheduled_date = parts[0]
    slot_time = parts[1] if len(parts) > 1 else ""

    with get_connection(db_path) as conn:
        cust = conn.execute(
            "SELECT customer_id, area FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        if not cust:
            return {"status": "error", "error": f"Unknown customer_id: {customer_id}"}

        prov = conn.execute(
            "SELECT provider_id, provider_name, service_id FROM providers WHERE provider_id = ?",
            (provider_id,),
        ).fetchone()
        if not prov:
            return {"status": "error", "error": f"Unknown provider_id: {provider_id}"}

        svc = conn.execute(
            "SELECT service_id, service_name FROM services WHERE service_id = ?",
            (service_id,),
        ).fetchone()
        if not svc:
            return {"status": "error", "error": f"Unknown service_id: {service_id}"}

        # Check slot conflict if exact time slot is provided
        if slot_time:
            slot_row = conn.execute(
                """
                SELECT id, is_booked FROM provider_availability
                WHERE provider_id = ? AND date = ? AND slot = ?
                """,
                (provider_id, scheduled_date, slot_time),
            ).fetchone()
            if slot_row and slot_row["is_booked"] == 1:
                return {
                    "status": "conflict",
                    "error": f"Slot {slot} for {prov['provider_name']} is already booked.",
                }
            if slot_row:
                conn.execute(
                    "UPDATE provider_availability SET is_booked = 1 WHERE id = ?",
                    (slot_row["id"],),
                )

        # Generate sequential booking & payment IDs
        max_b = conn.execute(
            "SELECT COALESCE(MAX(CAST(SUBSTR(booking_id, 2) AS INTEGER)), 0) FROM bookings WHERE booking_id GLOB 'B[0-9]*'"
        ).fetchone()[0]
        booking_id = f"B{int(max_b) + 1:06d}"

        max_p = conn.execute(
            "SELECT COALESCE(MAX(CAST(SUBSTR(payment_id, 2) AS INTEGER)), 0) FROM payments WHERE payment_id GLOB 'T[0-9]*'"
        ).fetchone()[0]
        payment_id = f"T{int(max_p) + 1:06d}"

        now_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        booking_area = normalize_area(area) or cust["area"] or "Karachi"

        conn.execute(
            """
            INSERT INTO bookings
            (booking_id, customer_id, provider_id, service_id, area, booked_at, scheduled_for, status, quoted_price_pkr, channel)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Pending', ?, 'AI Assistant')
            """,
            (
                booking_id,
                customer_id,
                provider_id,
                service_id,
                booking_area,
                now_ts,
                slot.strip(),
                float(amount_pkr),
            ),
        )
        conn.execute(
            """
            INSERT INTO payments
            (payment_id, booking_id, method, amount_pkr, paid_at, is_flagged_fraud)
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (payment_id, booking_id, payment_method, float(amount_pkr), now_ts),
        )

        return {
            "status": "confirmed",
            "booking_id": booking_id,
            "payment_id": payment_id,
            "customer_id": customer_id,
            "provider_id": provider_id,
            "provider_name": prov["provider_name"],
            "service_id": service_id,
            "service_name": svc["service_name"],
            "area": booking_area,
            "slot": slot.strip(),
            "amount_pkr": float(amount_pkr),
            "payment_method": payment_method,
        }


def cancel_booking_impl(
    booking_id: str,
    user_confirmed: bool,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Cancel an existing booking in SQLite after explicit user confirmation."""
    ok_conf, conf_msg = require_confirmation(user_confirmed, action="booking cancellation")
    if not ok_conf:
        return {"status": "blocked", "error": conf_msg}

    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT booking_id, provider_id, scheduled_for, status FROM bookings WHERE booking_id = ?",
            (booking_id.strip(),),
        ).fetchone()
        if not row:
            return {"status": "error", "error": f"Booking {booking_id} not found."}
        if row["status"] in ("Cancelled", "Completed"):
            return {
                "status": "unchanged",
                "booking_id": row["booking_id"],
                "current_status": row["status"],
                "message": f"Booking {booking_id} is already {row['status']}.",
            }

        conn.execute(
            "UPDATE bookings SET status = 'Cancelled' WHERE booking_id = ?",
            (row["booking_id"],),
        )

        # Free availability slot if scheduled_for includes date + time
        parts = str(row["scheduled_for"]).split()
        if len(parts) == 2:
            conn.execute(
                """
                UPDATE provider_availability
                SET is_booked = 0
                WHERE provider_id = ? AND date = ? AND slot = ?
                """,
                (row["provider_id"], parts[0], parts[1]),
            )

        return {
            "status": "cancelled",
            "booking_id": row["booking_id"],
            "previous_status": row["status"],
            "new_status": "Cancelled",
        }


def lookup_policy_impl(query: str) -> str:
    """
    Lightweight TF-IDF / keyword section search over sahulat_policies_faq.md.
    Avoids vector DB overhead for a ~1.3KB markdown file and returns exact policy snippets.
    """
    md_text = load_policy_text()
    sections = re.split(r"\n(?=##\s+)", md_text.strip())
    # Drop top H1 header block if standalone
    parsed_sections = [s.strip() for s in sections if s.strip().startswith("##")]
    if not parsed_sections:
        return md_text

    tokens = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2]
    # Expand common Roman Urdu policy terms to English equivalents
    ur_map = {
        "wapas": "refund",
        "paise": "refund payment",
        "cancel": "cancellations reschedule",
        "khatam": "incomplete",
        "late": "late arrive 60",
        "verified": "safety verified",
        "female": "female safety",
        "ladki": "female",
        "khatoon": "female",
        "paisa": "payment pricing",
        "support": "support escalation",
        "complaint": "report support",
        "charge": "pricing quote",
    }
    expanded = list(tokens)
    for tok in tokens:
        if tok in ur_map:
            expanded.extend(ur_map[tok].split())

    n_docs = len(parsed_sections)
    scored: list[tuple[float, str]] = []
    for sec in parsed_sections:
        sec_lower = sec.lower()
        score = 0.0
        for tok in set(expanded):
            tf = sec_lower.count(tok)
            if tf > 0:
                df = sum(1 for s in parsed_sections if tok in s.lower())
                idf = math.log((n_docs + 1) / (df + 0.5)) + 1.0
                score += tf * idf
        scored.append((score, sec))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = [sec for sc, sec in scored[:2] if sc > 0]
    if not top:
        return "No matching policy found in sahulat_policies_faq.md. Escalate to human support (9am-9pm)."
    return "\n\n".join(top)


# ---------------------------------------------------------------------------
# LangChain @tool wrappers exposed to specialist agents
# ---------------------------------------------------------------------------

@tool
def search_providers(
    category: str,
    area: str,
    max_price: float | None = None,
    service_name: str | None = None,
) -> str:
    """
    Search SQLite for top 3 verified Sahulat providers in an area.
    category must be one of: 'Home Services', 'Health', 'Bills & Top-ups', 'Education'.
    Returns compact JSON with id, name, service_id, service_name, rating, fee_pkr, area.
    """
    results = search_providers_impl(
        category=category, area=area, max_price=max_price, service_name=service_name
    )
    return json.dumps(results, ensure_ascii=False)


@tool
def check_availability(provider_id: str, date: str) -> str:
    """
    Check open time slots for a provider_id on a YYYY-MM-DD date (e.g. '2026-12-07').
    Returns compact JSON with available_slots or alternative_slots.
    """
    res = check_availability_impl(provider_id=provider_id, date=date)
    return json.dumps(res, ensure_ascii=False)


@tool
def create_booking_and_charge(
    customer_id: str,
    provider_id: str,
    service_id: str,
    slot: str,
    amount_pkr: float,
    user_confirmed: bool = False,
) -> str:
    """
    Create a persistent booking and simulated wallet payment in SQLite.
    slot must include full date and time as 'YYYY-MM-DD HH:MM' (e.g. '2026-12-07 15:00').
    ALWAYS blocked if user_confirmed is False or amount_pkr > SESSION_SPEND_LIMIT.
    """
    res = create_booking_and_charge_impl(
        customer_id=customer_id,
        provider_id=provider_id,
        service_id=service_id,
        slot=slot,
        amount_pkr=amount_pkr,
        user_confirmed=user_confirmed,
    )
    return json.dumps(res, ensure_ascii=False)


@tool
def cancel_booking(booking_id: str, user_confirmed: bool = False) -> str:
    """
    Cancel an existing booking in SQLite. Blocked unless user_confirmed is True.
    """
    res = cancel_booking_impl(
        booking_id=booking_id,
        user_confirmed=user_confirmed,
    )
    return json.dumps(res, ensure_ascii=False)


@tool
def lookup_policy(query: str) -> str:
    """
    Look up official Sahulat policies (refunds, cancellations, pricing, payments, safety, support)
    from sahulat_policies_faq.md. Always ground policy answers in this tool's output.
    """
    return lookup_policy_impl(query)


@tool
def get_customer_bookings_tool(customer_id: str) -> str:
    """Fetch recent bookings for a customer_id so cancellations or status checks are accurate."""
    rows = get_customer_bookings(customer_id=customer_id, limit=5)
    compact = [
        {
            "booking_id": r["booking_id"],
            "service_name": r["service_name"],
            "provider_name": r["provider_name"],
            "scheduled_for": r["scheduled_for"],
            "status": r["status"],
            "quoted_price_pkr": r["quoted_price_pkr"],
        }
        for r in rows
    ]
    return json.dumps(compact, ensure_ascii=False)
