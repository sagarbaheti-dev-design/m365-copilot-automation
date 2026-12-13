from datetime import date

import pytest

from app.classify import classify, suggested_name

TODAY = date(2027, 2, 15)


@pytest.mark.parametrize("name,expected", [
    ("Scan_W2_2026.pdf", "W-2"),
    ("w-2 acme corp.pdf", "W-2"),
    ("Chase 1099-INT.pdf", "1099-INT"),
    ("Brokerage_Consolidated_1099_2026.pdf", "1099-B"),
    ("Schedule K-1 Riverbend Fund.pdf", "K-1"),
    ("1098 mortgage.pdf", "1098"),
    ("Q4 payroll register.xlsx", "Payroll register"),
    ("December bank statement.pdf", "Bank statement"),
    ("daycare receipts 2026.pdf", "Childcare receipts"),
    ("IMG_2231.jpg", "Unclassified"),
])
def test_rules(name, expected):
    assert classify(name, today=TODAY)[0] == expected


def test_year_from_text_or_default():
    assert classify("W2 2025.pdf", today=TODAY)[1] == 2025
    assert classify("W2.pdf", today=TODAY)[1] == 2026
    assert classify("W2 2031.pdf", today=TODAY)[1] == 2026  # future years ignored


def test_suggested_name_keeps_extension():
    assert suggested_name("CL-1004", "Payroll register", 2026, TODAY, "q4.XLSX") == "CL-1004_Payroll-register_2026_20270215.xlsx"


def test_email_text_is_only_a_weak_hint():
    # The body mentions a W-2, but the file name says 1099-INT: the file name wins.
    assert classify("Coastal Bank 1099-INT 2026.pdf", body="attached are my W-2 and interest form", today=TODAY)[0] == "1099-INT"
    doc_type, _, conf = classify("IMG_2231.jpg", body="a picture from daycare", today=TODAY)
    assert doc_type == "Childcare receipts" and conf < 0.6  # below the flow's review threshold
