"""SleePO inside Outlook (assist/outlook_addin.py; Sam, 16 Dec 2026): the pane's files, its manifest, and the email Outlook has
open, found by Message-ID. Reads only; changing the reply goes through the Inbox's own routes (/api/replies/generate, the job,
/api/replies/{id}/working), which the pane calls from https://localhost:8767 (api.TRUSTED_ORIGINS)."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from .. import outlook_addin
from ..web import _nocache, con

router = APIRouter()

_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".png": "image/png"}


@router.get("/api/outlook/item")
def api_outlook_item(mid: str = ""):
    c = con()
    try:
        return _nocache(outlook_addin.lookup(c, mid[:998]))
    finally:
        c.close()


@router.get("/outlook/manifest.xml")
def outlook_manifest():
    return Response(outlook_addin.manifest(), media_type="application/xml",
                    headers={"Content-Disposition": 'attachment; filename="sleepo-outlook-manifest.xml"', "Cache-Control": "no-store"})


@router.get("/outlook/{name}")
def outlook_file(name: str):
    if name not in outlook_addin.FILES:   # only the pane's own files, by exact name
        raise HTTPException(404, "not found")
    p = outlook_addin.WEB / name
    if not p.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(p, media_type=_TYPES.get(p.suffix, "application/octet-stream"), headers={"Cache-Control": "no-cache"})
