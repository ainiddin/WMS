import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import Product
from app.fakepay.router import router as fakepay_router
from app.routers import telegram as telegram_router
from app.routers import (account, admin, auth, catalog, customers, movements, orders, payments, performance,
                         reports, team, web_logins)
from app.services import assignment_service, order_service
from app.services.user_service import ensure_first_admin

log = logging.getLogger("keyfive")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # First start: create Admin001@wms.kz from .env if there is no Admin yet.
    with SessionLocal() as db:
        try:
            if ensure_first_admin(db):
                db.commit()
                log.warning("First admin %s created", settings.ADMIN_EMAIL)
        except RuntimeError as exc:
            log.error("%s", exc)
        # Orders left from before (or from a moment without Workers): approve what fits, give every one a Worker.
        approved = order_service.approve_waiting(db, db.scalars(select(Product.id)).all())
        assigned = assignment_service.assign_unassigned(db)
        db.commit()
        if approved or assigned:
            log.warning("Orders approved at start: %d, assigned to Workers: %d", len(approved), assigned)
    yield


app = FastAPI(
    title="KeyFive WMS API",
    version="1.0.0",
    description="Warehouse Management System — Basics of Information Systems, KBTU 2026.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "Retry-After", "X-Password-Expired"],
)


# PostgreSQL error codes -> HTTP answer. The rules live in the database too, this makes their errors readable.
_PG_ERRORS = {
    "23505": (status.HTTP_409_CONFLICT, "Value already exists"),
    "23503": (status.HTTP_409_CONFLICT, "Record is used by other records (has history); deactivate it instead"),
    "23514": (status.HTTP_422_UNPROCESSABLE_CONTENT, "Data breaks a database rule"),
    "23502": (status.HTTP_422_UNPROCESSABLE_CONTENT, "A required value is missing"),
}


@app.exception_handler(IntegrityError)
async def integrity_error_handler(_: Request, exc: IntegrityError):
    orig = exc.orig
    code = getattr(orig, "sqlstate", None)
    http_status, message = _PG_ERRORS.get(code, (status.HTTP_409_CONFLICT, "Database rule violated"))
    diag = getattr(orig, "diag", None)
    constraint = getattr(diag, "constraint_name", None)
    body = {"detail": message}
    if constraint:
        body["constraint"] = constraint
    return JSONResponse(status_code=http_status, content=body)


for module in (auth, web_logins, admin, team, catalog, customers, account, payments, movements, orders, reports,
               performance):
    app.include_router(module.router)
app.include_router(fakepay_router)  # the demo gateway's own pages, outside /api
app.include_router(telegram_router.router)  # staff Telegram linking + the bot webhook


@app.get("/health", tags=["health"])
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}


def _mount_frontend(dist: Path) -> None:
    """Production: serve the built React app from the same origin as the API (no CORS, one service)."""
    index = dist / "index.html"
    if not index.is_file():
        log.error("FRONTEND_DIST=%s has no index.html; the site will not be served", dist)
        return
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
        file = (dist / path).resolve()
        # Real files (favicon.svg...) are sent as they are; every other path is a React route -> index.html.
        if path and file.is_file() and file.is_relative_to(dist.resolve()):
            return FileResponse(file)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


if settings.FRONTEND_DIST:
    _mount_frontend(Path(settings.FRONTEND_DIST))
