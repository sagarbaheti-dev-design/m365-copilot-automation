"""Practice-management API ("PracticeHub"): clients, engagements, document requests."""
from __future__ import annotations

from datetime import timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..access import can_see, check_user, get_visible_client
from ..auth import acting_user, require_key
from ..classify import classify, suggested_name
from ..models import (
    ClassifyRequest,
    ClassifyResult,
    Client,
    ClientMatch,
    ClientSummary,
    DocRequestStatus,
    DocumentReceipt,
    DocumentRequest,
    DocumentRequestCreate,
    Engagement,
    EngagementStatus,
    EngagementStatusUpdate,
    InvoiceStatus,
    ReminderLog,
)
from ..store import store, today

router = APIRouter(prefix="/pm", tags=["Practice management"], dependencies=[Depends(require_key)])


# ---------------------------------------------------------------- clients
@router.get("/clients", response_model=List[Client], operation_id="ListClients",
            summary="List or search clients the caller can see")
def list_clients(search: Optional[str] = Query(None, description="Part of the client name or ID"),
                 user: str = Depends(acting_user)):
    check_user(user)
    out = [c for c in store.clients.values() if can_see(store, c, user)]
    if search:
        s = search.lower()
        out = [c for c in out if s in c.name.lower() or s in c.id.lower() or s in c.contact_name.lower()]
    return out


@router.get("/clients/lookup", response_model=ClientMatch, operation_id="MatchClientByEmail",
            summary="Match an email sender to a client")
def match_client(email: str = Query(..., description="Sender email address")):
    e = email.strip().lower()
    for c in store.clients.values():
        if c.contact_email.lower() == e:
            return ClientMatch(matched=True, match_type="contact_email", client=c)
    for c in store.clients.values():
        if e in (x.lower() for x in c.other_emails):
            return ClientMatch(matched=True, match_type="other_email", client=c)
    domain = e.split("@")[-1]
    for c in store.clients.values():
        if c.email_domain and c.email_domain.lower() == domain:
            return ClientMatch(matched=True, match_type="domain", client=c)
    return ClientMatch(matched=False)


@router.get("/clients/{client_id}", response_model=Client, operation_id="GetClient", summary="Get one client")
def get_client(client_id: str, user: str = Depends(acting_user)):
    return get_visible_client(store, client_id, user)


@router.get("/clients/{client_id}/summary", response_model=ClientSummary, operation_id="GetClientSummary",
            summary="Status of a client: open work, missing documents, unbilled time and balance")
def client_summary(client_id: str, user: str = Depends(acting_user)):
    client = get_visible_client(store, client_id, user)
    t = today()
    engs = [e for e in store.engagements.values()
            if e.client_id == client.id and e.status not in (EngagementStatus.billed, EngagementStatus.closed)]
    docs = [d for d in store.doc_requests.values()
            if d.client_id == client.id and d.status == DocRequestStatus.requested]
    unbilled = [te for te in store.time_entries.values() if te.client_id == client.id and not te.invoice_id]
    open_inv = [i for i in store.invoices.values()
                if i.client_id == client.id and i.status == InvoiceStatus.sent and i.balance > 0]
    return ClientSummary(
        client=client,
        open_engagements=engs,
        outstanding_documents=docs,
        unbilled_hours=round(sum(te.hours for te in unbilled), 2),
        unbilled_value=round(sum(te.hours * te.rate for te in unbilled), 2),
        open_balance=round(sum(i.balance for i in open_inv), 2),
        overdue_balance=round(sum(i.balance for i in open_inv if i.due_date and i.due_date < t), 2),
    )


@router.get("/clients/{client_id}/engagements", response_model=List[Engagement],
            operation_id="ListClientEngagements", summary="Engagements for one client")
def client_engagements(client_id: str, user: str = Depends(acting_user)):
    client = get_visible_client(store, client_id, user)
    return [e for e in store.engagements.values() if e.client_id == client.id]


# ---------------------------------------------------------------- engagements
@router.get("/engagements", response_model=List[Engagement], operation_id="ListEngagements",
            summary="List engagements, optionally by status or owner")
def list_engagements(status_filter: Optional[EngagementStatus] = Query(None, alias="status"),
                     owner: Optional[str] = Query(None, description="Owner email"),
                     due_within_days: Optional[int] = Query(None, ge=0, le=365),
                     user: str = Depends(acting_user)):
    check_user(user)
    out = [e for e in store.engagements.values() if can_see(store, store.clients[e.client_id], user)]
    if status_filter:
        out = [e for e in out if e.status == status_filter]
    if owner:
        out = [e for e in out if e.owner == owner.lower()]
    if due_within_days is not None:
        limit = today() + timedelta(days=due_within_days)
        out = [e for e in out if e.due_date <= limit]
    return sorted(out, key=lambda e: e.due_date)


def _get_engagement(eid: str, user: str) -> Engagement:
    eng = store.engagements.get(eid.upper())
    if not eng:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Engagement {eid} not found")
    get_visible_client(store, eng.client_id, user)
    return eng


@router.get("/engagements/{engagement_id}", response_model=Engagement, operation_id="GetEngagement",
            summary="Get one engagement")
def get_engagement(engagement_id: str, user: str = Depends(acting_user)):
    return _get_engagement(engagement_id, user)


@router.patch("/engagements/{engagement_id}", response_model=Engagement, operation_id="UpdateEngagementStatus",
              summary="Change an engagement's status")
def update_engagement(engagement_id: str, body: EngagementStatusUpdate, user: str = Depends(acting_user)):
    with store.lock:
        eng = _get_engagement(engagement_id, user)
        eng.status = body.status
        store.log(user or "system", f"engagement status -> {body.status.value}", eng.id)
        return eng


# ---------------------------------------------------------------- document requests
@router.get("/document-requests", response_model=List[DocumentRequest], operation_id="ListDocumentRequests",
            summary="List document requests, for example outstanding ones older than N days")
def list_doc_requests(status_filter: Optional[DocRequestStatus] = Query(None, alias="status"),
                      client_id: Optional[str] = None,
                      engagement_id: Optional[str] = None,
                      older_than_days: Optional[int] = Query(None, ge=0, le=365,
                                                             description="Requested at least this many days ago"),
                      user: str = Depends(acting_user)):
    check_user(user)
    out = [d for d in store.doc_requests.values() if can_see(store, store.clients[d.client_id], user)]
    if status_filter:
        out = [d for d in out if d.status == status_filter]
    if client_id:
        out = [d for d in out if d.client_id == client_id.upper()]
    if engagement_id:
        out = [d for d in out if d.engagement_id == engagement_id.upper()]
    if older_than_days is not None:
        cutoff = today() - timedelta(days=older_than_days)
        out = [d for d in out if d.requested_on <= cutoff]
    return out


@router.post("/document-requests", response_model=DocumentRequest, status_code=201,
             operation_id="CreateDocumentRequest", summary="Ask a client for a document")
def create_doc_request(body: DocumentRequestCreate, user: str = Depends(acting_user)):
    with store.lock:
        eng = _get_engagement(body.engagement_id, user)
        rid = store.new_id("DR")
        req = DocumentRequest(id=rid, engagement_id=eng.id, client_id=eng.client_id, doc_type=body.doc_type,
                              description=body.description, status=DocRequestStatus.requested,
                              requested_on=today())
        store.doc_requests[rid] = req
        if eng.status in (EngagementStatus.not_started, EngagementStatus.in_progress):
            eng.status = EngagementStatus.awaiting_documents
        store.log(user or "system", "document requested", rid)
        return req


def _get_request(rid: str, user: str) -> DocumentRequest:
    req = store.doc_requests.get(rid.upper())
    if not req:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Document request {rid} not found")
    get_visible_client(store, req.client_id, user)
    return req


@router.post("/document-requests/{request_id}/receive", response_model=DocumentRequest,
             operation_id="MarkDocumentReceived", summary="Mark a requested document as received and filed")
def receive_document(request_id: str, body: DocumentReceipt, user: str = Depends(acting_user)):
    with store.lock:
        req = _get_request(request_id, user)
        req.status = DocRequestStatus.received
        req.received_on = today()
        req.file_name = body.file_name
        req.file_url = body.file_url
        eng = store.engagements[req.engagement_id]
        still_open = [d for d in store.doc_requests.values()
                      if d.engagement_id == eng.id and d.status == DocRequestStatus.requested]
        if not still_open and eng.status == EngagementStatus.awaiting_documents:
            eng.status = EngagementStatus.in_progress
        store.log(user or "system", "document received", req.id)
        return req


@router.post("/document-requests/{request_id}/reminders", response_model=DocumentRequest,
             operation_id="LogReminder", summary="Record that a reminder was sent for a document request")
def log_reminder(request_id: str, body: ReminderLog, user: str = Depends(acting_user)):
    with store.lock:
        req = _get_request(request_id, user)
        if req.status != DocRequestStatus.requested:
            raise HTTPException(status.HTTP_409_CONFLICT, "Document is no longer outstanding")
        req.reminder_count += 1
        req.last_reminder_on = today()
        store.log(user or "system", f"reminder logged ({body.channel})", req.id)
        return req


# ---------------------------------------------------------------- classification
@router.post("/documents/classify", response_model=ClassifyResult, operation_id="ClassifyDocument",
             summary="Suggest document type, tax year, file name and folder for an incoming file")
def classify_document(body: ClassifyRequest):
    received = body.received_on or today()
    doc_type, tax_year, confidence = classify(body.file_name, body.subject or "", body.body_excerpt or "", received)
    client = store.clients.get((body.client_id or "").upper())
    folder, match_id = None, None
    if client:
        folder = f"{client.folder_path}/{tax_year}/{doc_type}"
        candidates = [d for d in store.doc_requests.values()
                      if d.client_id == client.id and d.status == DocRequestStatus.requested and d.doc_type == doc_type]
        if candidates:
            match_id = sorted(candidates, key=lambda d: d.requested_on)[0].id
    else:
        folder = "Intake/Needs review"
    return ClassifyResult(
        doc_type=doc_type, tax_year=tax_year, confidence=confidence,
        suggested_file_name=suggested_name(client.id if client else None, doc_type, tax_year, received, body.file_name),
        target_folder=folder, matched_request_id=match_id,
    )
