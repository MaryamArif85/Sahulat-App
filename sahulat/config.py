"""Central configuration loader for Sahulat Multi-Agent Concierge."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings loaded from environment variables."""

    primary_provider: str
    groq_model: str
    gemini_model: str
    gemini_fallback_model: str
    session_spend_limit_pkr: float
    database_path: Path
    data_dir: Path
    langsmith_tracing: bool
    langsmith_project: str
    langsmith_api_key: str

    @property
    def policy_file_path(self) -> Path:
        """Return path to the official Sahulat FAQ & policy markdown."""
        candidate = self.data_dir / "sahulat_policies_faq.md"
        if candidate.exists():
            return candidate
        return BASE_DIR / "Sahulat_Data_Pack" / "clean" / "sahulat_policies_faq.md"


def get_settings() -> Settings:
    """
    Read current environment variables into a Settings object.
    Supports recommended LANGSMITH_* variables with fallback to legacy LANGCHAIN_*.
    """
    db_raw = os.getenv("DATABASE_PATH", "sahulat.db")
    db_path = Path(db_raw) if Path(db_raw).is_absolute() else BASE_DIR / db_raw

    data_raw = os.getenv("DATA_DIR", "Sahulat_Data_Pack/clean")
    data_dir = Path(data_raw) if Path(data_raw).is_absolute() else BASE_DIR / data_raw

    tracing_raw = (
        os.getenv("LANGSMITH_TRACING")
        or os.getenv("LANGCHAIN_TRACING_V2")
        or "true"
    )
    tracing = tracing_raw.strip().lower() in {"1", "true", "yes"}

    project = (
        os.getenv("LANGSMITH_PROJECT")
        or os.getenv("LANGCHAIN_PROJECT")
        or "Sahulat-App"
    ).strip()

    api_key = (
        os.getenv("LANGSMITH_API_KEY")
        or os.getenv("LANGCHAIN_API_KEY")
        or ""
    ).strip()

    enabled = tracing and bool(api_key) and not api_key.startswith("your_")

    # Synchronize both LANGSMITH_* and LANGCHAIN_* so LangGraph & LangSmith SDK work together
    if enabled:
        os.environ["LANGSMITH_TRACING"] = "true"
        os.environ["LANGSMITH_PROJECT"] = project
        os.environ["LANGSMITH_API_KEY"] = api_key
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGCHAIN_PROJECT"] = project
        os.environ["LANGCHAIN_API_KEY"] = api_key
    else:
        os.environ["LANGSMITH_TRACING"] = "false"
        os.environ["LANGCHAIN_TRACING_V2"] = "false"

    try:
        spend_limit = float(os.getenv("SESSION_SPEND_LIMIT_PKR", "15000"))
    except ValueError:
        spend_limit = 15000.0

    return Settings(
        primary_provider=os.getenv("PRIMARY_PROVIDER", "groq").strip().lower(),
        groq_model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.6-flash").strip(),
        gemini_fallback_model=os.getenv(
            "GEMINI_FALLBACK_MODEL", "gemini-2.5-flash"
        ).strip(),
        session_spend_limit_pkr=spend_limit,
        database_path=db_path,
        data_dir=data_dir,
        langsmith_tracing=enabled,
        langsmith_project=project,
        langsmith_api_key=api_key,
    )
