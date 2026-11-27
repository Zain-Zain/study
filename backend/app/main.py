import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import sessionmaker

from app.ai.runtime import set_ai_service
from app.ai.service import AnthropicService
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.origin import OriginCheckMiddleware
from app.core.upload_limit import UploadSizeLimitMiddleware
from app.db import make_engine, run_migrations
from app.jobs.queue import recover_interrupted_jobs
from app.jobs.worker import JobWorker
from app.services.users import ensure_local_user

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    configure_logging(settings.log_level)
    if settings.run_migrations_on_startup:
        run_migrations(settings.database_url)
    engine = make_engine(settings.database_url)
    session_factory = sessionmaker(engine, expire_on_commit=False)
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.ai = AnthropicService(settings, session_factory)
    set_ai_service(app.state.ai)
    if settings.auth_mode == "local":
        with session_factory() as db:
            app.state.local_user_id = ensure_local_user(
                db, settings.user_monthly_budget_usd
            ).id
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    with session_factory() as db:
        recover_interrupted_jobs(db)
    worker: JobWorker | None = None
    if settings.jobs_worker_enabled:
        worker = JobWorker(session_factory, settings)
        worker.start()
    app.state.job_worker = worker
    try:
        yield
    finally:
        stopped = True
        if worker is not None:
            stopped = await worker.stop()
        if stopped:
            app.state.ai.close()
        else:
            logger.warning("job worker still running; leaving the AI client open")
        engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    private = settings.auth_mode == "password"
    app = FastAPI(
        title="Lecture Study",
        docs_url=None if private else "/docs",
        redoc_url=None if private else "/redoc",
        openapi_url=None if private else "/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings

    app.add_middleware(UploadSizeLimitMiddleware, max_upload_bytes=settings.max_upload_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    if private:
        app.add_middleware(OriginCheckMiddleware, allowed=settings.cors_origins)
    register_error_handlers(app)
    app.include_router(api_router)
    if settings.static_dir is not None:
        _serve_frontend(app, settings.static_dir.resolve())
    return app


def _serve_frontend(app: FastAPI, root) -> None:
    app.mount("/assets", StaticFiles(directory=root / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404)
        file = (root / path).resolve()
        if file.is_file() and file.is_relative_to(root):
            return FileResponse(file)
        return FileResponse(root / "index.html")


app = create_app()
