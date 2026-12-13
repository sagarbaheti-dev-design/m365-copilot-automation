"""Pydantic models for the Cedarbrook demo APIs.

Everything here is fictional demo data. The shapes mirror what a small
accounting firm's practice-management and billing systems usually expose.
"""
from __future__ import annotations

from datetime import date
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------- practice


class EngagementStatus(str, Enum):
    not_started = "Not started"
    awaiting_documents = "Awaiting documents"
    in_progress = "In progress"
    in_review = "In review"
    ready_to_bill = "Ready to bill"
    billed = "Billed"
    closed = "Closed"


class DocRequestStatus(str, Enum):
    requested = "Requested"
    received = "Received"
    waived = "Waived"


class Client(BaseModel):
    id: str = Field(..., examples=["CL-1001"])
    name: str
    client_type: str = Field(..., description="Individual or Business")
    contact_name: str
    contact_email: str
    other_emails: List[str] = []
    email_domain: Optional[str] = Field(None, description="Business clients: mail from this domain matches the client")
    assigned_staff: str = Field(..., description="Staff email of the accountant who owns the client")
    partner: str
    status: str = "Active"
    folder_path: str = Field(..., description="SharePoint folder for the client, relative to the Clients library")


class Engagement(BaseModel):
    id: str
    client_id: str
    engagement_type: str
    tax_year: int
    status: EngagementStatus
    owner: str
    due_date: date
    fee_type: str = Field(..., description="Fixed or Hourly")
    fixed_fee: Optional[float] = None
    budget_hours: float


class EngagementStatusUpdate(BaseModel):
    status: EngagementStatus
    note: Optional[str] = None


class DocumentRequest(BaseModel):
    id: str
    engagement_id: str
    client_id: str
    doc_type: str
    description: str
    status: DocRequestStatus
    requested_on: date
    received_on: Optional[date] = None
    file_name: Optional[str] = None
    file_url: Optional[str] = None
    reminder_count: int = 0
    last_reminder_on: Optional[date] = None


class DocumentRequestCreate(BaseModel):
    engagement_id: str
    doc_type: str
    description: str


class DocumentReceipt(BaseModel):
    file_name: str
    file_url: Optional[str] = Field(None, description="Link to the filed document in SharePoint")


class ReminderLog(BaseModel):
    channel: str = Field("Email", description="Email or Phone")
    note: Optional[str] = None


class ClientMatch(BaseModel):
    matched: bool
    match_type: Optional[str] = Field(None, description="contact_email, other_email or domain")
    client: Optional[Client] = None


class ClassifyRequest(BaseModel):
    file_name: str
    subject: Optional[str] = ""
    body_excerpt: Optional[str] = ""
    client_id: Optional[str] = None
    received_on: Optional[date] = None


class ClassifyResult(BaseModel):
    doc_type: str
    tax_year: int
    confidence: float
    suggested_file_name: str
    target_folder: Optional[str] = None
    matched_request_id: Optional[str] = Field(None, description="Open document request this file most likely satisfies")


class ClientSummary(BaseModel):
    client: Client
    open_engagements: List[Engagement]
    outstanding_documents: List[DocumentRequest]
    unbilled_hours: float
    unbilled_value: float
    open_balance: float
    overdue_balance: float


# ---------------------------------------------------------------- billing


class InvoiceStatus(str, Enum):
    draft = "Draft"
    pending_approval = "Pending approval"
    sent = "Sent"
    paid = "Paid"
    void = "Void"


class TimeEntry(BaseModel):
    id: str
    engagement_id: str
    client_id: str
    staff: str
    work_date: date
    hours: float
    rate: float
    description: str
    invoice_id: Optional[str] = None


class InvoiceLine(BaseModel):
    description: str
    quantity: float
    unit_price: float
    amount: float


class Invoice(BaseModel):
    id: str
    client_id: str
    engagement_id: Optional[str]
    status: InvoiceStatus
    issue_date: Optional[date] = None
    due_date: Optional[date] = None
    lines: List[InvoiceLine]
    total: float
    amount_paid: float = 0.0
    balance: float
    approved_by: Optional[str] = None
    notes: List[str] = []


class DraftInvoiceRequest(BaseModel):
    engagement_id: str


class ApproveRequest(BaseModel):
    approved_by: str
    terms_days: int = Field(30, ge=0, le=120)


class RejectRequest(BaseModel):
    rejected_by: str
    reason: str


class PaymentCreate(BaseModel):
    amount: float = Field(..., gt=0)
    method: str = Field("ACH", description="ACH, Check or Card")


class WipSummary(BaseModel):
    engagement_id: str
    client_id: str
    fee_type: str
    unbilled_hours: float
    unbilled_value: float
    billable_amount: float = Field(..., description="Fixed fee, or hours x rate for hourly work")
    entries: List[TimeEntry]


class ClientBalance(BaseModel):
    client_id: str
    open_invoices: int
    open_balance: float
    overdue_balance: float
    oldest_overdue_days: int


class AgingBucket(BaseModel):
    bucket: str
    invoices: int
    amount: float


class OverdueItem(BaseModel):
    invoice_id: str
    client_id: str
    client_name: str
    balance: float
    due_date: date
    days_overdue: int


class ReceivablesSummary(BaseModel):
    open_total: float
    overdue_count: int
    overdue_total: float
    buckets: List[AgingBucket]
    oldest_overdue: List[OverdueItem] = Field(..., description="Up to 5, oldest first")


class AuditEvent(BaseModel):
    at: str
    actor: str
    action: str
    target: str
