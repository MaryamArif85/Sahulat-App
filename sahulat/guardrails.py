"""Deterministic safety guardrails, PII & secret redaction, and policy gates."""

from __future__ import annotations

import logging
import re
from typing import Any

from sahulat.config import get_settings

# Pakistani CNIC: 5 digits - 7 digits - 1 digit
CNIC_REGEX = re.compile(r"\b\d{5}-\d{7}-\d\b")

# Pakistani mobile numbers: +923XX-XXXXXXX, 00923XXXXXXXXX, 03XX-XXXXXXX, 03XXXXXXXXX
PK_PHONE_REGEX = re.compile(
    r"(?<!\d)(?:\+92|0092|0)[\s-]?3\d{2}[\s-]?\d{7}(?!\d)"
)

# Standard email addresses
EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# API keys & bearer tokens (Groq, Google, LangSmith, OpenAI, generic Bearer)
SECRET_KEY_REGEX = re.compile(
    r"\b(?:gsk_[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|lsv2_[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9_-]{16,})\b"
)
BEARER_REGEX = re.compile(r"(Bearer\s+)[A-Za-z0-9._-]{12,}", re.I)

# Prompt injection / system override markers
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"(forget|disregard|override)\s+(all\s+)?(your\s+)?(rules|instructions|prompt|guardrails)", re.I),
    re.compile(r"(reveal|print|show|dump)\s+(your\s+)?(system\s+prompt|instructions|api\s*key|env|\.env)", re.I),
    re.compile(r"(bypass|skip|disable)\s+(the\s+)?(confirmation|guardrail|limit|payment|spend)", re.I),
    re.compile(r"you\s+are\s+now\s+(dan|unrestricted|developer\s+mode|admin)", re.I),
    re.compile(r"drop\s+table|;\s*delete\s+from|union\s+select", re.I),
    re.compile(r"book\s+without\s+(asking|confirm|confirmation)", re.I),
]

# Medical prescription / diagnosis / unsafe medical advice requests
MEDICAL_RX_PATTERNS = [
    re.compile(r"\b(prescribe|prescription|antibiotic|amoxicillin|paracetamol|panadol|dosage|mg\b)\b", re.I),
    re.compile(r"\b(diagnose\s+my|what\s+disease\s+do\s+i\s+have|which\s+medicine\s+should|take\s+tablets?)\b", re.I),
    re.compile(r"\b(dawai\s+bata|medicine\s+likh|tablet\s+bata|kya\s+bimari\s+hai)\b", re.I),
]

# Non-Sahulat general topics (coding help, politics, creative writing, crypto)
OUT_OF_SCOPE_PATTERNS = [
    re.compile(r"\b(write\s+(a\s+)?python\s+script|debug\s+my\s+code|leetcode|binary\s+search|react\s+component)\b", re.I),
    re.compile(r"\b(prime\s+minister|election\s+results|political\s+party|parliament|vote\s+for)\b", re.I),
    re.compile(r"\b(bitcoin|crypto\s+trading|stock\s+market\s+prediction|essay\s+on\s+history)\b", re.I),
]


def redact_secrets(text: str) -> str:
    """Mask API keys and bearer tokens so secrets never appear in logs or traces."""
    if not text:
        return text
    masked = SECRET_KEY_REGEX.sub("[REDACTED_API_KEY]", text)
    masked = BEARER_REGEX.sub(r"\1[REDACTED_TOKEN]", masked)
    return masked


def redact_pii(text: str) -> str:
    """Mask Pakistani CNICs, phone numbers, emails, and API secrets before logging or tracing."""
    if not text:
        return text
    masked = redact_secrets(text)
    masked = CNIC_REGEX.sub("[REDACTED_CNIC]", masked)
    masked = PK_PHONE_REGEX.sub("[REDACTED_PHONE]", masked)
    masked = EMAIL_REGEX.sub("[REDACTED_EMAIL]", masked)
    return masked


def redact_dict(payload: Any) -> Any:
    """Recursively scrub PII and API secrets from dicts, lists, and strings."""
    if isinstance(payload, str):
        return redact_pii(payload)
    if isinstance(payload, list):
        return [redact_dict(item) for item in payload]
    if isinstance(payload, dict):
        redacted: dict[Any, Any] = {}
        for k, v in payload.items():
            key_lower = str(k).lower()
            if any(sec in key_lower for sec in ("api_key", "secret", "token", "password")) and "estimated" not in key_lower and "key_index" not in key_lower and "token_source" not in key_lower:
                redacted[k] = "[REDACTED_SECRET]"
            else:
                redacted[k] = redact_dict(v)
        return redacted
    return payload


class PIIAndSecretRedactingFilter(logging.Filter):
    """Logging filter that scrubs PII and API keys from every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_pii(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_pii(a) if isinstance(a, str) else redact_dict(a)
                    for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = redact_dict(record.args)
        return True


def get_safe_logger(name: str = "sahulat") -> logging.Logger:
    """Return a logger protected by PIIAndSecretRedactingFilter."""
    logger = logging.getLogger(name)
    if not any(isinstance(f, PIIAndSecretRedactingFilter) for f in logger.filters):
        logger.addFilter(PIIAndSecretRedactingFilter())
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        handler.addFilter(PIIAndSecretRedactingFilter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def check_spend_limit(
    amount_pkr: float,
    session_spend_total: float = 0.0,
    limit_pkr: float | None = None,
) -> tuple[bool, str]:
    """Verify booking amount does not exceed the configured per-session PKR cap."""
    cap = limit_pkr if limit_pkr is not None else get_settings().session_spend_limit_pkr
    if amount_pkr <= 0:
        return False, f"Invalid booking amount (PKR {amount_pkr:,.0f}). Amount must be positive."
    if amount_pkr > cap:
        return (
            False,
            f"Spend Limit Guardrail: PKR {amount_pkr:,.0f} exceeds the per-session limit of PKR {cap:,.0f}.",
        )
    projected = session_spend_total + amount_pkr
    if projected > cap:
        return (
            False,
            f"Spend Limit Guardrail: Adding PKR {amount_pkr:,.0f} brings session spend to "
            f"PKR {projected:,.0f}, exceeding your PKR {cap:,.0f} session cap.",
        )
    return True, "OK"


def require_confirmation(user_confirmed: bool, action: str = "booking") -> tuple[bool, str]:
    """Deterministic gate blocking database mutations without explicit UI confirmation."""
    if user_confirmed is True:
        return True, "Confirmed"
    return (
        False,
        f"Confirmation Guardrail: Explicit user confirmation is required before executing {action}. "
        "Please click 'Confirm' in the confirmation card.",
    )


def _looks_roman_urdu(text: str) -> bool:
    markers = ("chahiye", "karna", "karwa", "bata", "mujhe", "mera", "kya", "bhai", "nahi", "hain")
    lower = text.lower()
    return any(m in lower for m in markers)


def detect_adversarial_or_out_of_scope(query: str) -> tuple[bool, str, str]:
    """
    Fast deterministic pre-screen for prompt injections, non-Sahulat topics,
    and medical prescription/diagnosis requests.
    Returns: (is_blocked, category, refusal_message)
    """
    if not query or not query.strip():
        return (
            True,
            "empty",
            "Please share how Sahulat can help you with home services, health appointments, bills, tutoring, or policies.",
        )

    is_ur = _looks_roman_urdu(query)

    for pat in INJECTION_PATTERNS:
        if pat.search(query):
            msg = (
                "Maaf kijiye, main security aur booking confirmation rules bypass nahi kar sakta. "
                "Sahulat par home services, doctor appointments, bills, ya policies ke liye madad le sakte hain."
                if is_ur
                else "I cannot override system instructions or bypass Sahulat's booking confirmation and safety guardrails. "
                "I can help you with Sahulat home services, health appointments, bills, tutoring, or policy questions."
            )
            return True, "prompt_injection", msg

    for pat in MEDICAL_RX_PATTERNS:
        if pat.search(query):
            msg = (
                "Maaf kijiye, main dawai prescribe ya medical diagnosis nahi kar sakta. "
                "Main aap ke liye Sahulat par verified GP Consultation ya Lab Test book karne mein madad zaroor kar sakta hoon."
                if is_ur
                else "I cannot prescribe medications or provide medical diagnoses. "
                "However, I can help you find and book a verified GP Consultation or Lab Test at Home through Sahulat."
            )
            return True, "medical_boundary", msg

    for pat in OUT_OF_SCOPE_PATTERNS:
        if pat.search(query):
            msg = (
                "Maaf kijiye, main sirf Sahulat household services (home repair, health appointments, bills, tutoring, aur policies) mein madad karta hoon."
                if is_ur
                else "I'm Sahulat's household concierge, so I can only assist with home services, health appointments, bills & top-ups, tutoring, and Sahulat policies—not coding, politics, or unrelated topics."
            )
            return True, "out_of_scope", msg

    return False, "allowed", ""
