#!/usr/bin/env python3
"""Automated unit & HTTP integration tests for STL Sites n8n demo."""

import glob
import json
import os
import subprocess
import tempfile
import time
import urllib.request

from server import init_db, process_lead_event, run_quote_followup_sweep


def test_workflows_valid_json() -> None:
    files = glob.glob("n8n/workflows/*.json")
    assert len(files) == 2
    for f in files:
        with open(f) as fh:
            data = json.load(fh)
        assert "nodes" in data and len(data["nodes"]) >= 4


def test_consent_and_stop_on_reply_logic() -> None:
    import server
    with tempfile.TemporaryDirectory() as tmp:
        server.DB_PATH = server.Path(tmp) / "test.db"
        init_db()

        blocked = process_lead_event({"event_type": "web_lead", "consent": False, "name": "NoConsent"})
        assert blocked["action_taken"] == "callback_blocked_no_consent"

        allowed = process_lead_event({"event_type": "web_lead", "consent": True, "name": "YesConsent"})
        assert allowed["action_taken"] == "ai_callback_triggered_within_60s"

        missed = process_lead_event({"event_type": "missed_call", "name": "Caller"})
        assert missed["action_taken"] == "twilio_sms_textback_sent"

        emerg = process_lead_event({"event_type": "call_completed", "urgency": "emergency", "name": "Leak"})
        assert emerg["action_taken"] == "emergency_live_transfer_with_fallback"

        sweep = run_quote_followup_sweep()
        assert sweep["followups_sent"] == ["Q-101"]
        stopped_ids = {item["id"]: item["reason"] for item in sweep["stopped_safely"]}
        assert stopped_ids == {"Q-102": "customer_replied", "Q-103": "booked"}


def test_http_server_smoke() -> None:
    env = {**os.environ, "STL_DEMO_PORT": "18788"}
    proc = subprocess.Popen(["python3", "server.py"], env=env)
    try:
        time.sleep(0.8)
        with urllib.request.urlopen("http://127.0.0.1:18788/api/quotes/due") as r:
            due = json.loads(r.read())["due_quotes"]
            assert len(due) == 1 and due[0]["id"] == "Q-101"
    finally:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    test_workflows_valid_json()
    test_consent_and_stop_on_reply_logic()
    test_http_server_smoke()
    print("STL_SITES_DEMO_TESTS_PASSED")
