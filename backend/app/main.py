from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.security import OriginCsrfMiddleware, SecurityHeadersMiddleware
from app.m3_router import router as m3_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler_task: asyncio.Task | None = None
    try:
        from app.results.scheduler import scheduled_publish_loop  # type: ignore

        scheduler_task = asyncio.create_task(scheduled_publish_loop())
    except ImportError:
        scheduler_task = None

    try:
        yield
    finally:
        if scheduler_task is not None:
            scheduler_task.cancel()
            try:
                await scheduler_task
            except asyncio.CancelledError:
                pass


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        docs_url="/api/docs" if settings.DEBUG else None,
        redoc_url="/api/redoc" if settings.DEBUG else None,
        openapi_url="/api/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan,
    )

    register_exception_handlers(app)

    # Middleware runs in reverse registration order; SecurityHeadersMiddleware is outermost.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(OriginCsrfMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    app.include_router(m3_router, prefix=settings.API_V1_PREFIX)

    try:
        from app.m4_router import router as m4_router  # type: ignore

        app.include_router(m4_router, prefix=settings.API_V1_PREFIX)
    except ImportError:
        pass

    return app


app = create_app()
