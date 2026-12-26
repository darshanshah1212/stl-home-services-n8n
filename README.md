# STL Sites — Home Services n8n Lead Response & Quote Follow-Up System

Built specifically for **STL Sites (Atlanta, USA)** covering the **n8n workflow automation, Twilio webhook orchestration, consent gating, emergency fallback routing, stop-on-reply quote follow-up, and owner reporting** pieces of **Package A (Front Desk)** and **Package B (Full System)**.

## Included Workflows (`n8n/workflows/`)

1. **`stl-package-a-front-desk-lead-router.json`**
   - **Missed Call Text-Back (`event_type = missed_call`):** Immediately generates and dispatches a Twilio SMS reply within 60 seconds and logs the lead to the CRM/Sheet + STL Sites summary webhook.
   - **Consent-Gated 60s Web-Lead Callback (`event_type = web_lead`):** Checks `consent === true` before triggering an outbound callback webhook; leads without explicit consent are safely routed to SMS/email-only audit log (zero unauthorized calls).
   - **Emergency Routing & Fallback (`urgency = emergency`):** Dispatches live-transfer payload to the on-call technician with automatic fallback alert if unanswered, plus owner SMS/email summary.
2. **`stl-package-b-quote-followup-and-scoring.json`**
   - **Stop-on-Reply / Stop-on-Booked Quote Follow-Up:** Pulls pending quotes and strictly skips any lead where `customer_replied === true` or `booked === true` before dispatching follow-ups.
   - **6/12-Month Maintenance & Weekly Call-Scoring Summary:** Evaluates call outcomes (`real_job`, `booked`, `miss_reason`) and generates a weekly owner scorecard.

## Quick Start

```bash
python3 server.py
```
Open `http://127.0.0.1:8788` to inspect incoming events, consent blocks, stop-on-reply states, and weekly owner scorecards.

Run automated tests:
```bash
python3 test_pipeline.py
```
