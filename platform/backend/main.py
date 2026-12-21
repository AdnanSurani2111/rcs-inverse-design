"""FastAPI entrypoint for the Tera26 RCS Material Project GUI.

Run:
    uvicorn main:app --host 127.0.0.1 --port 8000

Open:
    http://localhost:8000        -- the React UI (served from ./static/)
    http://localhost:8000/docs   -- Swagger / OpenAPI

If you want hot-reload while editing the React source instead, run the Vite
dev server (npm run dev in frontend/) and open http://localhost:5173.
"""
from __future__ import annotations

import os

# Tiny matrices: single-threaded math libraries are faster here and avoid native-thread crashes
# seen on some Windows PCs. Must be set before numpy / scipy / sklearn are imported.
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import faulthandler
import sys

try:  # a native crash leaves a Python-level stack trace in run.log instead of a silent exit
    faulthandler.enable(file=sys.stderr, all_threads=True)
except Exception:  # noqa: BLE001
    pass

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.routes import dashboard, datastd, design, module4, session, vpe

app = FastAPI(
    title="Tera26 RCS Material Project API",
    version="3.0.0",
    description=(
        "REST surface for the resin-coated-sand (RCS) materials workflow: data standardization "
        "(factory + literature, cleaning, MissForest imputation, merge), AI reverse design with the "
        "pre-trained forward networks, the Validation Protocol Engine (3.1 / 3.2 / 3.3), the saved "
        "autonomous-experiment results (4.1-4.5) and a dashboard. Every endpoint is session-scoped and "
        "the server enforces the tab order."
    ),
    openapi_tags=[
        {"name": "session", "description": "Create / inspect workflow sessions."},
        {"name": "data standardization", "description": "Upload, preview, clean, merge, select target properties."},
        {"name": "reverse design", "description": "Model selection by test R² and multi-start reverse design."},
        {"name": "validation protocol", "description": "Draft protocol, KS/ISO/ASTM mapping, feedback form."},
        {"name": "autonomous experiment", "description": "Saved results of steps 4.1-4.5."},
        {"name": "dashboard", "description": "Project overview."},
    ],
)

# CORS - permissive during local development; tighten in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173", "http://127.0.0.1:5173",  # Vite dev
        "http://localhost:4173", "http://127.0.0.1:4173",  # Vite preview
        "http://localhost:8000", "http://127.0.0.1:8000",  # same-origin
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -- API routes (mounted FIRST so the SPA catch-all below never shadows them) --
app.include_router(session.router)
app.include_router(datastd.router)
app.include_router(design.router)
app.include_router(vpe.router)
app.include_router(module4.router)
app.include_router(dashboard.router)


@app.get("/healthz", tags=["health"])
def health():
    return {"status": "ok"}


# -- Static SPA (served only if we have a built frontend) ----------------------
# In development you can run uvicorn on 8000 and Vite on 5173; this block
# makes the same uvicorn also serve the production bundle at /, so a user
# without Node can still open the GUI by opening http://localhost:8000.
_STATIC_DIR = Path(__file__).resolve().parent / "static"
_INDEX_HTML = _STATIC_DIR / "index.html"
# The page must never be cached: an old cached page would load the old GUI
# script after an update (the scripts themselves have unique hashed names).
_NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache", "Expires": "0"}

if _STATIC_DIR.exists() and _INDEX_HTML.exists():
    app.mount("/assets", StaticFiles(directory=_STATIC_DIR / "assets"), name="assets")

    @app.get("/favicon.svg", include_in_schema=False)
    def favicon():
        return FileResponse(_STATIC_DIR / "favicon.svg")

    @app.get("/", include_in_schema=False)
    def spa_root():
        return FileResponse(_INDEX_HTML, headers=_NO_CACHE)

    # SPA catch-all: any unknown GET that isn't /api/* returns index.html so
    # client-side routing works. Must be the LAST route added.
    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_catchall(full_path: str, request: Request):
        if full_path.startswith("api/") or full_path.startswith("docs") \
           or full_path.startswith("openapi") or full_path.startswith("redoc"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        return FileResponse(_INDEX_HTML, headers=_NO_CACHE)
else:
    @app.get("/", include_in_schema=False)
    def root_api_only():
        return {
            "name": "Tera26 RCS Material Project API",
            "docs": "/docs",
            "note": (
                "No built frontend found. Either build the React app "
                "(cd ../frontend && npm install && npm run build, then copy "
                "dist/ into backend/static/), OR run the Vite dev server "
                "separately at http://localhost:5173."
            ),
        }
