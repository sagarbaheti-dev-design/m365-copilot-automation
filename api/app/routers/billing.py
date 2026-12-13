"""Billing API ("LedgerBill"): time entries, work in progress, invoices, payments, aging."""
from __future__ import annotations

from datetime import timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..access import can_see, check_user, get_visible_client
from ..auth import acting_user, require_key
from ..models import (
    AgingBucket,
    ApproveRequest,
    ClientBalance,
    DraftInvoiceRequest,
    EngagementStatus,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    OverdueItem,
    PaymentCreate,
    ReceivablesSummary,
    RejectRequest,
    TimeEntry,
    WipSummary,
)
from ..store import store, today

router = APIRouter(prefix="/billing", tags=["Billing"], dependencies=[Depends(require_key)])


def _wip(engagement_id: str, user: str) -> WipSummary:
    eng = store.engagements.get(engagement_id.upper())
    if not eng:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Engagement {engagement_id} not found")
    get_visible_client(store, eng.client_id, user)
    entries = [te for te in store.time_entries.values() if te.engagement_id == eng.id and not te.invoice_id]
    hours = round(sum(te.hours for te in entries), 2)
    value = round(sum(te.hours * te.rate for te in entries), 2)
    billable = eng.fixed_fee if eng.fee_type == "Fixed" and eng.fixed_fee else value
    return WipSummary(engagement_id=eng.id, client_id=eng.client_id, fee_type=eng.fee_type, unbilled_hours=hours,
                      unbilled_value=value, billable_amount=round(billable or 0, 2), entries=entries)


@router.get("/time-entries", response_model=List[TimeEntry], operation_id="ListTimeEntries",
            summary="List time entries")
def list_time(engagement_id: Optional[str] = None, unbilled_only: bool = False, user: str = Depends(acting_user)):
    check_user(user)
    out = [te for te in store.time_entries.values() if can_see(store, store.clients[te.client_id], user)]
    if engagement_id:
        out = [te for te in out if te.engagement_id == engagement_id.upper()]
    if unbilled_only:
        out = [te for te in out if not te.invoice_id]
    return out


@router.get("/engagements/{engagement_id}/wip", response_model=WipSummary, operation_id="GetEngagementWip",
            summary="Unbilled time and billable amount for an engagement")
def get_wip(engagement_id: str, user: str = Depends(acting_user)):
    return _wip(engagement_id, user)


@router.post("/invoices/draft", response_model=Invoice, status_code=201, operation_id="CreateDraftInvoice",
             summary="Build a draft invoice from an engagement's unbilled work; status becomes Pending approval")
def draft_invoice(body: DraftInvoiceRequest, user: str = Depends(acting_user)):
    with store.lock:
        wip = _wip(body.engagement_id, user)
        eng = store.engagements[wip.engagement_id]
        existing = [i for i in store.invoices.values()
                    if i.engagement_id == eng.id and i.status in (InvoiceStatus.draft, InvoiceStatus.pending_approval)]
        if existing:
            raise HTTPException(status.HTTP_409_CONFLICT, f"Draft {existing[0].id} already exists for {eng.id}")
        if wip.billable_amount <= 0:
            raise HTTPException(status.HTTP_409_CONFLICT, "Nothing to bill on this engagement")
        if eng.fee_type == "Fixed":
            lines = [InvoiceLine(description=f"{eng.engagement_type} ({eng.tax_year}) - fixed fee",
                                 quantity=1, unit_price=wip.billable_amount, amount=wip.billable_amount)]
        else:
            by_rate: dict[float, float] = {}
            for te in wip.entries:
                by_rate[te.rate] = by_rate.get(te.rate, 0) + te.hours
            lines = [InvoiceLine(description=f"{eng.engagement_type} - professional services at ${rate:.0f}/hr",
                                 quantity=round(h, 2), unit_price=rate, amount=round(h * rate, 2))
                     for rate, h in sorted(by_rate.items(), reverse=True)]
        total = round(sum(line.amount for line in lines), 2)
        iid = store.new_id("INV")
        inv = Invoice(id=iid, client_id=eng.client_id, engagement_id=eng.id, status=InvoiceStatus.pending_approval,
                      lines=lines, total=total, balance=total)
        store.invoices[iid] = inv
        for te in wip.entries:
            te.invoice_id = iid
        store.log(user or "system", "draft invoice created", iid)
        return inv


@router.get("/invoices", response_model=List[Invoice], operation_id="ListInvoices",
            summary="List invoices by status or client, or only overdue ones")
def list_invoices(status_filter: Optional[InvoiceStatus] = Query(None, alias="status"),
                  client_id: Optional[str] = None, overdue_only: bool = False, user: str = Depends(acting_user)):
    check_user(user)
    t = today()
    out = [i for i in store.invoices.values() if can_see(store, store.clients[i.client_id], user)]
    if status_filter:
        out = [i for i in out if i.status == status_filter]
    if client_id:
        out = [i for i in out if i.client_id == client_id.upper()]
    if overdue_only:
        out = [i for i in out if i.status == InvoiceStatus.sent and i.balance > 0 and i.due_date and i.due_date < t]
    return out


def _get_invoice(iid: str, user: str) -> Invoice:
    inv = store.invoices.get(iid.upper())
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Invoice {iid} not found")
    get_visible_client(store, inv.client_id, user)
    return inv


@router.get("/invoices/{invoice_id}", response_model=Invoice, operation_id="GetInvoice", summary="Get one invoice")
def get_invoice(invoice_id: str, user: str = Depends(acting_user)):
    return _get_invoice(invoice_id, user)


@router.post("/invoices/{invoice_id}/approve", response_model=Invoice, operation_id="ApproveInvoice",
             summary="Approve a pending invoice; it is issued and its engagement marked Billed")
def approve_invoice(invoice_id: str, body: ApproveRequest, user: str = Depends(acting_user)):
    with store.lock:
        inv = _get_invoice(invoice_id, user)
        if inv.status != InvoiceStatus.pending_approval:
            raise HTTPException(status.HTTP_409_CONFLICT, f"Invoice is {inv.status.value}, not Pending approval")
        t = today()
        inv.status = InvoiceStatus.sent
        inv.issue_date = t
        inv.due_date = t + timedelta(days=body.terms_days)
        inv.approved_by = body.approved_by.lower()
        if inv.engagement_id and inv.engagement_id in store.engagements:
            store.engagements[inv.engagement_id].status = EngagementStatus.billed
        store.log(body.approved_by, "invoice approved", inv.id)
        return inv


@router.post("/invoices/{invoice_id}/reject", response_model=Invoice, operation_id="RejectInvoice",
             summary="Void a pending invoice with the reviewer's reason; its time is released so it can be re-billed")
def reject_invoice(invoice_id: str, body: RejectRequest, user: str = Depends(acting_user)):
    with store.lock:
        inv = _get_invoice(invoice_id, user)
        if inv.status != InvoiceStatus.pending_approval:
            raise HTTPException(status.HTTP_409_CONFLICT, f"Invoice is {inv.status.value}, not Pending approval")
        inv.status = InvoiceStatus.void
        inv.notes.append(f"Rejected by {body.rejected_by}: {body.reason}")
        for te in store.time_entries.values():
            if te.invoice_id == inv.id:
                te.invoice_id = None
        store.log(body.rejected_by, "invoice rejected", inv.id)
        return inv


@router.post("/invoices/{invoice_id}/payments", response_model=Invoice, operation_id="RecordPayment",
             summary="Record a client payment against an invoice")
def record_payment(invoice_id: str, body: PaymentCreate, user: str = Depends(acting_user)):
    with store.lock:
        inv = _get_invoice(invoice_id, user)
        if inv.status != InvoiceStatus.sent:
            raise HTTPException(status.HTTP_409_CONFLICT, "Payments apply only to issued invoices")
        if body.amount > inv.balance + 0.005:
            raise HTTPException(422, "Payment is more than the balance")
        inv.amount_paid = round(inv.amount_paid + body.amount, 2)
        inv.balance = round(inv.total - inv.amount_paid, 2)
        if inv.balance <= 0:
            inv.status = InvoiceStatus.paid
        store.log(user or "system", f"payment {body.amount:.2f} ({body.method})", inv.id)
        return inv


@router.get("/clients/{client_id}/balance", response_model=ClientBalance, operation_id="GetClientBalance",
            summary="Open and overdue balance for a client")
def client_balance(client_id: str, user: str = Depends(acting_user)):
    client = get_visible_client(store, client_id, user)
    t = today()
    open_inv = [i for i in store.invoices.values()
                if i.client_id == client.id and i.status == InvoiceStatus.sent and i.balance > 0]
    overdue = [i for i in open_inv if i.due_date and i.due_date < t]
    return ClientBalance(
        client_id=client.id, open_invoices=len(open_inv),
        open_balance=round(sum(i.balance for i in open_inv), 2),
        overdue_balance=round(sum(i.balance for i in overdue), 2),
        oldest_overdue_days=max([(t - i.due_date).days for i in overdue], default=0),
    )


@router.get("/ar-aging", response_model=List[AgingBucket], operation_id="GetArAging",
            summary="Accounts receivable aging: current, 1-30, 31-60, 61-90 and 90+ days past due")
def ar_aging(user: str = Depends(acting_user)):
    check_user(user)
    t = today()
    buckets = {"Current": [0, 0.0], "1-30": [0, 0.0], "31-60": [0, 0.0], "61-90": [0, 0.0], "90+": [0, 0.0]}
    for inv in store.invoices.values():
        if inv.status != InvoiceStatus.sent or inv.balance <= 0:
            continue
        if not can_see(store, store.clients[inv.client_id], user):
            continue
        days = (t - inv.due_date).days if inv.due_date else 0
        key = ("Current" if days <= 0 else "1-30" if days <= 30 else "31-60" if days <= 60
               else "61-90" if days <= 90 else "90+")
        buckets[key][0] += 1
        buckets[key][1] = round(buckets[key][1] + inv.balance, 2)
    return [AgingBucket(bucket=k, invoices=v[0], amount=v[1]) for k, v in buckets.items()]


@router.get("/receivables-summary", response_model=ReceivablesSummary, operation_id="GetReceivablesSummary",
            summary="Open and overdue totals, aging buckets and the five oldest overdue invoices with client names")
def receivables_summary(user: str = Depends(acting_user)):
    buckets = ar_aging(user)
    t = today()
    overdue = [i for i in store.invoices.values()
               if i.status == InvoiceStatus.sent and i.balance > 0 and i.due_date and i.due_date < t
               and can_see(store, store.clients[i.client_id], user)]
    overdue.sort(key=lambda i: i.due_date)
    return ReceivablesSummary(
        open_total=round(sum(b.amount for b in buckets), 2),
        overdue_count=len(overdue),
        overdue_total=round(sum(i.balance for i in overdue), 2),
        buckets=buckets,
        oldest_overdue=[OverdueItem(invoice_id=i.id, client_id=i.client_id, client_name=store.clients[i.client_id].name,
                                    balance=i.balance, due_date=i.due_date, days_overdue=(t - i.due_date).days)
                        for i in overdue[:5]],
    )
