# Sahulat Multi-Agent Concierge — One-Page Project Synopsis

**Track:** Artificial Intelligence & Data Science (FemHack 2026 — Option 4)  
**Project Name:** Sahulat Multi-Agent Concierge MVP  

---

## 1. Problem Statement
Pakistani households rely on fragmented channels—phone calls, WhatsApp messages, word-of-mouth referrals, and separate utility portals—to book electricians, plumbers, AC technicians, doctors, lab tests, and home tutors. Searching through unverified directories causes pricing ambiguity, double-booked slots, missed appointments, and language barriers for families who naturally communicate in **Roman Urdu** or **English**. Meanwhile, naive single-prompt AI chatbots hallucinate provider availability, leak sensitive customer PII (CNICs, mobile numbers), or execute actions without explicit user consent.

## 2. Target Audience
- **Primary Users:** Urban Pakistani households (e.g., Karachi localities including DHA, Clifton, Gulshan-e-Iqbal, North Nazimabad, PECHS, Saddar, FB Area) booking everyday home, health, utility bill, and tutoring services in **English** or **Roman Urdu**.
- **Operations & Support Teams:** Sahulat support coordinators monitoring booking fulfillment, policy compliance, session spend caps, and LangSmith agent traces.

## 3. Proposed Approach
We built a **deterministic-first, supervisor-routed Multi-Agent Concierge** using **LangGraph**, **FastAPI**, **SQLite**, **LangSmith**, and **dual-provider multi-key rotation (Groq + Google Gemini)**:
1. **Supervisor (`SahulatOrchestrator`):** Performs a zero-token safety pre-screen, extracts locality/service/date/slot/language entities into structured `session_memory`, and routes requests using compact structured output (`with_structured_output`).
2. **Three Domain Specialists:**
   - **`UstaadConcierge`** (Home Services, Bills & Top-ups, Education)
   - **`SehatNavigator`** (Non-diagnostic Health & Clinic Appointments)
   - **`SahulatMuhafiz`** (Policy & Support grounded strictly in `sahulat_policies_faq.md`)
3. **Deterministic SQLite Grounding:** Rather than stuffing raw CSV/JSON files into LLM prompts, all `Sahulat_Data_Pack/clean/` datasets are loaded into `sahulat.db` and accessed via lean `@tool` functions returning top-3 matching providers and verified open slots.
4. **Strict Guardrails & HITL Confirmation:** Every booking or cancellation requires clicking an interactive **Confirmation Card** (`POST /api/confirm` with `user_confirmed=True`). Cumulative session spending is persisted in SQLite (`SESSION_SPEND_LIMIT_PKR=15000`), and Pakistani CNICs, phone numbers, emails, and API keys are redacted before logging or LangSmith tracing.

## 4. Success Criteria
- **Functional Accuracy:** Reliable intent routing, bilingual (English + Roman Urdu) provider discovery, conflict resolution, and policy grounding across the **10-scenario evaluation suite**.
- **Zero Unauthorized Mutations:** `0` database writes to `bookings` or `payments` without explicit UI confirmation and spend-cap compliance.
- **Persistence & Observability:** Bookings, cancellations, and cumulative session spend survive server restarts, with full step-by-step agent/tool visibility in the frontend and LangSmith (`Sahulat-App`).
