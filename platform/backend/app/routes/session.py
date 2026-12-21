"""Session endpoints."""
from __future__ import annotations

from fastapi import APIRouter

from ..core.session import create_session, drop_session, summary
from .common import sess

router = APIRouter(prefix="/api/v1/session", tags=["session"])


@router.post("")
def create():
    s = create_session()
    return {"session_id": s.id, "state": summary(s)}


@router.get("/{sid}")
def read(sid: str):
    s = sess(sid)
    return {"session_id": s.id, "state": summary(s)}


@router.delete("/{sid}")
def delete(sid: str):
    drop_session(sid)
    return {"ok": True}
