import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .api.routes import auth, categories, imports, insights, planning, transactions
from .core.cache import redis_status
from .core.config import get_settings
from .database import engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("spendwise")


def create_app() -> FastAPI:
    settings = get_settings()
    settings.assert_production_safe()
    app = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        description="Personal finance analytics over user-imported bank statements.",
        docs_url=f"{settings.api_prefix}/docs",
        openapi_url=f"{settings.api_prefix}/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    @app.middleware("http")
    async def timing(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Response-Time-ms"] = f"{elapsed_ms:.1f}"
        if request.url.path.startswith(settings.api_prefix) and elapsed_ms > 1000:
            log.warning("Slow request %s %s took %.0f ms", request.method, request.url.path, elapsed_ms)
        return response

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Something went wrong on our side."})

    @app.get(f"{settings.api_prefix}/health", tags=["health"])
    def health():
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            database = "connected"
        except Exception:  # noqa: BLE001
            database = "unavailable"
        return {
            "status": "ok" if database == "connected" else "degraded",
            "database": database,
            "cache": redis_status(),
            "ai": "enabled" if settings.ai_enabled else "disabled",
        }

    for module in (auth, categories, transactions, imports, planning, insights):
        app.include_router(module.router, prefix=settings.api_prefix)
    return app


app = create_app()
