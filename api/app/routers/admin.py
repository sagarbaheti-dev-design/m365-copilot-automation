"""Demo housekeeping: health check, reset, audit trail."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends

from ..auth import require_key
from ..models import AuditEvent
from ..store import store, today

public = APIRouter(tags=["Admin"])
router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_key)])


@public.get("/health", operation_id="Health", summary="Liveness check (no key needed)")
def health():
    return {"status": "ok", "demo_date": today().isoformat()}


@router.post("/reset", operation_id="ResetDemoData", summary="Restore the seed data")
def reset():
    store.reset()
    return {"status": "reset", "clients": len(store.clients)}


@router.get("/audit", response_model=List[AuditEvent], operation_id="GetAuditTrail",
            summary="Every write the APIs have accepted since the last reset")
def audit():
    return store.audit
