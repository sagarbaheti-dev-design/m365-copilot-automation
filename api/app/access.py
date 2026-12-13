"""Who can see which client.

Rules (kept simple on purpose, and easy to explain in a demo):
- No X-Acting-User: a system caller such as a scheduled flow. Full access.
- The managing partner and the billing admin see every client.
- Anyone else sees only the clients they are assigned to, or whose engagements they own.
- An acting user outside the firm's domain is refused.
"""
from __future__ import annotations

from fastapi import HTTPException, status

from .models import Client
from .store import FIRM_DOMAIN, STAFF, Store

FULL_ACCESS = {STAFF["dana"], STAFF["tom"]}


def check_user(user: str) -> None:
    if user and not user.endswith("@" + FIRM_DOMAIN):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Acting user is not a member of the firm")


def can_see(store: Store, client: Client, user: str) -> bool:
    if not user or user in FULL_ACCESS:
        return True
    if client.assigned_staff == user:
        return True
    return any(e.owner == user for e in store.engagements.values() if e.client_id == client.id)


def get_visible_client(store: Store, client_id: str, user: str) -> Client:
    check_user(user)
    client = store.clients.get(client_id.upper())
    if not client:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Client {client_id} not found")
    if not can_see(store, client, user):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"{user} is not assigned to client {client.id}. Ask the client's assigned accountant or the partner.",
        )
    return client
