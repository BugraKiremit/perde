"""Uygulama fabrikası."""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.middleware.sessions import SessionMiddleware

from app import models  # noqa: F401  (tabloların kaydı için)
from app.config import Settings
from app.db import Base, make_engine, make_session_factory
from app.domain.errors import NotFoundError, PerdeError
from app.observability import Metrics, configure_logging
from app.security import LoginThrottle
from app.services.seed import seed_demo
from app.web import api, pages
from app.web.deps import LoginRequired, current_user

log = logging.getLogger("perde.http")
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; form-action 'self'",
}
QUIET_PATHS = {"/healthz", "/readyz", "/metrics"}
CSP_EXEMPT = {"/docs", "/redoc"}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level)
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        Base.metadata.create_all(engine)
        if settings.seed_demo:
            with app.state.session_factory() as db:
                seed_demo(db, settings)
        log.info("Uygulama başladı", extra={"event": "app.started"})
        yield
        engine.dispose()

    app = FastAPI(title="Perde API", version=settings.version, lifespan=lifespan)
    app.state.settings = settings
    app.state.session_factory = make_session_factory(engine)
    app.state.metrics = Metrics()
    app.state.throttle = LoginThrottle()
    app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
    app.include_router(pages.router)
    app.include_router(api.router)
    _add_error_handlers(app)
    _add_request_middleware(app)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        same_site="lax",
        https_only=settings.is_production,
        max_age=8 * 3600,
    )
    return app


def _add_request_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def observe(request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            seconds = time.perf_counter() - started
            route = getattr(request.scope.get("route"), "path", "eşleşmedi")
            app.state.metrics.requests.labels(request.method, route, str(status)).inc()
            app.state.metrics.latency.labels(route).observe(seconds)
            if request.url.path not in QUIET_PATHS or status >= 500:
                log.log(
                    logging.ERROR if status >= 500 else logging.INFO,
                    "istek",
                    extra={
                        "request_id": request_id,
                        "method": request.method,
                        "path": request.url.path,
                        "status": status,
                        "duration_ms": round(seconds * 1000, 1),
                    },
                )
        response.headers["X-Request-ID"] = request_id
        for key, value in SECURITY_HEADERS.items():
            if key != "Content-Security-Policy" or request.url.path not in CSP_EXEMPT:
                response.headers[key] = value
        return response


def _add_error_handlers(app: FastAPI) -> None:
    def respond(request: Request, status: int, message: str):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": message}, status)
        with app.state.session_factory() as db:
            user = current_user(request, db)
            return pages.render(request, "error.html", user, status, code=status, message=message)

    @app.exception_handler(LoginRequired)
    async def login_required(request: Request, _: LoginRequired):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "Giriş gerekli."}, 401)
        return RedirectResponse("/giris", status_code=303)

    @app.exception_handler(PerdeError)
    async def domain_error(request: Request, exc: PerdeError):
        return respond(request, 404 if isinstance(exc, NotFoundError) else 409, str(exc))

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        message = "Sayfa bulunamadı." if exc.detail == "Not Found" else str(exc.detail)
        return respond(request, exc.status_code, message)

    @app.exception_handler(RequestValidationError)
    async def invalid_form(request: Request, exc: RequestValidationError):
        if request.url.path.startswith("/api/"):
            fields = [{"field": str(e["loc"][-1]), "message": e["msg"]} for e in exc.errors()]
            return JSONResponse({"detail": fields}, 422)
        return respond(request, 422, "Formda eksik ya da hatalı alan var.")
