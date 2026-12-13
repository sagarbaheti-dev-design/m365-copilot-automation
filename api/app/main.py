"""Cedarbrook CPA demo APIs.

Two mock line-of-business systems in one process so the demo is easy to run:
  /pm/*       practice management (clients, engagements, document requests)
  /billing/*  billing (time, work in progress, invoices, payments, aging)

All data is fictional. Run locally with:
  uvicorn app.main:app --reload
"""
from fastapi import FastAPI

from .routers import admin, billing, practice

app = FastAPI(
    title="Cedarbrook CPA demo APIs",
    version="1.0.0",
    description=(
        "Mock practice-management and billing APIs for a fictional accounting firm. "
        "Built to be stitched together with Power Automate and Copilot Studio. "
        "Send X-API-Key on every call except /health; send X-Acting-User to act as a staff member."
    ),
)
app.include_router(admin.public)
app.include_router(practice.router)
app.include_router(billing.router)
app.include_router(admin.router)
