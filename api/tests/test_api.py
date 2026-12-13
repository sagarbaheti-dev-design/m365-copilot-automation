import os

os.environ["DEMO_TODAY"] = "2027-02-15"
os.environ["DEMO_API_KEY"] = "test-key"

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store import store

KEY = {"X-API-Key": "test-key"}
ELENA = {**KEY, "X-Acting-User": "elena.ruiz@cedarbrookcpa.example"}
DANA = {**KEY, "X-Acting-User": "dana.whitfield@cedarbrookcpa.example"}


@pytest.fixture(autouse=True)
def fresh():
    store.reset()
    yield


@pytest.fixture
def c():
    return TestClient(app)


def test_health_needs_no_key(c):
    r = c.get("/health")
    assert r.status_code == 200 and r.json()["demo_date"] == "2027-02-15"


def test_key_required(c):
    assert c.get("/pm/clients").status_code == 401
    assert c.get("/pm/clients", headers={"X-API-Key": "wrong"}).status_code == 401


def test_staff_see_only_their_clients(c):
    mine = {x["id"] for x in c.get("/pm/clients", headers=ELENA).json()}
    assert mine == {"CL-1001", "CL-1003", "CL-1006"}
    everyone = c.get("/pm/clients", headers=DANA).json()
    assert len(everyone) == 8


def test_staff_blocked_from_other_clients(c):
    r = c.get("/pm/clients/CL-1005/summary", headers=ELENA)
    assert r.status_code == 403
    assert "not assigned" in r.json()["detail"]


def test_outside_user_refused(c):
    r = c.get("/pm/clients", headers={**KEY, "X-Acting-User": "someone@other.example"})
    assert r.status_code == 403


def test_match_client_by_email_variants(c):
    assert c.get("/pm/clients/lookup", params={"email": "Maria.Alvarez@mail.example"}, headers=KEY).json()["client"]["id"] == "CL-1001"
    r = c.get("/pm/clients/lookup", params={"email": "ap@bluefinmarine.example"}, headers=KEY).json()
    assert r["match_type"] == "other_email" and r["client"]["id"] == "CL-1002"
    r = c.get("/pm/clients/lookup", params={"email": "frontdesk@palmettodental.example"}, headers=KEY).json()
    assert r["match_type"] == "domain" and r["client"]["id"] == "CL-1004"
    assert c.get("/pm/clients/lookup", params={"email": "stranger@mail.example"}, headers=KEY).json()["matched"] is False


def test_classify_and_match_open_request(c):
    r = c.post("/pm/documents/classify", headers=KEY, json={
        "file_name": "Scan_W2_2026.pdf", "subject": "my tax docs", "client_id": "CL-1001", "received_on": "2027-02-15"})
    body = r.json()
    assert body["doc_type"] == "W-2" and body["tax_year"] == 2026
    assert body["suggested_file_name"] == "CL-1001_W-2_2026_20270215.pdf"
    assert body["target_folder"] == "Clients/CL-1001 Maria Alvarez/2026/W-2"
    assert body["matched_request_id"] is not None


def test_classify_unmatched_goes_to_review(c):
    body = c.post("/pm/documents/classify", headers=KEY, json={"file_name": "photo.jpg"}).json()
    assert body["doc_type"] == "Unclassified" and body["target_folder"] == "Intake/Needs review"
    assert body["suggested_file_name"].startswith("UNMATCHED_")


def test_receiving_last_document_moves_engagement_forward(c):
    open_reqs = c.get("/pm/document-requests", headers=KEY,
                      params={"engagement_id": "EN-2001", "status": "Requested"}).json()
    assert len(open_reqs) == 2
    for req in open_reqs:
        c.post(f"/pm/document-requests/{req['id']}/receive", headers=KEY, json={"file_name": "x.pdf"})
    assert c.get("/pm/engagements/EN-2001", headers=KEY).json()["status"] == "In progress"


def test_outstanding_older_than(c):
    old = c.get("/pm/document-requests", headers=KEY, params={"status": "Requested", "older_than_days": 14}).json()
    assert old and all(d["requested_on"] <= "2027-02-01" for d in old)


def test_reminder_logging_and_conflict(c):
    req = c.get("/pm/document-requests", headers=KEY, params={"status": "Received"}).json()[0]
    assert c.post(f"/pm/document-requests/{req['id']}/reminders", headers=KEY, json={}).status_code == 409
    open_req = c.get("/pm/document-requests", headers=KEY, params={"status": "Requested"}).json()[0]
    r = c.post(f"/pm/document-requests/{open_req['id']}/reminders", headers=KEY, json={"channel": "Email"})
    assert r.json()["reminder_count"] == open_req["reminder_count"] + 1


def test_create_request_sets_awaiting(c):
    r = c.post("/pm/document-requests", headers=KEY, json={
        "engagement_id": "EN-2007", "doc_type": "W-2", "description": "W-2 from employer"})
    assert r.status_code == 201
    assert c.get("/pm/engagements/EN-2007", headers=KEY).json()["status"] == "Awaiting documents"


def test_ready_to_bill_to_invoice_hourly(c):
    ready = c.get("/pm/engagements", headers=KEY, params={"status": "Ready to bill"}).json()
    assert {e["id"] for e in ready} == {"EN-2003", "EN-2006"}
    wip = c.get("/billing/engagements/EN-2003/wip", headers=KEY).json()
    assert wip["unbilled_hours"] == 6.5
    inv = c.post("/billing/invoices/draft", headers=KEY, json={"engagement_id": "EN-2003"}).json()
    assert inv["status"] == "Pending approval" and inv["total"] == wip["billable_amount"]
    assert c.post("/billing/invoices/draft", headers=KEY, json={"engagement_id": "EN-2003"}).status_code == 409
    done = c.post(f"/billing/invoices/{inv['id']}/approve", headers=KEY,
                  json={"approved_by": "dana.whitfield@cedarbrookcpa.example"}).json()
    assert done["status"] == "Sent" and done["due_date"] == "2027-03-17"
    assert c.get("/pm/engagements/EN-2003", headers=KEY).json()["status"] == "Billed"


def test_fixed_fee_invoice_and_reject_releases_time(c):
    c.patch("/pm/engagements/EN-2005", headers=KEY, json={"status": "Ready to bill"})
    inv = c.post("/billing/invoices/draft", headers=KEY, json={"engagement_id": "EN-2005"}).json()
    assert inv["total"] == 450.0
    rej = c.post(f"/billing/invoices/{inv['id']}/reject", headers=KEY,
                 json={"rejected_by": "dana.whitfield@cedarbrookcpa.example", "reason": "Wrong quarter"}).json()
    assert rej["status"] == "Void" and "Wrong quarter" in rej["notes"][0]
    assert c.get("/billing/engagements/EN-2005/wip", headers=KEY).json()["unbilled_hours"] == 2.5


def test_payments_and_balance(c):
    overdue = c.get("/billing/invoices", headers=KEY, params={"overdue_only": True}).json()
    assert {i["client_id"] for i in overdue} >= {"CL-1004", "CL-1005", "CL-1002"}
    bal = c.get("/billing/clients/CL-1004/balance", headers=KEY).json()
    assert bal["overdue_balance"] == 1200.0
    inv = [i for i in overdue if i["client_id"] == "CL-1004"][0]
    assert c.post(f"/billing/invoices/{inv['id']}/payments", headers=KEY, json={"amount": 5000}).status_code == 422
    paid = c.post(f"/billing/invoices/{inv['id']}/payments", headers=KEY, json={"amount": 1200}).json()
    assert paid["status"] == "Paid" and paid["balance"] == 0


def test_ar_aging_totals_match_open_invoices(c):
    aging = c.get("/billing/ar-aging", headers=KEY).json()
    open_total = sum(i["balance"] for i in c.get("/billing/invoices", headers=KEY, params={"status": "Sent"}).json())
    assert round(sum(b["amount"] for b in aging), 2) == round(open_total, 2)


def test_client_summary_for_copilot(c):
    s = c.get("/pm/clients/CL-1003/summary", headers=ELENA).json()
    assert len(s["outstanding_documents"]) == 3
    assert s["client"]["name"] == "James and Lena Okafor"


def test_audit_trail_records_actor(c):
    c.patch("/pm/engagements/EN-2007", headers=ELENA, json={"status": "In progress"})
    trail = c.get("/admin/audit", headers=KEY).json()
    assert trail[-1]["actor"] == "elena.ruiz@cedarbrookcpa.example"


def test_receivables_summary(c):
    s = c.get("/billing/receivables-summary", headers=KEY).json()
    assert s["overdue_count"] == 3 and s["overdue_total"] == 3060.0
    assert s["oldest_overdue"][0]["client_name"] == "Gulfview Property Partners LP"
    assert round(sum(b["amount"] for b in s["buckets"]), 2) == s["open_total"]
