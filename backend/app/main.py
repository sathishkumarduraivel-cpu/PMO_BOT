from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import Base, SessionLocal, engine
from .routers import core, docs, integrations, ops

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    from .seed import ensure_base
    with SessionLocal() as db:
        ensure_base(db)
        db.commit()
        from .integrations.runtime import apply_all
        apply_all(db)   # connectors saved in Admin > Integrations override env defaults
    yield


# FastAPI's built-in OpenTelemetry hooks switch on whenever an OTel provider is present on the machine and
# break if that machine has a mismatched opentelemetry-api. Keep them off unless explicitly requested.
_OTEL = os.getenv("PMO_OTEL", "0") == "1"
app = FastAPI(title=settings.APP_NAME, version="1.0.0", lifespan=lifespan,
              telemetry={"tracing": _OTEL, "metrics": _OTEL, "logs": _OTEL},
              description="Centralised agentic PMO: EPMO + sub-PMOs, RBAC, template-driven reporting, SOP/SOW "
                          "governance, compliance and resource management.")
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(core.router)
app.include_router(docs.router)
app.include_router(ops.router)
app.include_router(integrations.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME}


# Serve the built React app (frontend/dist) when present, so one process can host everything.
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404, "Not found")
        f = (DIST / full_path).resolve()
        ok = f.is_file() and f.is_relative_to(DIST.resolve()) and not full_path.startswith("api/")
        return FileResponse(f if ok else DIST / "index.html")
