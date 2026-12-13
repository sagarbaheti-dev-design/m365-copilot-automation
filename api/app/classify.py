"""Deterministic document classifier used by the intake flow.

In a live tenant you could swap this for AI Builder document classification or
an Azure OpenAI prompt. Keeping it rule-based makes the demo repeatable and
keeps client files out of any model the firm has not approved.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Optional, Tuple

# Ordered: first match wins, so specific forms come before generic words.
RULES: list[Tuple[str, str, float]] = [
    (r"\bw[-_ ]?2\b", "W-2", 0.95),
    (r"1099[-_ ]?int", "1099-INT", 0.95),
    (r"1099[-_ ]?div", "1099-DIV", 0.95),
    (r"1099[-_ ]?b\b|consolidated[-_ ]?1099|brokerage", "1099-B", 0.9),
    (r"1099[-_ ]?nec", "1099-NEC", 0.95),
    (r"\bk[-_ ]?1\b|schedule[-_ ]?k1", "K-1", 0.9),
    (r"\b1098\b|mortgage[-_ ]?interest", "1098", 0.9),
    (r"payroll[-_ ]?register|payroll[-_ ]?summary", "Payroll register", 0.85),
    (r"daycare|childcare|child[-_ ]?care", "Childcare receipts", 0.8),
    (r"bank[-_ ]?statement|statement[-_ ]?\d{2}|card[-_ ]?statement|\bstmt\b", "Bank statement", 0.8),
    (r"prior[-_ ]?year[-_ ]?return|\b1040\b.*20\d\d|tax[-_ ]?return", "Prior-year return", 0.7),
    (r"receipt", "Receipts", 0.6),
    (r"invoice|\bbill\b", "Vendor invoice", 0.6),
]


def _match(text: str) -> Tuple[str, float]:
    # Underscores count as word characters in regex, so treat them as spaces.
    text = text.lower().replace("_", " ")
    for pattern, label, conf in RULES:
        if re.search(pattern, text):
            return label, conf
    return "Unclassified", 0.2


def classify(file_name: str, subject: str = "", body: str = "", today: Optional[date] = None) -> Tuple[str, int, float]:
    """Classify on the file name first. Only if that says nothing, look at the
    email subject and body, and lower the confidence: one email often carries
    several documents, so its text is a weak hint for any single file."""
    today = today or date.today()
    doc_type, confidence = _match(file_name)
    if doc_type == "Unclassified":
        hint, hint_conf = _match(f"{subject} {body}")
        if hint != "Unclassified":
            doc_type, confidence = hint, round(hint_conf * 0.5, 2)
    text = f"{file_name} {subject}"
    years = [int(y) for y in re.findall(r"20\d\d", text) if 2000 <= int(y) <= today.year]
    default_year = today.year - 1 if today.month <= 10 else today.year
    tax_year = max(years) if years else default_year
    return doc_type, tax_year, confidence


def slug(text: str) -> str:
    out = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")
    return out or "Document"


def suggested_name(client_id: Optional[str], doc_type: str, tax_year: int, received: date, original: str) -> str:
    ext = original.rsplit(".", 1)[-1].lower() if "." in original else "pdf"
    prefix = client_id or "UNMATCHED"
    return f"{prefix}_{slug(doc_type)}_{tax_year}_{received:%Y%m%d}.{ext}"
