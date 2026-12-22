# grade-sync-detective/main.py
"""Grade Sync Detective: a public demo that keeps nothing on the server."""
import json
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from backend.engine import NOT_UNDERSTOOD, EditError, view_after

HERE = Path(__file__).resolve().parent
MAX_BYTES = 64 * 1024
MAX_EDITS = 500
FULL = "That's a lot of changes! Refresh the page to start over."

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")


@app.middleware("http")
async def no_caching(request: Request, call_next):
    """A kept copy would show old demo data after a refresh."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


def _refused(message, status):
    return JSONResponse({"error": message}, status)


@app.get("/", response_class=HTMLResponse)
async def page(request: Request):
    return templates.TemplateResponse(request, "index.html", {"view": view_after([])})


@app.post("/demo/render")
async def render(request: Request):
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BYTES:
            return _refused(FULL, 413)
    try:
        edits = json.loads(body)
    except (ValueError, RecursionError):
        return _refused(NOT_UNDERSTOOD, 400)
    if isinstance(edits, list) and len(edits) > MAX_EDITS:
        return _refused(FULL, 413)
    try:
        return JSONResponse(view_after(edits))
    except EditError as error:
        return _refused(str(error), 422)
