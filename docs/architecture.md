# System Architecture & Data Flow — Sahulat Multi-Agent Concierge

## 1. End-to-End Architecture Diagram

```mermaid
flowchart TD
    UI["Mobile-First Super-App UI\n(static/index.html — Tailwind + JS)"] -->|"POST /api/chat"| API["FastAPI Server (app.py)\nSession Store + SQLite Persistence"]
    API -->|"PII Scrub (redact_pii)"| Graph["LangGraph Runner (sahulat/graph.py)\nWindowed History (last 6 msgs)"]
    Graph -->|"Pre-Screen (<1ms, 0 tokens)"| Guard["Guardrails (sahulat/guardrails.py)\nPrompt Injection / Medical Rx / Scope Filter"]
    Guard -->|"Blocked"| Refusal["Polite Refusal Response"]
    Guard -->|"Allowed"| Orch["SahulatOrchestrator\nStructured Intent + Entity Extraction"]

    Orch -->|"home_services / bills / edu"| Ustaad["UstaadConcierge\nHome Maintenance Specialist"]
    Orch -->|"health"| Sehat["SehatNavigator\nNon-Diagnostic Patient Care"]
    Orch -->|"policy_support / cancel"| Muhafiz["SahulatMuhafiz\nPolicy & Compliance Officer"]

    Ustaad <-->|"search_providers\ncheck_availability"| DB[("SQLite sahulat.db\ncustomers, services, providers,\navailability, bookings, payments, session_spend")]
    Sehat <-->|"search_providers\ncheck_availability"| DB
    Muhafiz <-->|"get_customer_bookings_tool"| DB
    Muhafiz <-->|"lookup_policy (TF-IDF)"| FAQ["sahulat_policies_faq.md"]

    Ustaad & Sehat & Muhafiz -->|"Generate Card\n(user_confirmed=False)"| Card["Interactive HITL Confirmation Card\nConfirm Booking & Pay / Cancel"]
    Card -->|"User clicks Confirm\n(POST /api/confirm)"| Exec["create_booking_and_charge_impl /\ncancel_booking_impl (user_confirmed=True)"]
    Exec -->|"Spend Limit <= PKR 15,000"| DB

    Orch & Ustaad & Sehat & Muhafiz -.->|"Round-Robin + 429/503 Failover"| LLM["RotatingLLMClient (sahulat/llm_factory.py)\nGroq -> Google Gemini"]
    Graph & Orch & Ustaad & Sehat & Muhafiz -.->|"PII-Redacted @traceable Spans"| LS["LangSmith (Project: Sahulat-App)"]
```

## 2. Component Responsibilities

| Component | Module | Responsibility |
|---|---|---|
| **Web UI** | `static/index.html` | Consumer super-app chat, customer dropdown, quick-action chips, HITL Confirmation Cards, collapsible Live System Inspector. |
| **API Layer** | `app.py` | FastAPI endpoints (`/api/chat`, `/api/confirm`, `/api/session/{id}`, `/api/customers`, `/api/health`) and server-side confirmation token validation. |
| **Database Layer** | `sahulat/db.py` | SQLite schema creation, `Sahulat_Data_Pack/clean/` ingestion (with fallback synthetic seeding), booking history, and persistent `session_spend` tracking. |
| **Guardrails** | `sahulat/guardrails.py` | Regex masking for CNIC, Pakistani mobile numbers, emails, and API keys; logging filter; spend limit check; confirmation gate; prompt injection & medical Rx filter. |
| **LLM Factory** | `sahulat/llm_factory.py` | Thread-safe round-robin key rotation (`GROQ_API_KEY_1/2`, `GOOGLE_API_KEY_1/2`) with automatic failover on `429`/`503`/quota errors. |
| **Deterministic Tools** | `sahulat/tools.py` | Lean `@tool` functions querying SQLite (`search_providers`, `check_availability`, `create_booking_and_charge`, `cancel_booking`, `get_customer_bookings_tool`) and TF-IDF policy search (`lookup_policy`). |
| **Agents & Graph** | `sahulat/agents.py`, `sahulat/graph.py`, `sahulat/state.py` | LangGraph `StateGraph` orchestrating `SahulatOrchestrator` and the three specialists with 6-message windowing and LangSmith `@traceable` telemetry. |
