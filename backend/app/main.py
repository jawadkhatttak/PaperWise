"""PaperWise API. Run with:  python -m app.cli serve"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg.errors import UndefinedColumn, UndefinedTable
from sqlalchemy.exc import OperationalError, ProgrammingError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.routes import meta, papers, practice, qa
from app.core.config import ROOT_DIR, get_settings
from app.core.errors import MissingData
from app.core.logging import configure_logging
from app.services.llm import LLMUnavailable

log = logging.getLogger("paperwise")
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging(get_settings().log_level)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="PaperWise API", version="0.1.0", lifespan=lifespan,
        description="Textbook-grounded exam preparation for BISE Peshawar Class 9 and 10.",
    )
    # Only answer requests addressed to this computer (guards against DNS rebinding).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    for module in (meta, qa, papers, practice):
        app.include_router(module.router, prefix="/api")

    @app.exception_handler(LLMUnavailable)
    async def llm_unavailable(_: Request, exc: LLMUnavailable):
        return JSONResponse({"detail": str(exc)}, status_code=503)

    @app.exception_handler(OperationalError)
    async def database_down(_: Request, exc: OperationalError):
        log.error("Database unavailable: %s", type(exc.orig).__name__)
        return JSONResponse({"detail": "The database is not running. Start it with scripts/db.ps1 start."}, status_code=503)

    @app.exception_handler(ProgrammingError)
    async def database_schema(_: Request, exc: ProgrammingError):
        if isinstance(exc.orig, (UndefinedTable, UndefinedColumn)):
            log.error("Database schema is out of date: %s", exc.orig)
            return JSONResponse({"detail": "The database is not up to date. Run: .\\scripts\\update.ps1"}, status_code=503)
        log.exception("Database query failed")  # a bad query is a bug, not a missing setup
        return JSONResponse({"detail": "The server had a problem. See logs\\paperwise.log."}, status_code=500)

    @app.exception_handler(MissingData)
    async def missing_data(_: Request, exc: MissingData):
        return JSONResponse({"detail": str(exc)}, status_code=503)

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception):
        log.error("Unhandled %s", type(exc).__name__, exc_info=exc)
        return JSONResponse({"detail": "The server had a problem. See logs\\paperwise.log."}, status_code=500)

    if FRONTEND_DIST.is_dir():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        async def interface(path: str):
            if path == "api" or path.startswith("api/"):
                raise HTTPException(404, "Not found.")
            target = (FRONTEND_DIST / path).resolve()
            if path and target.is_relative_to(FRONTEND_DIST.resolve()) and target.is_file():
                return FileResponse(target)
            return FileResponse(FRONTEND_DIST / "index.html")

    return app


app = create_app()
