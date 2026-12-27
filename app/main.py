import json
import logging
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app import models  # noqa: F401  (registers the tables)
from app.ai.llm import ClaudeLLM
from app.config import Settings
from app.db import Base, make_engine, make_session_factory
from app.errors import DomainError
from app.routes import router

log = logging.getLogger("slotwise")


# region: create-app
def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = make_engine(settings.database_url)
    if settings.environment != "production":
        Base.metadata.create_all(engine)  # production uses migrations

    app = FastAPI(title="Slotwise")
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessions = make_session_factory(engine)
    app.state.llm = ClaudeLLM() if settings.ai_enabled else None
    app.include_router(router)
    app.add_exception_handler(DomainError, domain_error)
    app.add_exception_handler(Exception, unexpected_error)
    app.middleware("http")(request_log)

    @app.get("/healthz")
    def alive() -> dict:
        return {"status": "ok"}

    @app.get("/readyz")
    def ready() -> dict:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ready"}

    pages = Path(__file__).parent / "static"
    app.mount("/", StaticFiles(directory=pages, html=True))  # last: catches all
    return app
# endregion


# region: handlers
def domain_error(request: Request, error: DomainError) -> JSONResponse:
    return JSONResponse(status_code=error.status, content={
        "error": {"code": error.code, "message": error.message}})


def unexpected_error(request: Request, error: Exception) -> JSONResponse:
    """Log everything, reveal nothing except an ID the user can quote."""
    request_id = getattr(request.state, "request_id", "unknown")
    log.error("unhandled", exc_info=error, extra={"request_id": request_id})
    return JSONResponse(status_code=500, content={"error": {
        "code": "internal", "request_id": request_id,
        "message": "Something went wrong on our side. Try again shortly."}})
# endregion


# region: request-log
async def request_log(request: Request, call_next):
    request.state.request_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request.state.request_id
        return response
    finally:
        route = request.scope.get("route")
        log.info(json.dumps({
            "event": "request", "request_id": request.state.request_id,
            "method": request.method, "status": status,
            "route": getattr(route, "path", "unmatched"),
            "ms": round((time.perf_counter() - started) * 1000, 1)}))
# endregion
