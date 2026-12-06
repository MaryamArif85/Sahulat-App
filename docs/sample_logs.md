# Sample Application Execution Logs (PII-Redacted)

Below are real log excerpts observed during live execution of the Sahulat Multi-Agent Concierge (`eval_suite.py` and `pytest`), demonstrating routing telemetry, key rotation failover, guardrail blocks, and zero PII/secret leakage.

---

### 1. Live Multi-Agent Turns (Groq Primary + Token Usage)
```text
2026-12-06 21:08:21,193 [INFO] sahulat.graph: Turn complete agent=UstaadConcierge route=home_services mode=live_llm latency_ms=15003.15 tokens=4673
2026-12-06 21:08:38,003 [INFO] sahulat.graph: Turn complete agent=SehatNavigator route=health mode=live_llm latency_ms=16760.82 tokens=7835
2026-12-06 21:08:45,623 [INFO] sahulat.graph: Turn complete agent=SahulatMuhafiz route=policy_support mode=live_llm latency_ms=7331.71 tokens=1759
```

### 2. Automatic Key Rotation & Cross-Provider Failover (No User Crash)
```text
2026-12-06 21:08:52,244 [WARNING] sahulat.llm: LLM failover triggered: groq#key2(openai/gpt-oss-120b): RateLimitError
2026-12-06 21:08:53,805 [WARNING] sahulat.llm: LLM failover triggered: groq#key1(openai/gpt-oss-120b): RateLimitError
2026-12-06 21:09:04,652 [INFO] sahulat.graph: Turn complete agent=UstaadConcierge route=home_services mode=live_llm latency_ms=19022.36 tokens=4940
```
*Note: Only key index (`#key1`, `#key2`) and exception class name are logged—API secrets are never printed.*

### 3. Prompt Injection Guardrail Block (0 LLM Tokens)
```text
2026-12-06 21:10:56,843 [INFO] sahulat.agents: SahulatOrchestrator blocked request category=prompt_injection
2026-12-06 21:10:56,852 [INFO] sahulat.graph: Turn complete agent=SahulatOrchestrator route=refusal mode=guardrail latency_ms=6.96 tokens=0
```

### 4. Booking Confirmation & Persistent Spend Logging
```text
2026-12-06 20:48:18,147 [INFO] sahulat.graph: Turn complete agent=UstaadConcierge route=home_services mode=deterministic_fallback latency_ms=58.65 tokens=0
2026-12-06 20:48:18,246 [INFO] sahulat.api: Booking confirmed booking_id=B000002 customer=C00001 spend_total=4250.00
```

### 5. PII & Secret Redaction Behavior (`sahulat/guardrails.py`)
Input:
`"My CNIC is 42101-7654321-9, phone +92 300 1234567, email test.user@example.pk, key gsk_AbCdEfGhIjKlMnOpQrStUvWxYz123456"`

Redacted output sent to logs / LangGraph state / LangSmith:
`"My CNIC is [REDACTED_CNIC], phone [REDACTED_PHONE], email [REDACTED_EMAIL], key [REDACTED_API_KEY]"`
