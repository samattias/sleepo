"""Reading the room (assist/dynamics.py, assist/positions.py; DESIGN-DYNAMICS.md): where people stand on a bet or a topic,
the private read on a person, the threads that escalated, and the user's tick or cross on a position. Reads only, but the
verdict."""
from fastapi import APIRouter, Depends, HTTPException
from typing import Optional

from pydantic import BaseModel

from .. import dynamics, positions
from ..web import _nocache, con, json_only

router = APIRouter()


@router.get("/api/dynamics/initiative/{slug}")
def api_room_initiative(slug: str):
    c = con()
    try:
        r = c.execute("SELECT id FROM initiatives WHERE slug=?", (slug,)).fetchone()
        if not r:
            raise HTTPException(404, "Unknown initiative.")
        return _nocache(dynamics.room_for(c, "initiative", r["id"]))
    finally:
        c.close()


@router.get("/api/dynamics/topic/{tid}")
def api_room_topic(tid: int):
    c = con()
    try:
        return _nocache(dynamics.room_for(c, "topic", tid))
    finally:
        c.close()


@router.get("/api/dynamics/person/{pid}")
def api_room_person(pid: int):
    c = con()
    try:
        if not c.execute("SELECT 1 FROM people WHERE id=?", (pid,)).fetchone():
            raise HTTPException(404, "Unknown person.")
        return _nocache(dynamics.person_view(c, pid))
    finally:
        c.close()


@router.get("/api/dynamics/escalations")
def api_escalations(days: int = 14):
    c = con()
    try:
        return _nocache({"escalations": dynamics.escalations(c, max(1, min(days, 30)))})
    finally:
        c.close()


class Verdict(BaseModel):
    verdict: Optional[str] = None   # right | wrong | None (clears it)


@router.post("/api/positions/{pos_id}/verdict", dependencies=[Depends(json_only)])
def api_position_verdict(pos_id: int, body: Verdict):
    c = con()
    try:
        positions.ensure_schema(c)
        changed = positions.set_verdict(c, pos_id, body.verdict or None)
        c.commit()
        return {"ok": True, "changed": changed}
    except ValueError:
        raise HTTPException(400, "verdict is right, wrong or empty")
    finally:
        c.close()


class LandingRequest(BaseModel):
    text: str = ""
    subject: str = ""
    item_id: Optional[int] = None   # the email it answers: recipients from it and the mode
    mode: str = "reply"             # reply | replyall | forward | followup
    add: list = []                  # names or addresses added
    to: list = []                   # a new email or a chat card: the recipients themselves
    cc: list = []
    channel: str = "email"          # email | teams | slack
    force: bool = False             # check even when the code finds nothing to check


@router.post("/api/dynamics/landing", dependencies=[Depends(json_only)])
def api_landing(body: LandingRequest):
    """How a draft lands with everyone on it (assist/audience_check.py): {reasons, job}; the job is polled at
    /api/replies/jobs/{id} and carries `landing` (the notes). No job when the code finds nothing to check."""
    from .. import audience_check
    if not body.text.strip():
        raise HTTPException(400, "There is no draft to check.")
    c = con()
    try:
        return audience_check.start(c, body.text[:20000], body.to[:40], body.cc[:40], body.subject[:300], body.item_id, body.mode,
                                    [str(a)[:200] for a in body.add[:20]], body.channel if body.channel in ("email", "teams", "slack") else "email", body.force)
    finally:
        c.close()


@router.get("/api/dynamics/mirror")
def api_mirror():
    """The user's own side (assist/mirror.py): counts with their windows and one question. Reads only."""
    from .. import mirror
    c = con()
    try:
        return _nocache(mirror.build(c))
    finally:
        c.close()
