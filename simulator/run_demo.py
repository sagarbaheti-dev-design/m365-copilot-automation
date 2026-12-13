"""Run the four Power Automate flows locally, step by step, against the demo APIs.

This mirrors the flow logic in ../flows so the whole scenario can be shown,
tested and recorded without a Microsoft 365 tenant. Microsoft 365 services are
stood in for by folders:

    output/sharepoint/   the Clients document library
    output/outbox/       emails the flows would send (Outlook)
    output/teams.md      messages the flows would post (Teams)
    output/run-log.md    a run history, like the flow's run view

Usage:
    python simulator/run_demo.py                 # in-process API, no server needed
    python simulator/run_demo.py --base-url http://127.0.0.1:8000 --api-key local-dev-key
    python simulator/run_demo.py --reject EN-2006    # partner rejects that engagement's invoice
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "output"
INBOX = HERE / "sample-inbox"

INTAKE_CHANNEL = "Intake"
BILLING_CHANNEL = "Billing"
REMINDER_AFTER_DAYS = 14
REMINDER_GAP_DAYS = 7
ESCALATE_AFTER_REMINDERS = 2
MIN_CONFIDENCE = 0.6


class Run:
    """Collects the run history and the stand-in outputs."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.teams: list[str] = []
        self.mail_count = 0

    def flow(self, name: str, trigger: str) -> None:
        self.lines.append(f"\n## {name}\n_Trigger: {trigger}_\n")
        print(f"\n=== {name} ===  (trigger: {trigger})")

    def step(self, text: str, ok: bool = True) -> None:
        mark = "OK " if ok else "!! "
        self.lines.append(f"- {'✅' if ok else '⚠️'} {text}")
        print(f"  {mark}{text}")

    def post_teams(self, where: str, text: str) -> None:
        self.teams.append(f"### {where}\n{text}\n")
        self.step(f"Teams -> {where}: {text.splitlines()[0]}")

    def send_mail(self, to: str, subject: str, body: str) -> None:
        self.mail_count += 1
        path = OUT / "outbox" / f"{self.mail_count:02d}-{to.split('@')[0]}.txt"
        path.write_text(f"To: {to}\nSubject: {subject}\n\n{body}\n")
        self.step(f"Outlook -> {to}: \"{subject}\"")

    def save(self) -> None:
        (OUT / "run-log.md").write_text("# Simulated flow run history\n" + "\n".join(self.lines) + "\n")
        (OUT / "teams.md").write_text("# Messages the flows posted to Teams\n\n" + "\n".join(self.teams))


def make_client(base_url: str | None, api_key: str):
    if base_url:
        import httpx
        return httpx.Client(base_url=base_url, headers={"X-API-Key": api_key}, timeout=20)
    sys.path.insert(0, str(HERE.parent / "api"))
    os.environ["DEMO_API_KEY"] = api_key
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app, headers={"X-API-Key": api_key})


def ok(resp):
    if resp.status_code >= 400:
        raise RuntimeError(f"{resp.request.method} {resp.request.url} -> {resp.status_code}: {resp.text}")
    return resp.json()


# ------------------------------------------------------------------ flow 1
def flow_document_intake(api, run: Run) -> None:
    run.flow("Flow 1: Client document intake", "When a new email arrives in the docs@ shared mailbox (with attachments)")
    for msg_file in sorted(INBOX.glob("*.json")):
        msg = json.loads(msg_file.read_text())
        sender = msg["from"]
        run.step(f"Email from {sender}: \"{msg['subject']}\" with {len(msg['attachments'])} attachment(s)")
        match = ok(api.get("/pm/clients/lookup", params={"email": sender}))

        if not match["matched"]:
            # Unknown sender: quarantine, alert intake, and never auto-reply (could be phishing).
            for name in msg["attachments"]:
                _file(f"Intake/Needs review/{name}", sender)
            run.step(f"No client matches {sender}; files held in Intake/Needs review, no reply sent", ok=False)
            run.post_teams(INTAKE_CHANNEL, f"Unknown sender {sender} sent {len(msg['attachments'])} file(s) "
                                           f"(\"{msg['subject']}\"). Held in Needs review. Check before opening.")
            continue

        client = match["client"]
        run.step(f"Matched {client['id']} {client['name']} by {match['match_type'].replace('_', ' ')}")
        filed, review = [], []
        touched_engagements = set()
        for name in msg["attachments"]:
            cls = ok(api.post("/pm/documents/classify", json={
                "file_name": name, "subject": msg["subject"], "body_excerpt": msg["body"][:500],
                "client_id": client["id"]}))
            if cls["doc_type"] == "Unclassified" or cls["confidence"] < MIN_CONFIDENCE:
                folder = f"{client['folder_path']}/_Needs review"
                _file(f"{folder}/{name}", sender)
                review.append(name)
                hint = f" (looks like {cls['doc_type']}, low confidence)" if cls["doc_type"] != "Unclassified" else ""
                run.step(f"{name}: not sure what this is{hint}; filed to {folder}", ok=False)
                continue
            path = _file(f"{cls['target_folder']}/{cls['suggested_file_name']}", sender)
            url = f"https://cedarbrook.sharepoint.example/sites/Clients/{path.replace(' ', '%20')}"
            line = f"{name} -> {cls['doc_type']} {cls['tax_year']}, saved as {path}"
            if cls["matched_request_id"]:
                req = ok(api.post(f"/pm/document-requests/{cls['matched_request_id']}/receive",
                                  json={"file_name": Path(path).name, "file_url": url}))
                touched_engagements.add(req["engagement_id"])
                line += f"; closed request {req['id']}"
            else:
                line += "; no open request matched (filed for reference)"
            run.step(line)
            filed.append(f"{cls['doc_type']} ({cls['tax_year']})")

        outstanding = ok(api.get("/pm/document-requests", params={"client_id": client["id"], "status": "Requested"}))
        body = [f"Hi {client['contact_name'].split()[0]},", "",
                "Thanks, we received your documents:"] + [f"  - {d}" for d in filed]
        if review:
            body += ["", "Our team will take a look at: " + ", ".join(review)]
        if outstanding:
            body += ["", "We're still waiting on:"] + [f"  - {d['description']}" for d in outstanding]
        else:
            body += ["", "That's everything we asked for. We'll be in touch if we need anything else."]
        body += ["", "Please don't email Social Security numbers or bank account numbers; use the secure portal.",
                 "", "Cedarbrook CPA Group"]
        run.send_mail(sender, "We received your documents", "\n".join(body))

        for eid in touched_engagements:
            eng = ok(api.get(f"/pm/engagements/{eid}"))
            open_left = [d for d in outstanding if d["engagement_id"] == eid]
            if not open_left:
                run.post_teams(f"Chat with {eng['owner']}",
                               f"All requested documents are in for {client['name']} ({eng['engagement_type']}). "
                               f"Status moved to {eng['status']}.")
        if review:
            run.post_teams(INTAKE_CHANNEL, f"{client['name']}: {len(review)} file(s) need a human look: {', '.join(review)}")


def _file(rel_path: str, sender: str) -> str:
    """Save a placeholder file. Like the flow, never overwrite: add -2, -3 ... on a name clash."""
    path = OUT / "sharepoint" / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 2
    while path.exists():
        path = path.with_name(f"{Path(rel_path).stem}-{n}{Path(rel_path).suffix}")
        n += 1
    path.write_text(f"Placeholder for a demo file received from {sender}.\n")
    return str(path.relative_to(OUT / "sharepoint"))


# ------------------------------------------------------------------ flow 2
def flow_missing_document_reminders(api, run: Run, today: date) -> None:
    run.flow("Flow 2: Missing document reminders", "Recurrence, weekdays at 8:00 AM")
    stale = ok(api.get("/pm/document-requests", params={"status": "Requested", "older_than_days": REMINDER_AFTER_DAYS}))
    due = [d for d in stale if not d["last_reminder_on"]
           or (today - date.fromisoformat(d["last_reminder_on"])).days >= REMINDER_GAP_DAYS]
    run.step(f"{len(stale)} request(s) open {REMINDER_AFTER_DAYS}+ days; {len(due)} due a reminder today")
    by_client = defaultdict(list)
    for d in due:
        by_client[d["client_id"]].append(d)
    received = ok(api.get("/pm/document-requests", params={"status": "Received"}))
    recently_active = {d["client_id"] for d in received
                       if d["received_on"] and (today - date.fromisoformat(d["received_on"])).days <= 2}
    for cid, docs in by_client.items():
        client = ok(api.get(f"/pm/clients/{cid}"))
        if cid in recently_active:
            run.step(f"Skipped {client['name']}: they sent documents in the last 2 days")
            continue
        if any(d["reminder_count"] >= ESCALATE_AFTER_REMINDERS for d in docs):
            run.post_teams(f"Chat with {client['assigned_staff']}",
                           f"{client['name']} has had {ESCALATE_AFTER_REMINDERS}+ reminders for "
                           f"{len(docs)} document(s). A phone call may work better than another email.")
        body = [f"Hi {client['contact_name'].split()[0]},", "",
                "A friendly reminder that we're still waiting on:"]
        body += [f"  - {d['description']}" for d in docs]
        body += ["", "You can reply to this email with the files attached.", "", "Cedarbrook CPA Group"]
        run.send_mail(client["contact_email"], "Reminder: documents we still need", "\n".join(body))
        for d in docs:
            ok(api.post(f"/pm/document-requests/{d['id']}/reminders", json={"channel": "Email"}))
        run.step(f"Logged {len(docs)} reminder(s) for {cid}")


# ------------------------------------------------------------------ flow 3
def flow_ready_to_bill(api, run: Run, reject: set[str]) -> None:
    run.flow("Flow 3: Ready to bill -> partner approval -> invoice", "Recurrence, every hour (or PracticeHub webhook)")
    ready = ok(api.get("/pm/engagements", params={"status": "Ready to bill"}))
    run.step(f"{len(ready)} engagement(s) are Ready to bill")
    for eng in ready:
        wip = ok(api.get(f"/billing/engagements/{eng['id']}/wip"))
        inv = ok(api.post("/billing/invoices/draft", json={"engagement_id": eng["id"]}))
        client = ok(api.get(f"/pm/clients/{eng['client_id']}"))
        run.step(f"{eng['id']} {client['name']}: draft {inv['id']} for ${inv['total']:,.2f} "
                 f"({wip['unbilled_hours']} h, {eng['fee_type'].lower()} fee)")
        partner = client["partner"]
        run.step(f"Teams approval -> {partner}: Approve / Reject {inv['id']}")
        if eng["id"] in reject:
            reason = "Hold until the client signs the extension letter"
            ok(api.post(f"/billing/invoices/{inv['id']}/reject", json={"rejected_by": partner, "reason": reason}))
            run.post_teams(f"Chat with {eng['owner']}", f"{inv['id']} for {client['name']} was rejected: {reason}. "
                                                        "Time is back in work in progress.")
            continue
        sent = ok(api.post(f"/billing/invoices/{inv['id']}/approve", json={"approved_by": partner, "terms_days": 30}))
        lines = "\n".join(f"  {ln['description']}: {ln['quantity']} x ${ln['unit_price']:,.2f} = ${ln['amount']:,.2f}"
                          for ln in sent["lines"])
        run.send_mail(client["contact_email"], f"Invoice {sent['id']} from Cedarbrook CPA Group",
                      f"Hi {client['contact_name'].split()[0]},\n\nYour invoice is attached.\n\n{lines}\n\n"
                      f"Total: ${sent['total']:,.2f}, due {sent['due_date']}.\n\nCedarbrook CPA Group")
        run.step(f"{sent['id']} approved and sent; engagement {eng['id']} marked Billed")


# ------------------------------------------------------------------ flow 4
def flow_overdue_digest(api, run: Run) -> None:
    run.flow("Flow 4: Weekly receivables digest", "Recurrence, Mondays at 7:30 AM")
    summary = ok(api.get("/billing/receivables-summary"))
    rows = "\n".join(f"| {b['bucket']} | {b['invoices']} | ${b['amount']:,.2f} |" for b in summary["buckets"])
    top = "\n".join(f"- {o['client_name']}: {o['invoice_id']} ${o['balance']:,.2f}, {o['days_overdue']} days overdue"
                    for o in summary["oldest_overdue"])
    run.post_teams(BILLING_CHANNEL, f"Receivables this week: {summary['overdue_count']} overdue invoice(s), "
                                    f"${summary['overdue_total']:,.2f} past due of ${summary['open_total']:,.2f} open.\n\n"
                                    f"| Aging | Invoices | Amount |\n|---|---|---|\n{rows}\n\nOldest overdue:\n{top}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", help="Use a running API instead of the in-process one")
    ap.add_argument("--api-key", default=os.getenv("DEMO_API_KEY", "local-dev-key"))
    ap.add_argument("--reject", nargs="*", default=[], help="Engagement IDs whose invoice the partner rejects")
    args = ap.parse_args()

    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "outbox").mkdir(parents=True)
    api = make_client(args.base_url, args.api_key)
    ok(api.post("/admin/reset"))
    today = date.fromisoformat(ok(api.get("/health"))["demo_date"])

    run = Run()
    flow_document_intake(api, run)
    flow_missing_document_reminders(api, run, today)
    flow_ready_to_bill(api, run, set(x.upper() for x in args.reject))
    flow_overdue_digest(api, run)

    audit = ok(api.get("/admin/audit"))
    run.lines.append(f"\n## Audit trail\n{len(audit)} write(s) recorded by the APIs.")
    run.save()
    print(f"\nDone. {run.mail_count} email(s) in output/outbox, {len(run.teams)} Teams message(s), "
          f"{len(audit)} audited write(s). See simulator/output/run-log.md")


if __name__ == "__main__":
    main()
