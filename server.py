#!/usr/bin/env python3
"""Local sandbox API & Dashboard simulating Home Services n8n automation (Package A + B)."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import os
import sqlite3
from urllib.parse import urlparse

DB_PATH = Path(__file__).resolve().parent / "stl_demo.db"
PORT = int(os.environ.get("STL_DEMO_PORT", "8788"))


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS events_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                caller_name TEXT,
                phone TEXT,
                trade TEXT,
                urgency TEXT,
                consent INTEGER DEFAULT 0,
                action_taken TEXT NOT NULL,
                owner_summary TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS quotes (
                id TEXT PRIMARY KEY,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                trade TEXT NOT NULL,
                amount_usd INTEGER NOT NULL,
                status TEXT NOT NULL,
                customer_replied INTEGER NOT NULL DEFAULT 0,
                booked INTEGER NOT NULL DEFAULT 0,
                followups_sent INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        existing = conn.execute("SELECT COUNT(*) AS c FROM quotes").fetchone()["c"]
        if existing == 0:
            conn.executemany(
                "INSERT INTO quotes (id, customer_name, phone, trade, amount_usd, status, customer_replied, booked, followups_sent) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    ("Q-101", "Alicia Vance", "+14045550111", "HVAC", 1450, "open", 0, 0, 1),
                    ("Q-102", "Brian Mercer", "+14045550122", "Plumbing", 680, "open", 1, 0, 1),
                    ("Q-103", "Carla Reyes", "+14045550133", "Roofing", 4200, "booked", 1, 1, 2),
                ],
            )


def process_lead_event(payload: dict) -> dict:
    """Pure business-rule processor mirroring the n8n Package A workflow logic."""
    event_type = payload.get("event_type", "web_lead")
    caller_name = str(payload.get("name", "Homeowner")).strip() or "Homeowner"
    phone = str(payload.get("phone", "")).strip()
    trade = str(payload.get("trade", "HVAC")).strip()
    urgency = str(payload.get("urgency", "standard")).lower()
    consent = bool(payload.get("consent", False))

    if event_type == "missed_call":
        action = "twilio_sms_textback_sent"
        summary = f"Missed call from {caller_name} ({phone}) — instant SMS text-back sent + logged."
    elif event_type == "web_lead":
        if consent:
            action = "ai_callback_triggered_within_60s"
            summary = f"Consented web lead {caller_name} ({trade}) — 60s callback dispatched."
        else:
            action = "callback_blocked_no_consent"
            summary = f"Web lead {caller_name}: callback BLOCKED (consent=false); logged for email-only review."
    elif urgency == "emergency":
        action = "emergency_live_transfer_with_fallback"
        summary = f"EMERGENCY {trade} request from {caller_name} ({phone}) — routed to on-call + fallback SMS."
    else:
        action = "crm_logged_and_owner_notified"
        summary = f"Standard {trade} summary logged for {caller_name}."

    with get_conn() as conn:
        conn.execute(
            "INSERT INTO events_log (event_type, caller_name, phone, trade, urgency, consent, action_taken, owner_summary) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (event_type, caller_name, phone, trade, urgency, int(consent), action, summary),
        )

    return {"ok": True, "action_taken": action, "owner_summary": summary, "consent_verified": consent}


def run_quote_followup_sweep() -> dict:
    """Mirrors Package B n8n workflow: stops immediately if customer replied or booked."""
    sent = []
    skipped = []
    with get_conn() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM quotes").fetchall()]
        for q in rows:
            if q["status"] == "open" and not q["customer_replied"] and not q["booked"]:
                conn.execute("UPDATE quotes SET followups_sent = followups_sent + 1 WHERE id = ?", (q["id"],))
                sent.append(q["id"])
            else:
                reason = "booked" if q["booked"] else "customer_replied" if q["customer_replied"] else q["status"]
                skipped.append({"id": q["id"], "reason": reason})
    return {"followups_sent": sent, "stopped_safely": skipped}


DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>STL Sites — Home Services n8n Automation Monitor</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background:#0b1020; color:#e2e8f0; margin:0; padding:24px; }
    .wrap { max-width: 1080px; margin: 0 auto; }
    h1 { margin: 0 0 6px; font-size: 22px; }
    .sub { color: #94a3b8; font-size: 13px; margin-bottom: 18px; }
    .row { display:flex; gap:10px; flex-wrap:wrap; margin-bottom:18px; }
    button { background:#1e293b; color:#f8fafc; border:1px solid #334155; padding:8px 14px; border-radius:8px; cursor:pointer; font-weight:600; font-size:13px; }
    button:hover { border-color:#38bdf8; }
    .card { background:#121a30; border:1px solid #253356; border-radius:12px; padding:16px; margin-bottom:16px; }
    table { width:100%; border-collapse:collapse; font-size:13px; }
    th, td { text-align:left; padding:9px 8px; border-bottom:1px solid #253356; }
    th { color:#94a3b8; font-size:12px; }
    .pill { padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; background:#1e293b; }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>STL Sites — Home Services n8n Lead &amp; Quote Automation</h1>
    <div class="sub">Package A (Missed-call text-back, Consent-gated 60s callback, Emergency fallback) + Package B (Stop-on-reply quote follow-up)</div>
    <div class="row">
      <button onclick="sim('missed_call', true, 'standard')">Simulate Missed Call</button>
      <button onclick="sim('web_lead', true, 'standard')">Simulate Consented Web Lead</button>
      <button onclick="sim('web_lead', false, 'standard')">Simulate No-Consent Lead (Blocked)</button>
      <button onclick="sim('call_completed', true, 'emergency')">Simulate Emergency HVAC</button>
      <button onclick="sweep()">Run Quote Follow-Up Sweep</button>
    </div>
    <div class="card">
      <h2 style="margin:0 0 10px;font-size:15px">Lead &amp; Compliance Event Log</h2>
      <table><thead><tr><th>Type</th><th>Action Taken</th><th>Summary</th><th>Time</th></tr></thead><tbody id="ev"></tbody></table>
    </div>
    <div class="card">
      <h2 style="margin:0 0 10px;font-size:15px">Quote Follow-Up Guard (Stops on Reply/Booking)</h2>
      <table><thead><tr><th>ID</th><th>Customer</th><th>Trade</th><th>Replied?</th><th>Booked?</th><th>Follow-ups Sent</th></tr></thead><tbody id="qt"></tbody></table>
    </div>
  </div>
  <script>
    async function load() {
      const r = await fetch('/api/state'); const d = await r.json();
      document.getElementById('ev').innerHTML = d.events.map(e => `<tr><td>${e.event_type}</td><td><span class="pill">${e.action_taken}</span></td><td>${e.owner_summary}</td><td>${e.created_at}</td></tr>`).join('') || '<tr><td colspan="4">No events yet.</td></tr>';
      document.getElementById('qt').innerHTML = d.quotes.map(q => `<tr><td>${q.id}</td><td>${q.customer_name}</td><td>${q.trade} ($${q.amount_usd})</td><td>${q.customer_replied ? 'YES (Stopped)' : 'No'}</td><td>${q.booked ? 'YES (Stopped)' : 'No'}</td><td>${q.followups_sent}</td></tr>`).join('');
    }
    async function sim(event_type, consent, urgency) {
      await fetch('/api/stl/event', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ event_type, consent, urgency, name:'Jordan Taylor', phone:'+14045550199', trade:'HVAC' }) });
      load();
    }
    async function sweep() { await fetch('/api/quotes/sweep', { method:'POST' }); load(); }
    load();
  </script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            self._send(200, DASHBOARD_HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/state":
            with get_conn() as conn:
                events = [dict(r) for r in conn.execute("SELECT * FROM events_log ORDER BY id DESC LIMIT 20").fetchall()]
                quotes = [dict(r) for r in conn.execute("SELECT * FROM quotes ORDER BY id ASC").fetchall()]
            self._send(200, json.dumps({"events": events, "quotes": quotes}).encode("utf-8"), "application/json")
            return
        if path == "/api/quotes/due":
            with get_conn() as conn:
                quotes = [dict(r) for r in conn.execute("SELECT * FROM quotes WHERE status='open' AND customer_replied=0 AND booked=0").fetchall()]
            self._send(200, json.dumps({"due_quotes": quotes}).encode("utf-8"), "application/json")
            return
        self._send(404, b'{"error":"not found"}', "application/json")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
        if path == "/api/stl/event":
            res = process_lead_event(payload)
            self._send(200, json.dumps(res).encode("utf-8"), "application/json")
            return
        if path == "/api/quotes/sweep":
            res = run_quote_followup_sweep()
            self._send(200, json.dumps(res).encode("utf-8"), "application/json")
            return
        self._send(404, b'{"error":"not found"}', "application/json")

    def log_message(self, format: str, *args) -> None:
        return


if __name__ == "__main__":
    init_db()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"STL Sites Automation Monitor running on http://127.0.0.1:{PORT}")
    srv.serve_forever()
