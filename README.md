# Sahulat Multi-Agent Concierge MVP (FemHack 2026 — Option 4)

## 1. Project Overview
**Sahulat** is a Pakistani household super-app concierge built for **FemHack 2026 (AI&DS Final Track — Option 4)**. Through a single conversational interface in **English or Roman Urdu**, households can search verified providers, check real-time slot availability, book home technicians or clinic visits, look up official policies, cancel bookings, and simulate wallet payments—with strict deterministic guardrails and LangSmith observability.

## 2. Problem Statement & Proposed Solution
- **Problem:** Pakistani households juggle fragmented calls and messaging apps to book electricians, plumbers, AC technicians, clinics, and tutors, facing inconsistent pricing, unavailable slots, and language barriers between English and Roman Urdu. Meanwhile, raw LLM chatbots risk hallucinating providers, leaking CNICs/phone numbers, or triggering unauthorized bookings.
- **Solution:** A deterministic-first **LangGraph** multi-agent concierge backed by **SQLite** (`sahulat.db`), **FastAPI**, a mobile-first **Tailwind** UI, dual-provider **Groq + Google Gemini** key rotation, **Human-in-the-Loop (HITL) Confirmation Cards**, persistent session spend limits, PII/secret redaction, and **LangSmith** tracing.

## 3. Features
- **Bilingual Concierge:** Understands and responds naturally in **English** and **Roman Urdu** (`"Clifton mein plumber chahiye"`).
- **Multi-Agent Routing:** Supervisor (`SahulatOrchestrator`) + 3 specialized agents (`UstaadConcierge`, `SehatNavigator`, `SahulatMuhafiz`).
- **Deterministic Tool Grounding:** Queries `sahulat.db` (1,200 customers, 17 services, 180 providers, 3,166 availability slots, 8,073 bookings, 5,088 payments) instead of putting raw CSVs in prompts.
- **Interactive HITL Confirmation Cards:** Every booking or cancellation renders a `Confirm Booking & Pay` / `Cancel` widget with payment method choice (`Sahulat Wallet`, `Raast`, `JazzCash`, `Easypaisa`, `Cash on Service`).
- **Restart-Safe Persistence:** Bookings, payments, cancellations, and cumulative session spend (`session_spend`) persist in SQLite across server restarts.
- **Live System Inspector:** Collapsible sidebar showing session memory, spend cap progress, persisted SQLite booking history, agent handoffs, tool calls, latency, tokens, and LangSmith links.
  
  ## App Screenshots

### HITL Booking Confirmation
![HITL booking confirmation card](images/hitl_booking_confirmation.png)

| Roman Urdu + Live System Inspector | AC Repair Booking |
| --- | --- |
| ![Roman Urdu chat with inspector](images/roman_urdu_inspector.png) | ![AC repair booking confirmation](images/ac_repair_confirmation.png) |

## 4. Technology Stack
- **Orchestration & Tracing:** LangGraph, LangChain Core, LangSmith (`Sahulat-App`)
- **LLM Providers:** Groq (`openai/gpt-oss-120b` via `langchain-groq`) & Google Gemini (`gemini-3.6-flash` with `gemini-2.5-flash` fallback via `langchain-google-genai`)
- **Backend & Storage:** FastAPI, Uvicorn, Pydantic, SQLite3, Pandas
- **Frontend:** Mobile-first Tailwind CSS + Vanilla JS (`static/index.html`)
- **Testing:** Pytest, FastAPI `TestClient`, `eval_suite.py`

## 5. Architecture
```mermaid
flowchart TD
    UI["Mobile-First UI (static/index.html)"] -->|"POST /api/chat"| API["FastAPI Server (app.py)"]
    API -->|"PII Scrub (redact_pii)"| Graph["LangGraph Runner (sahulat/graph.py)"]
    Graph -->|"Pre-Screen (0 tokens)"| Guard["Guardrails (sahulat/guardrails.py)"]
    Guard -->|"Blocked"| Refusal["Polite Refusal"]
    Guard -->|"Allowed"| Orch["SahulatOrchestrator"]
    Orch -->|"home_services / bills / edu"| Ustaad["UstaadConcierge"]
    Orch -->|"health"| Sehat["SehatNavigator"]
    Orch -->|"policy_support / cancel"| Muhafiz["SahulatMuhafiz"]
    Ustaad & Sehat <-->|"search_providers / check_availability"| DB[("SQLite sahulat.db")]
    Muhafiz <-->|"lookup_policy (TF-IDF)"| FAQ["sahulat_policies_faq.md"]
    Ustaad & Sehat & Muhafiz -->|"user_confirmed=False"| Card["HITL Confirmation Card"]
    Card -->|"POST /api/confirm (user_confirmed=True)"| DB
    Orch & Ustaad & Sehat & Muhafiz -.->|"Round-Robin + 429/503 Failover"| LLM["RotatingLLMClient (Groq -> Gemini)"]
    Graph & Orch & Ustaad & Sehat & Muhafiz -.->|"PII-Scrubbed @traceable"| LS["LangSmith (Sahulat-App)"]
```
Detailed diagram & component breakdown: [docs/architecture.md](docs/architecture.md).

## 6. Agent Responsibilities
| Agent | Role | Boundaries |
|---|---|---|
| **`SahulatOrchestrator`** | Lead Dispatch Coordinator (Karachi) | Classifies intent via `RouteDecision`, extracts entities into `session_memory`, blocks out-of-scope/injections. Never answers domain queries or books. |
| **`UstaadConcierge`** | Home Maintenance, Bills & Tutoring | Searches verified home/utility/tutoring providers and slots in SQLite. Never commits bookings without HITL confirmation. |
| **`SehatNavigator`** | Health & Clinic Coordinator | Schedules GP, Lab Test, Physiotherapy, and Dental visits. Strictly non-diagnostic—refuses prescriptions or medical diagnoses. |
| **`SahulatMuhafiz`** | Trust, Safety & Policy Officer | Answers strictly from `sahulat_policies_faq.md` via TF-IDF `lookup_policy`. Escalates unstated policies to human support (9am–9pm). |

## 7. Agent Workflow
1. User message arrives at `POST /api/chat` → `redact_pii` masks CNICs, phone numbers, emails, and API keys before entering LangGraph.
2. `SahulatOrchestrator` runs deterministic guardrail pre-screening (<1ms, 0 tokens), then routes via `RouteDecision` while updating `session_memory`.
3. The selected specialist runs with the last 6 messages (`window_messages`) and calls deterministic SQLite/FAQ `@tool` functions.
4. Any call to `create_booking_and_charge` or `cancel_booking` from an LLM is intercepted: spend limits and slot availability are verified, and a `PendingConfirmation` card is returned (`user_confirmed=False`).
5. When the user clicks **Confirm** in the UI, `POST /api/confirm` executes the SQLite write (`user_confirmed=True`) and persists updated `session_spend`.

## 8. Database Design
`sahulat/db.py` initializes `sahulat.db` from `Sahulat_Data_Pack/clean/` (or seeds synthetic fallback data if missing):
- `customers` (1,200), `services` (17), `providers` (180), `provider_availability` (3,166 slots), `bookings` (8,073+), `payments` (5,088+), `reviews` (2,274)
- `session_spend` (`session_id`, `customer_id`, `total_spent_pkr`, `area`, `language`, `updated_at`) for restart-safe cumulative spend enforcement.

## 9. API Key Configuration
1. Copy `.env.example` to `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Fill in your keys in `.env` (never commit `.env`—it is excluded in `.gitignore`):
   - `PRIMARY_PROVIDER=groq` (or `google`)
   - `GROQ_API_KEY_1`, `GROQ_API_KEY_2`, `GROQ_MODEL=openai/gpt-oss-120b`
   - `GOOGLE_API_KEY_1`, `GOOGLE_API_KEY_2`, `GEMINI_MODEL=gemini-3.6-flash`, `GEMINI_FALLBACK_MODEL=gemini-2.5-flash`
   - `SESSION_SPEND_LIMIT_PKR=15000`
3. `RotatingLLMClient` (`sahulat/llm_factory.py`) rotates keys round-robin and fails over automatically on `429 RateLimitError`, `503 ServiceUnavailable`, or quota errors.

## 10. LangSmith Setup & Verification
Recommended environment variables in `.env`:
```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_pt_...
LANGSMITH_PROJECT=Sahulat-App
```
<!-- *(Legacy `LANGCHAIN_TRACING_V2`, `LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT` are also supported and synchronized automatically by `sahulat/config.py`.)* -->

**Verification Note:** In local testing, `langsmith.Client().create_run` / `update_run` trace ingestion succeeded with an ingest-scoped API key, while `Client().list_projects()` returned `403 Forbidden` (expected when using an ingest-only key rather than a workspace-read token). To inspect live traces, ensure `LANGSMITH_PROJECT=Sahulat-App` is set in `.env`, run a chat turn, and open the **LangSmith** dashboard under project `Sahulat-App` (or click the **Open LangSmith Run** link in the UI Inspector).

## 11. Security and Guardrails
- **PII & Secret Redaction (`sahulat/guardrails.py`):** Regex scrubbers mask Pakistani CNICs (`XXXXX-XXXXXXX-X`), `+92`/`03XX` phone numbers, emails, and API key prefixes (`gsk_`, `AIza`, `lsv2_`, `sk-`) before logging (`PIIAndSecretRedactingFilter`) or entering LangGraph/LangSmith.
- **Explicit HITL Confirmation:** Zero writes to `bookings` or `payments` without `user_confirmed=True` from `/api/confirm`.
- **Persistent Session Spend Cap:** Cumulative `PKR 15,000` cap stored in SQLite `session_spend`.
- **Adversarial & Medical Boundaries:** Pre-screen rejects prompt injections, SQL injection attempts, coding/politics queries, and medical prescription/diagnosis requests.

## 12. Installation Instructions (Windows PowerShell)
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts\init_db.py --reset
uvicorn app:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in your browser.

## 13. Testing & Evaluation Instructions (Windows PowerShell)
```powershell
pytest -v
python eval_suite.py
```

## 14. Observed Verification & Evaluation Results
- **Unit & Integration Tests (`pytest -v`):** **10/10 PASSED** (`21.94s`), including restart persistence, PII/key redaction, mocked 429/503 key rotation, and FastAPI end-to-end flows.
- **10-Scenario Evaluation (`eval_suite.py` → `eval_report.json`):**
  - **Pass Rate:** **10/10 (100.0%)**
  - **Mode Breakdown:** `8 live_llm` (Groq `openai/gpt-oss-120b` with live multi-key failover verified during rate limits) + `2 guardrail` (deterministic 0-token blocks)
  - **Observed Live LLM Tokens:** `33,944` (`token_source: provider_usage`, est. `$0.00679 USD`)
  - **Average Latency:** `17,019.72 ms` across live LLM scenarios; `6.96 ms`–`216.32 ms` for deterministic guardrails.
  *(See [docs/test_cases.md](docs/test_cases.md) and [docs/sample_logs.md](docs/sample_logs.md) for full breakdowns.)*

## 15. Known Limitations
- **Simulated Payments & Auth:** Wallet, Raast, JazzCash, Easypaisa, and Cash on Service payments are simulated in SQLite; user selection uses a `customers.csv` dropdown rather than real OTP/JWT login per MVP scope.
- **Synthetic Catalog Scope:** Provider coverage is limited to synthetic Karachi areas (`Sahulat_Data_Pack/clean/`) and slots from Dec 6–12, 2026; dedicated Cardiologists are not in `services.csv` (transparently handled by offering GP Consultation).
- **Free-Tier Rate Limits:** Bursting concurrent requests can trigger Groq `429 RateLimitError`, which activates key rotation / Gemini failover / deterministic SQLite fallback and increases turn latency.

## 16. Documentation & Presentation
- [docs/project_synopsis.md](docs/project_synopsis.md) — One-page synopsis
- [docs/architecture.md](docs/architecture.md) — Architecture & data-flow diagram
- [docs/test_cases.md](docs/test_cases.md) — Documented test table
- [docs/sample_logs.md](docs/sample_logs.md) — PII-redacted execution logs
- [docs/demo_script.md](docs/demo_script.md) — 3-minute live demo script
- [docs/sahulat_presentation.pptx](docs/sahulat_presentation.pptx) - 8-slide PowerPoint deck

## 17. AI Coding Assistant Declaration (FemHack 2026)
- **LLM Services Used at Runtime:** Groq (`openai/gpt-oss-120b`) and Google Gemini (`gemini-3.6-flash` / `gemini-2.5-flash`) via LangGraph & LangSmith.
- **Development Assistance:** Code refactoring, guardrail hardening, test expansion, documentation drafting, and PowerPoint generation were assisted by an AI coding assistant. All SQLite queries, tool guardrails, LangGraph workflows, and tests were executed and verified locally against `Sahulat_Data_Pack/clean/`.
