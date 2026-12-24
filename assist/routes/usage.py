"""How the user uses SleePO, recorded on this Mac only (assist/usage.py; Sam, 23 Dec 2026): each tab sends what was opened and
clicked in small batches; the Account page reads the summary, switches it on or off and deletes it. Recording writes usage.db,
never the database, so it reloads no tab."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from .. import usage
from ..web import _nocache, con, json_only

router = APIRouter()


def _on():
    c = con()
    try:
        return usage.on(c)
    finally:
        c.close()


@router.post("/api/usage", dependencies=[Depends(json_only)])
async def api_usage_record(request: Request):
    from fastapi.concurrency import run_in_threadpool
    body = await request.json()
    if not await run_in_threadpool(_on):
        return _nocache({"on": False})
    if isinstance(body, dict):
        await run_in_threadpool(usage.record, body)
    return _nocache({"on": True})


@router.get("/api/usage")
def api_usage(days: int = 30):
    return _nocache({"on": _on(), **usage.report(max(1, min(days, 365)))})


class Switch(BaseModel):
    on: bool


@router.post("/api/usage/switch")
def api_usage_switch(body: Switch):
    c = con()
    try:
        usage.switch(c, body.on)
        return _nocache({"on": body.on})
    finally:
        c.close()


@router.delete("/api/usage")
def api_usage_forget():
    usage.forget()
    return _nocache({"ok": True})
