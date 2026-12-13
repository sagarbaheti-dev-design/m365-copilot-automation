"""API key check and acting-user header.

Power Automate custom connectors and Copilot Studio actions send the key in the
X-API-Key header; the key lives in the connector *connection*, never in a flow.

X-Acting-User carries the signed-in staff member's UPN so the API can scope
results and write an audit trail. In this demo it is trusted as sent. In
production, switch the connector to Microsoft Entra ID (OAuth 2.0) so the
identity comes from a validated token instead of a header (see docs/security.md).
"""
from __future__ import annotations

import os
import secrets
from typing import Optional

from fastapi import Header, HTTPException, status


def api_key() -> str:
    return os.getenv("DEMO_API_KEY", "local-dev-key")


def require_key(x_api_key: Optional[str] = Header(None, alias="X-API-Key")) -> None:
    if not x_api_key or not secrets.compare_digest(x_api_key, api_key()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or invalid X-API-Key")


def acting_user(x_acting_user: Optional[str] = Header(None, alias="X-Acting-User")) -> str:
    return (x_acting_user or "").strip().lower()
