# 2-Minute Technical Viva Q&A — Sahulat Multi-Agent Concierge

### Q1. Why did you choose a Supervisor + 3 Specialists architecture instead of one big prompt?
**Answer:** Separating `SahulatOrchestrator` from `UstaadConcierge`, `SehatNavigator`, and `SahulatMuhafiz` keeps each agent's system prompt small and focused. The orchestrator uses lightweight structured output (`RouteDecision`) solely to classify intent and extract entities (`area`, `service`, `date`, `slot`, `language`). Each specialist only receives the tools relevant to its domain—for instance, `SehatNavigator` cannot access billing or policy cancellation tools, and `SahulatMuhafiz` is forced to ground answers in `lookup_policy`.

### Q2. Why load the CSV/JSON files into SQLite instead of passing them into the LLM prompt?
**Answer:** `Sahulat_Data_Pack/clean/` contains 180 providers, 3,166 availability slots, and 8,073 bookings. Putting raw CSVs in the prompt would burn thousands of tokens per request, raise latency, and risk hallucinated provider names or double-booked slots. By loading everything into `sahulat.db` on startup and exposing parameterized `@tool` queries (`search_providers`, `check_availability`), the LLM only sees the top 3 matching rows (~50 tokens).

### Q3. How do you guarantee the AI cannot book or charge money without user consent?
**Answer:** We enforce a two-layer deterministic guardrail:
1. Inside `sahulat/tools.py`, `create_booking_and_charge_impl` and `cancel_booking_impl` immediately return `"status": "blocked"` unless `user_confirmed=True`.
2. Inside `sahulat/agents.py` (`_run_llm_specialist`), even if an adversarial prompt tricks the LLM into calling `create_booking_and_charge(user_confirmed=True)`, our execution loop intercepts that tool call, checks the spend cap, and converts it into a `PendingConfirmation` UI card. Only `POST /api/confirm` (when the user clicks the button in the browser) invokes the database write with `user_confirmed=True`.

### Q4. How does your cumulative spend limit survive a server restart?
**Answer:** We store `total_spent_pkr` per `(session_id, customer_id)` in a SQLite table called `session_spend` inside `sahulat.db`. Whenever a booking is confirmed in `POST /api/confirm`, `save_session_state_db` updates SQLite, and when the FastAPI server restarts and `_get_or_create_session` runs, it reloads the persisted spend total from SQLite.

### Q5. How do you protect Pakistani PII (CNICs, phones, emails) and API keys in LangSmith and logs?
**Answer:** In `sahulat/guardrails.py`, `redact_pii` and `redact_secrets` scrub CNICs (`XXXXX-XXXXXXX-X`), `+92`/`03XX` phone numbers, emails, and API key prefixes (`gsk_`, `AIza`, `lsv2_`, `sk-`). In `sahulat/graph.py` (`run_turn`), we scrub `user_query` and conversation `messages` **before** calling `self.graph.invoke(...)` so raw sensitive messages never reach LangSmith, and we attach `PIIAndSecretRedactingFilter` to Python loggers.

### Q6. How does your multi-key LLM rotation and fallback work?
**Answer:** `RotatingLLMClient` in `sahulat/llm_factory.py` loads `GROQ_API_KEY_1/2` (`openai/gpt-oss-120b`) and `GOOGLE_API_KEY_1/2` (`gemini-3.6-flash` with `gemini-2.5-flash` fallback). A thread-safe round-robin cursor distributes requests across keys, and on `429 RateLimitError`, `503 ServiceUnavailable`, or quota errors, it rotates to the next key and automatically fails over to the secondary provider. If all live providers are exhausted or unconfigured, deterministic SQLite fallback keeps core workflows running.

### Q7. How do you keep policy answers grounded without a heavy vector database?
**Answer:** `sahulat_policies_faq.md` is only ~1.3 KB with 6 clear sections. Instead of adding embeddings/ChromaDB overhead, `lookup_policy_impl` splits the markdown by `##` headings and runs a fast deterministic TF-IDF keyword scorer (with Roman Urdu synonym expansion like `wapas` → `refund`), returning the exact official markdown snippet in under 2 ms.
