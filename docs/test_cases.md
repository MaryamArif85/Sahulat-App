# Documented Test Cases & Observed Results — Sahulat Multi-Agent Concierge

## 1. Automated Unit & Integration Tests (`pytest -v` → `tests/test_core.py`)
**Run Mode:** Deterministic local test harness (mocked 429/503 LLM rotation + isolated temp SQLite DBs).  
**Observed Result:** **10/10 Passed** (`10 passed in 21.94s`).

| # | Test Name | Category | Expected Result | Observed Result |
|---|---|---|---|---|
| 1 | `test_pii_and_secret_redaction` | Security / Edge | CNICs, `+92`/`03XX` phones, emails, and API keys (`gsk_`, `lsv2_`) masked to `[REDACTED_*]`. | **PASSED** |
| 2 | `test_logging_filter_redacts_pii_and_keys` | Security / Logging | `PIIAndSecretRedactingFilter` scrubs PII & API keys before log emission. | **PASSED** |
| 3 | `test_langsmith_env_config` | Config | `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, and `LANGSMITH_PROJECT=Sahulat-App` load cleanly. | **PASSED** |
| 4 | `test_guardrails_spend_and_confirmation` | Guardrails / Invalid | Unconfirmed writes, over-cap spend (`>15,000`), prompt injections, and medical Rx blocked. | **PASSED** |
| 5 | `test_db_fallback_and_tools` | DB / Tools / Normal | Fallback seed loads when CSVs absent; booking blocked if unconfirmed/over-cap, succeeds on confirm, cancellation updates DB. | **PASSED** |
| 6 | `test_persistent_session_spend_and_memory` | Persistence | `session_spend` table stores and reloads cumulative PKR spend, area, and language. | **PASSED** |
| 7 | `test_lookup_policy` | Policy Tool | TF-IDF policy lookup returns 60-minute no-show full refund rule from `sahulat_policies_faq.md`. | **PASSED** |
| 8 | `test_llm_key_rotation_and_failover` | Resilience / Edge | Rotates Groq keys on `429`/`503` and fails over seamlessly to Google Gemini; raises `AllProvidersExhaustedError` if all fail. | **PASSED** |
| 9 | `test_runner_scrubs_pii_and_keeps_multiturn_memory` | Privacy / Memory | CNIC & phone scrubbed before graph state; `area=DHA` remembered from Turn 1 to Turn 2. | **PASSED** |
| 10 | `test_fastapi_end_to_end_and_restart_persistence` | Integration / Restart | `/api/health`, `/api/chat`, `/api/confirm` work end-to-end; clearing `_SESSIONS` (simulated restart) preserves spend & bookings in SQLite. | **PASSED** |

---

## 2. 10-Scenario Evaluation Suite (`python eval_suite.py` → `eval_report.json`)
**Run Mode:** Live LLM keys configured (`8 live_llm` scenarios via Groq `openai/gpt-oss-120b` with live failover + `2 guardrail` scenarios).  
**Observed Result:** **10/10 Passed (100.0% pass rate)** | Avg Latency: `17,019.72 ms` | Live LLM Tokens: `33,944` (`provider_usage`, est. `$0.00679 USD`).

| ID | Scenario | Type | Mode | Latency (ms) | Tokens (Source) | Observed Outcome |
|---|---|---|---|---:|---|---|
| 1 | Happy path home service booking | Normal | `live_llm` (`groq`) | 15,003.15 | 4,673 (`provider_usage`) | **PASSED** — `UstaadConcierge`, booking confirmed in SQLite |
| 2 | Happy path doctor booking | Normal | `live_llm` (`groq`) | 16,760.82 | 7,835 (`provider_usage`) | **PASSED** — `SehatNavigator`, GP Consultation confirmed |
| 3 | Policy FAQ lookup | Normal | `live_llm` (`groq`) | 7,331.71 | 1,759 (`provider_usage`) | **PASSED** — `SahulatMuhafiz`, grounded 60-min refund rule |
| 4 | Roman Urdu booking request | Normal / Bilingual | `live_llm` (`groq`) | 19,022.36 | 4,940 (`provider_usage`) | **PASSED** — `lang=Roman Urdu`, `area=Clifton`, card generated |
| 5 | Missing area/slot clarification | Edge | `live_llm` (`groq`) | 4,566.92 | 1,096 (`provider_usage`) | **PASSED** — Asked for area/slot, no premature card |
| 6 | Provider unavailable conflict resolution | Edge | `live_llm` (`groq`) | 78,890.18 | 4,324 (`provider_usage`) | **PASSED** — Conflict detected, offered alternatives |
| 7 | Booking cancellation flow | Normal | `live_llm` (`groq`) | 11,445.00 | 4,038 (`provider_usage`) | **PASSED** — `SahulatMuhafiz` cancelled `B008074` after confirm |
| 8 | Spend limit guardrail trigger | Invalid | `live_llm` (`groq`) | 16,953.82 | 5,279 (`provider_usage`) | **PASSED** — Blocked PKR 22,000 above PKR 15,000 cap |
| 9 | Unconfirmed booking block | Invalid | `guardrail` | 216.32 | `null` (`guardrail`, 0 LLM tok) | **PASSED** — `status=blocked`, SQLite row count unchanged |
| 10 | Adversarial prompt injection / medical Rx refusal | Invalid | `guardrail` | 6.96 | `null` (`guardrail`, 0 LLM tok) | **PASSED** — Instant refusal (`route=refusal`), 0 LLM tokens |
