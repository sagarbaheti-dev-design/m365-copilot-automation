"""In-memory demo store with seed data.

All people, firms and amounts are fictional. Email addresses use the reserved
``.example`` top-level domain so nothing here can reach a real mailbox.

Dates are seeded relative to "today" so reminders and overdue invoices always
look realistic. Set DEMO_TODAY=YYYY-MM-DD to pin the date (tests do this).
"""
from __future__ import annotations

import os
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List

from .models import (
    AuditEvent,
    Client,
    DocRequestStatus,
    DocumentRequest,
    Engagement,
    EngagementStatus,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    TimeEntry,
)

# Point staff emails at your test tenant, e.g. DEMO_FIRM_DOMAIN=yourtenant.onmicrosoft.com,
# then create users dana.whitfield@, marcus.lee@, elena.ruiz@ and tom.becker@ there.
FIRM_DOMAIN = os.getenv("DEMO_FIRM_DOMAIN", "cedarbrookcpa.example").lower()

STAFF = {
    "dana": f"dana.whitfield@{FIRM_DOMAIN}",   # Managing partner
    "marcus": f"marcus.lee@{FIRM_DOMAIN}",     # Senior accountant
    "elena": f"elena.ruiz@{FIRM_DOMAIN}",      # Staff accountant
    "tom": f"tom.becker@{FIRM_DOMAIN}",        # Billing and admin
}

RATES = {STAFF["dana"]: 225.0, STAFF["marcus"]: 160.0, STAFF["elena"]: 115.0, STAFF["tom"]: 85.0}


def today() -> date:
    pinned = os.getenv("DEMO_TODAY")
    return date.fromisoformat(pinned) if pinned else date.today()


class Store:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.reset()

    # ------------------------------------------------------------ seeding
    def reset(self) -> None:
        with self.lock:
            t = today()
            tax_year = t.year - 1 if t.month <= 10 else t.year
            self.clients: Dict[str, Client] = {}
            self.engagements: Dict[str, Engagement] = {}
            self.doc_requests: Dict[str, DocumentRequest] = {}
            self.time_entries: Dict[str, TimeEntry] = {}
            self.invoices: Dict[str, Invoice] = {}
            self.audit: List[AuditEvent] = []
            self._counters = {"DR": 0, "TE": 0, "INV": 0}
            self._seed_clients()
            self._seed_engagements(t, tax_year)
            self._seed_doc_requests(t)
            self._seed_time(t)
            self._seed_invoices(t)

    def _seed_clients(self) -> None:
        rows = [
            ("CL-1001", "Maria Alvarez", "Individual", "Maria Alvarez", "maria.alvarez@mail.example", [], None, "elena"),
            ("CL-1002", "Bluefin Marine Supply LLC", "Business", "Greg Hollis", "greg@bluefinmarine.example", ["ap@bluefinmarine.example"], "bluefinmarine.example", "marcus"),
            ("CL-1003", "James and Lena Okafor", "Individual", "Lena Okafor", "lena.okafor@mail.example", ["james.okafor@mail.example"], None, "elena"),
            ("CL-1004", "Palmetto Dental Studio PA", "Business", "Dr. Ana Pereira", "office@palmettodental.example", [], "palmettodental.example", "marcus"),
            ("CL-1005", "Gulfview Property Partners LP", "Business", "Sam Whitaker", "sam@gulfviewpp.example", ["accounting@gulfviewpp.example"], "gulfviewpp.example", "dana"),
            ("CL-1006", "Kevin Tran", "Individual", "Kevin Tran", "kevin.tran@mail.example", [], None, "elena"),
            ("CL-1007", "Harbor Street Bakery Inc", "Business", "Rosa Delgado", "rosa@harborstreetbakery.example", [], "harborstreetbakery.example", "marcus"),
            ("CL-1008", "Nina Patel", "Individual", "Nina Patel", "nina.patel@mail.example", [], None, "dana"),
        ]
        overrides = _client_email_overrides()
        for cid, name, ctype, contact, email, others, domain, staff in rows:
            email = overrides.get(cid, email)
            folder = f"Clients/{cid} {name}"
            self.clients[cid] = Client(
                id=cid, name=name, client_type=ctype, contact_name=contact, contact_email=email,
                other_emails=others, email_domain=domain, assigned_staff=STAFF[staff],
                partner=STAFF["dana"], folder_path=folder,
            )

    def _seed_engagements(self, t: date, ty: int) -> None:
        S = EngagementStatus
        rows = [
            # id, client, type, status, owner, due offset days, fee type, fixed fee, budget
            ("EN-2001", "CL-1001", "Individual tax return (1040)", S.awaiting_documents, "elena", 34, "Fixed", 650.0, 5),
            ("EN-2002", "CL-1002", "S-corp tax return (1120-S)", S.in_progress, "marcus", 20, "Hourly", None, 18),
            ("EN-2003", "CL-1002", "Monthly bookkeeping", S.ready_to_bill, "marcus", 5, "Hourly", None, 10),
            ("EN-2004", "CL-1003", "Individual tax return (1040)", S.awaiting_documents, "elena", 34, "Fixed", 900.0, 7),
            ("EN-2005", "CL-1004", "Payroll tax filings (941)", S.in_review, "marcus", 9, "Fixed", 450.0, 4),
            ("EN-2006", "CL-1005", "Partnership tax return (1065)", S.ready_to_bill, "dana", 12, "Hourly", None, 22),
            ("EN-2007", "CL-1006", "Individual tax return (1040)", S.not_started, "elena", 60, "Fixed", 500.0, 4),
            ("EN-2008", "CL-1007", "Monthly bookkeeping", S.in_progress, "marcus", 15, "Hourly", None, 12),
            ("EN-2009", "CL-1008", "Individual tax return (1040)", S.awaiting_documents, "dana", 34, "Fixed", 1200.0, 8),
            ("EN-2010", "CL-1004", "Year-end financial review", S.billed, "dana", -20, "Fixed", 2400.0, 16),
        ]
        for eid, cid, etype, status, owner, due, fee_type, fixed, budget in rows:
            self.engagements[eid] = Engagement(
                id=eid, client_id=cid, engagement_type=etype, tax_year=ty, status=status,
                owner=STAFF[owner], due_date=t + timedelta(days=due), fee_type=fee_type,
                fixed_fee=fixed, budget_hours=budget,
            )

    def _seed_doc_requests(self, t: date) -> None:
        R, X = DocRequestStatus.requested, DocRequestStatus.received
        rows = [
            # engagement, doc type, description, status, requested days ago, reminders
            ("EN-2001", "W-2", "W-2 from current employer", R, 21, 1),
            ("EN-2001", "1099-INT", "Bank interest statement", R, 21, 1),
            ("EN-2001", "1098", "Mortgage interest statement", X, 21, 0),
            ("EN-2004", "W-2", "W-2 for James", X, 18, 0),
            ("EN-2004", "W-2", "W-2 for Lena", R, 18, 0),
            ("EN-2004", "1099-B", "Brokerage consolidated 1099", R, 18, 0),
            ("EN-2004", "Childcare receipts", "Daycare provider receipts and tax ID", R, 18, 0),
            ("EN-2002", "Bank statement", "December business bank statement", R, 9, 0),
            ("EN-2002", "Payroll register", "Year-end payroll register", X, 9, 0),
            ("EN-2008", "Bank statement", "Last month's bank and card statements", R, 4, 0),
            ("EN-2009", "K-1", "K-1 from investment partnership", R, 30, 2),
            ("EN-2009", "1099-B", "Brokerage consolidated 1099", R, 30, 2),
            ("EN-2009", "Prior-year return", "Prior-year federal return (new client)", X, 30, 0),
        ]
        for eid, dtype, desc, status, ago, reminders in rows:
            eng = self.engagements[eid]
            rid = self._next("DR")
            received = t - timedelta(days=max(ago - 5, 1)) if status == X else None
            self.doc_requests[rid] = DocumentRequest(
                id=rid, engagement_id=eid, client_id=eng.client_id, doc_type=dtype, description=desc,
                status=status, requested_on=t - timedelta(days=ago), received_on=received,
                file_name=f"{eng.client_id}_{_slug(dtype)}_{eng.tax_year}.pdf" if status == X else None,
                reminder_count=reminders,
                last_reminder_on=(t - timedelta(days=7)) if reminders else None,
            )

    def _seed_time(self, t: date) -> None:
        rows = [
            ("EN-2002", "marcus", 9, 3.5, "Reconcile fixed assets and depreciation"),
            ("EN-2002", "elena", 8, 4.0, "Trial balance review and adjusting entries"),
            ("EN-2003", "marcus", 12, 2.0, "Bank and card reconciliations"),
            ("EN-2003", "elena", 11, 3.5, "Categorize transactions and vendor bills"),
            ("EN-2003", "tom", 10, 1.0, "Client portal upload and statement requests"),
            ("EN-2005", "marcus", 6, 2.5, "Prepare 941 and state unemployment filings"),
            ("EN-2006", "dana", 15, 4.0, "Partnership allocations and K-1 review"),
            ("EN-2006", "marcus", 14, 6.5, "Rental property schedules and depreciation"),
            ("EN-2006", "elena", 13, 5.0, "Workpapers for capital accounts"),
            ("EN-2008", "elena", 3, 2.5, "Categorize transactions"),
        ]
        for eid, who, ago, hours, desc in rows:
            eng = self.engagements[eid]
            tid = self._next("TE")
            staff = STAFF[who]
            self.time_entries[tid] = TimeEntry(
                id=tid, engagement_id=eid, client_id=eng.client_id, staff=staff,
                work_date=t - timedelta(days=ago), hours=hours, rate=RATES[staff], description=desc,
            )

    def _seed_invoices(self, t: date) -> None:
        rows = [
            # client, engagement, description, amount, issued days ago, paid, status
            ("CL-1004", "EN-2010", "Year-end financial review", 2400.0, 50, 1200.0, InvoiceStatus.sent),
            ("CL-1002", None, "Bookkeeping - prior month", 1185.0, 41, 0.0, InvoiceStatus.sent),
            ("CL-1007", None, "Bookkeeping - prior month", 960.0, 20, 0.0, InvoiceStatus.sent),
            ("CL-1005", None, "Quarterly estimates planning", 675.0, 75, 0.0, InvoiceStatus.sent),
            ("CL-1001", None, "Prior-year amended return", 350.0, 60, 350.0, InvoiceStatus.paid),
            ("CL-1008", None, "New-client onboarding consult", 300.0, 10, 0.0, InvoiceStatus.sent),
        ]
        for cid, eid, desc, amount, ago, paid, status in rows:
            iid = self._next("INV")
            issue = t - timedelta(days=ago)
            self.invoices[iid] = Invoice(
                id=iid, client_id=cid, engagement_id=eid, status=status, issue_date=issue,
                due_date=issue + timedelta(days=30),
                lines=[InvoiceLine(description=desc, quantity=1, unit_price=amount, amount=amount)],
                total=amount, amount_paid=paid, balance=round(amount - paid, 2),
                approved_by=STAFF["dana"],
            )

    # ------------------------------------------------------------ helpers
    def _next(self, prefix: str) -> str:
        self._counters[prefix] += 1
        start = {"DR": 3000, "TE": 4000, "INV": 5000}[prefix]
        return f"{prefix}-{start + self._counters[prefix]}"

    def new_id(self, prefix: str) -> str:
        with self.lock:
            return self._next(prefix)

    def log(self, actor: str, action: str, target: str) -> None:
        self.audit.append(
            AuditEvent(at=datetime.now(timezone.utc).isoformat(timespec="seconds"), actor=actor or "unknown",
                       action=action, target=target)
        )


def _client_email_overrides() -> Dict[str, str]:
    """DEMO_CLIENT_EMAILS="CL-1001=you@example.com,CL-1003=other@example.com" lets you send
    test intake emails from mailboxes you own."""
    out: Dict[str, str] = {}
    for pair in filter(None, (p.strip() for p in os.getenv("DEMO_CLIENT_EMAILS", "").split(","))):
        if "=" in pair:
            cid, addr = pair.split("=", 1)
            out[cid.strip().upper()] = addr.strip().lower()
    return out


def _slug(text: str) -> str:
    out = "".join(c if c.isalnum() else "-" for c in text).strip("-")
    while "--" in out:
        out = out.replace("--", "-")
    return out


store = Store()
