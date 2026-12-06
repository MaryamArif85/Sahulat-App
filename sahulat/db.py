"""SQLite database initialization and loader for Sahulat_Data_Pack/clean/."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

from sahulat.config import get_settings

FALLBACK_POLICY_MD = """# Sahulat Help Centre - Policies & FAQ (synthetic, for FemHack 2026)

## Refunds
- Full refund if the provider does not arrive within 60 minutes of the booked slot (No-show).
- Partial refund (up to 50%) if work is left incomplete, after review by support within 48 hours.
- Completed and rated bookings are not refundable after 7 days.
- Refunds go back to the original payment method within 3-5 working days (Raast/wallets) or 7 days (card).

## Cancellations & rescheduling
- Free cancellation or reschedule up to 2 hours before the slot.
- Late cancellation fee: PKR 200 for home services, none for health or education.

## Pricing
- The app shows a price range; the provider confirms the final quote before starting.
- Charging above the confirmed quote is not allowed; customers should report it.

## Payments
- Accepted: Raast, JazzCash, Easypaisa, debit/credit card, Sahulat Wallet, cash on service.
- If money was deducted but payment failed, it is auto-reversed within 24 hours; otherwise support escalates.

## Safety
- All providers shown as Verified have passed ID checks.
- Customers may request a female provider for home visits where available.

## Support hours & escalation
- AI assistant: 24/7. Human support: 9am-9pm. Urgent safety issues are escalated immediately.
"""

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    gender TEXT,
    email TEXT,
    phone TEXT,
    area TEXT,
    city TEXT,
    signup_date TEXT,
    preferred_language TEXT
);

CREATE TABLE IF NOT EXISTS services (
    service_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    service_name TEXT NOT NULL,
    min_price_pkr REAL NOT NULL,
    max_price_pkr REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS providers (
    provider_id TEXT PRIMARY KEY,
    provider_name TEXT NOT NULL,
    service_id TEXT NOT NULL,
    category TEXT NOT NULL,
    areas_served TEXT NOT NULL,
    rating_avg REAL DEFAULT 4.0,
    years_experience INTEGER DEFAULT 1,
    verified INTEGER DEFAULT 1,
    joined_date TEXT,
    service_name TEXT,
    min_price_pkr REAL,
    max_price_pkr REAL,
    FOREIGN KEY (service_id) REFERENCES services(service_id)
);

CREATE TABLE IF NOT EXISTS provider_availability (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_id TEXT NOT NULL,
    date TEXT NOT NULL,
    slot TEXT NOT NULL,
    is_booked INTEGER DEFAULT 0,
    UNIQUE(provider_id, date, slot),
    FOREIGN KEY (provider_id) REFERENCES providers(provider_id)
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    provider_id TEXT NOT NULL,
    service_id TEXT NOT NULL,
    area TEXT NOT NULL,
    booked_at TEXT NOT NULL,
    scheduled_for TEXT NOT NULL,
    status TEXT NOT NULL,
    quoted_price_pkr REAL NOT NULL,
    channel TEXT DEFAULT 'AI Assistant',
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
    FOREIGN KEY (provider_id) REFERENCES providers(provider_id),
    FOREIGN KEY (service_id) REFERENCES services(service_id)
);

CREATE TABLE IF NOT EXISTS payments (
    payment_id TEXT PRIMARY KEY,
    booking_id TEXT NOT NULL,
    method TEXT NOT NULL,
    amount_pkr REAL NOT NULL,
    paid_at TEXT NOT NULL,
    is_flagged_fraud INTEGER DEFAULT 0,
    FOREIGN KEY (booking_id) REFERENCES bookings(booking_id)
);

CREATE TABLE IF NOT EXISTS reviews (
    review_id TEXT PRIMARY KEY,
    booking_id TEXT NOT NULL,
    rating REAL NOT NULL,
    comment TEXT,
    reviewed_at TEXT,
    FOREIGN KEY (booking_id) REFERENCES bookings(booking_id)
);

CREATE TABLE IF NOT EXISTS session_spend (
    session_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    total_spent_pkr REAL NOT NULL DEFAULT 0.0,
    area TEXT DEFAULT '',
    language TEXT DEFAULT 'English',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (session_id, customer_id)
);

CREATE INDEX IF NOT EXISTS idx_providers_cat ON providers(category);
CREATE INDEX IF NOT EXISTS idx_avail_pid_date ON provider_availability(provider_id, date);
CREATE INDEX IF NOT EXISTS idx_bookings_cust ON bookings(customer_id);
"""


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a thread-safe SQLite connection configured with row_factory."""
    target = db_path or get_settings().database_path
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        yield conn
        conn.commit()
    finally:
        conn.close()


def _seed_fallback_data(conn: sqlite3.Connection) -> None:
    """Populate realistic Karachi seed data when Sahulat_Data_Pack/clean is absent."""
    customers = [
        ("C00001", "Areeba Memon", "F", "areeba.memon1@example.pk", "0348-2721960", "North Nazimabad", "Karachi", "2026-03-07", "Roman Urdu"),
        ("C00002", "Yasir Mirza", "M", "yasir.mirza2@example.pk", "0347-5025425", "Gulshan-e-Iqbal", "Karachi", "2025-03-24", "English"),
        ("C00003", "Saba Qureshi", "F", "saba.qureshi3@example.pk", "0301-8891122", "DHA", "Karachi", "2025-06-15", "English"),
        ("C00004", "Bilal Siddiqui", "M", "bilal.siddiqui4@example.pk", "0333-4411223", "Clifton", "Karachi", "2025-09-12", "Roman Urdu"),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO customers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        customers,
    )

    services = [
        ("S001", "Home Services", "AC Repair", 2500, 6000),
        ("S002", "Home Services", "Electrician", 800, 3000),
        ("S003", "Home Services", "Plumber", 700, 2800),
        ("S004", "Home Services", "Deep Cleaning", 3000, 9000),
        ("S007", "Health", "GP Consultation", 1000, 2500),
        ("S008", "Health", "Lab Test at Home", 1500, 6000),
        ("S009", "Health", "Physiotherapy Session", 2000, 4500),
        ("S010", "Health", "Dental Check-up", 1500, 4000),
        ("S011", "Bills & Top-ups", "Electricity Bill", 2000, 25000),
        ("S015", "Education", "Home Tutor (Math)", 3000, 12000),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO services VALUES (?, ?, ?, ?, ?)",
        services,
    )

    providers = [
        ("P0001", "Kamran Technician", "S001", "Home Services", "DHA;Clifton;PECHS;Gulshan-e-Iqbal", 4.82, 9, 1, "2025-01-15", "AC Repair", 2500, 6000),
        ("P0002", "Tariq Cooling Experts", "S001", "Home Services", "North Nazimabad;Gulshan-e-Iqbal;DHA", 4.65, 6, 1, "2025-02-20", "AC Repair", 2500, 6000),
        ("P0003", "Aslam Electric Works", "S002", "Home Services", "DHA;Clifton;Saddar;PECHS", 4.74, 11, 1, "2025-03-01", "Electrician", 800, 3000),
        ("P0004", "Salman Plumbing", "S003", "Home Services", "Gulshan-e-Iqbal;North Nazimabad;FB Area", 4.55, 7, 1, "2025-04-10", "Plumber", 700, 2800),
        ("P0005", "Dr. Sana Raza", "S007", "Health", "Gulshan-e-Iqbal;PECHS;DHA;Clifton", 4.88, 12, 1, "2025-01-10", "GP Consultation", 1000, 2500),
        ("P0006", "Dr. Asad Khan", "S010", "Health", "North Nazimabad;Clifton;DHA", 4.81, 10, 1, "2025-01-22", "Dental Check-up", 1500, 4000),
        ("P0007", "Komal Diagnostics", "S008", "Health", "Clifton;DHA;Gulshan-e-Iqbal;Saddar", 4.62, 5, 1, "2025-05-05", "Lab Test at Home", 1500, 6000),
        ("P0008", "Hamza Utility Desk", "S011", "Bills & Top-ups", "DHA;Gulshan-e-Iqbal;North Nazimabad", 4.70, 4, 1, "2025-06-01", "Electricity Bill", 2000, 25000),
        ("P0009", "Ayesha Math Academy", "S015", "Education", "DHA;Clifton;PECHS;Gulshan-e-Iqbal", 4.90, 8, 1, "2025-03-18", "Home Tutor (Math)", 3000, 12000),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO providers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        providers,
    )

    avail = []
    for pid, _, _, _, _, _, _, _, _, _, _, _ in providers:
        for dt in ("2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09"):
            for sl in ("09:00", "11:00", "15:00", "17:00", "19:00"):
                avail.append((pid, dt, sl, 0))
    conn.executemany(
        "INSERT OR IGNORE INTO provider_availability (provider_id, date, slot, is_booked) VALUES (?, ?, ?, ?)",
        avail,
    )

    conn.execute(
        """INSERT OR IGNORE INTO bookings VALUES
        ('B000001', 'C00001', 'P0002', 'S001', 'North Nazimabad', '2026-12-05 14:00:00', '2026-12-07', 'Pending', 3500, 'AI Assistant')"""
    )
    conn.execute(
        """INSERT OR IGNORE INTO payments VALUES
        ('T000001', 'B000001', 'Sahulat Wallet', 3500, '2026-12-05 14:01:00', 0)"""
    )


def init_db(db_path: Path | None = None, data_dir: Path | None = None, force_reload: bool = False) -> dict[str, int]:
    """
    Create SQLite tables and load Sahulat_Data_Pack/clean/ datasets.
    Idempotent unless force_reload=True. Falls back to synthetic seed data if CSVs are absent.
    """
    settings = get_settings()
    target_db = db_path or settings.database_path
    source_dir = data_dir or settings.data_dir

    with get_connection(target_db) as conn:
        if force_reload:
            for tbl in (
                "reviews",
                "payments",
                "bookings",
                "provider_availability",
                "providers",
                "services",
                "customers",
            ):
                conn.execute(f"DROP TABLE IF EXISTS {tbl}")

        conn.executescript(SCHEMA_SQL)

        existing = conn.execute("SELECT COUNT(*) FROM providers").fetchone()[0]
        if existing > 0 and not force_reload:
            return get_db_stats(target_db)

        required_files = ["customers.csv", "services.csv", "providers.csv", "provider_availability.csv"]
        has_pack = source_dir.exists() and all((source_dir / f).exists() for f in required_files)

        if not has_pack:
            _seed_fallback_data(conn)
            conn.commit()
            return get_db_stats(target_db)

        # 1. Customers
        customers_df = pd.read_csv(source_dir / "customers.csv")
        customers_df.to_sql("customers", conn, if_exists="append", index=False)

        # 2. Services
        services_df = pd.read_csv(source_dir / "services.csv")
        services_df.to_sql("services", conn, if_exists="append", index=False)

        # 3. Providers (merge providers.json metadata if present, otherwise join services)
        providers_json = source_dir / "providers.json"
        if providers_json.exists():
            with open(providers_json, encoding="utf-8") as fh:
                prov_data = json.load(fh)
            providers_df = pd.DataFrame(prov_data)
        else:
            providers_df = pd.read_csv(source_dir / "providers.csv").merge(
                services_df[["service_id", "service_name", "min_price_pkr", "max_price_pkr"]],
                on="service_id",
                how="left",
            )
        providers_df["verified"] = providers_df["verified"].astype(int)
        providers_df.to_sql("providers", conn, if_exists="append", index=False)

        # 4. Provider availability
        avail_df = pd.read_csv(source_dir / "provider_availability.csv")
        avail_df["is_booked"] = 0
        avail_df.to_sql("provider_availability", conn, if_exists="append", index=False)

        # 5. Bookings
        bookings_path = source_dir / "bookings.csv"
        if bookings_path.exists():
            bookings_df = pd.read_csv(bookings_path)
            bookings_df.to_sql("bookings", conn, if_exists="append", index=False)

        # 6. Payments
        payments_path = source_dir / "payments.csv"
        if payments_path.exists():
            payments_df = pd.read_csv(payments_path)
            payments_df.to_sql("payments", conn, if_exists="append", index=False)

        # 7. Reviews
        reviews_path = source_dir / "reviews.csv"
        if reviews_path.exists():
            reviews_df = pd.read_csv(reviews_path)
            reviews_df.to_sql("reviews", conn, if_exists="append", index=False)

        conn.commit()

    return get_db_stats(target_db)


def get_db_stats(db_path: Path | None = None) -> dict[str, int]:
    """Return row counts for core tables."""
    with get_connection(db_path) as conn:
        stats: dict[str, int] = {}
        for tbl in ("customers", "services", "providers", "provider_availability", "bookings", "payments"):
            stats[tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        return stats


def get_customers_sample(limit: int = 40, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return a diverse sample of customer profiles for the mock profile dropdown."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT customer_id, full_name, gender, area, city, preferred_language
            FROM customers
            ORDER BY customer_id ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_customer_by_id(customer_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Fetch a single customer profile."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT customer_id, full_name, gender, area, city, preferred_language
            FROM customers
            WHERE customer_id = ?
            """,
            (customer_id,),
        ).fetchone()
        return dict(row) if row else None


def get_customer_bookings(customer_id: str, limit: int = 12, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Fetch persisted bookings for the selected customer (survives restarts)."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                b.booking_id,
                b.customer_id,
                b.provider_id,
                p.provider_name,
                b.service_id,
                s.service_name,
                s.category,
                b.area,
                b.booked_at,
                b.scheduled_for,
                b.status,
                b.quoted_price_pkr,
                b.channel,
                pay.method AS payment_method
            FROM bookings b
            LEFT JOIN providers p ON b.provider_id = p.provider_id
            LEFT JOIN services s ON b.service_id = s.service_id
            LEFT JOIN payments pay ON b.booking_id = pay.booking_id
            WHERE b.customer_id = ?
            ORDER BY b.booked_at DESC, b.booking_id DESC
            LIMIT ?
            """,
            (customer_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def get_session_state_db(
    session_id: str,
    customer_id: str,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Load persisted cumulative session spending and memory across server restarts."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS session_spend (
                session_id TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                total_spent_pkr REAL NOT NULL DEFAULT 0.0,
                area TEXT DEFAULT '',
                language TEXT DEFAULT 'English',
                updated_at TEXT NOT NULL,
                PRIMARY KEY (session_id, customer_id)
            )
            """
        )
        row = conn.execute(
            """
            SELECT session_id, customer_id, total_spent_pkr, area, language, updated_at
            FROM session_spend
            WHERE session_id = ? AND customer_id = ?
            """,
            (session_id, customer_id),
        ).fetchone()
        return dict(row) if row else None


def save_session_state_db(
    session_id: str,
    customer_id: str,
    total_spent_pkr: float,
    area: str = "",
    language: str = "English",
    db_path: Path | None = None,
) -> None:
    """Persist cumulative session spend and preferences to SQLite."""
    from datetime import datetime

    now_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS session_spend (
                session_id TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                total_spent_pkr REAL NOT NULL DEFAULT 0.0,
                area TEXT DEFAULT '',
                language TEXT DEFAULT 'English',
                updated_at TEXT NOT NULL,
                PRIMARY KEY (session_id, customer_id)
            )
            """
        )
        conn.execute(
            """
            INSERT INTO session_spend (session_id, customer_id, total_spent_pkr, area, language, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id, customer_id) DO UPDATE SET
                total_spent_pkr = excluded.total_spent_pkr,
                area = CASE WHEN excluded.area != '' THEN excluded.area ELSE session_spend.area END,
                language = CASE WHEN excluded.language != '' THEN excluded.language ELSE session_spend.language END,
                updated_at = excluded.updated_at
            """,
            (session_id, customer_id, float(total_spent_pkr), area, language, now_ts),
        )


def load_policy_text() -> str:
    """Load official sahulat_policies_faq.md or return built-in fallback copy."""
    path = get_settings().policy_file_path
    if path.exists():
        return path.read_text(encoding="utf-8")
    return FALLBACK_POLICY_MD
