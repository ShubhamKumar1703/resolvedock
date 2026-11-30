"""ResolveDock FastAPI application entrypoint."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.auth import router as auth_router
from app.api.cases import router as cases_router
from app.api.evidence import router as evidence_router
from app.api.intake import router as intake_router
from app.api.live_ws import router as live_ws_router
from app.api.supervisor import router as supervisor_router
from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.models.schemas import HealthResponse
from app.services.exceptions import ResolveDockError

logger = logging.getLogger("resolvedock.api")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or get_settings()
    configure_logging(level=cfg.log_level, use_json=cfg.log_json)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        logger.info(
            "Starting %s v%s (env=%s, project=%s, region=%s)",
            cfg.app_name,
            cfg.app_version,
            cfg.environment,
            cfg.gcp_project_id,
            cfg.gcp_region,
        )
        yield
        logger.info("Shutting down %s", cfg.app_name)

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="Voice-and-visual workflow orchestration platform for warehouse receiving exceptions.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "%s %s -> %s (%.2f ms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    def _build_health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service=cfg.app_name,
            version=cfg.app_version,
            environment=cfg.environment,
            gcp_project_id=cfg.gcp_project_id,
            gcp_region=cfg.gcp_region,
            timestamp_utc=datetime.now(timezone.utc),
        )

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        """Primary liveness/readiness endpoint for local checks and Cloud Run."""
        return _build_health()

    @app.get("/api/v1/health", response_model=HealthResponse, tags=["system"])
    async def api_v1_health() -> HealthResponse:
        """Versioned API health endpoint consumed by the frontend."""
        return _build_health()

    @app.exception_handler(ResolveDockError)
    async def resolvedock_error_handler(_request: Request, exc: ResolveDockError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error_code": exc.error_code, "detail": exc.message},
        )

    app.include_router(auth_router)
    app.include_router(intake_router)
    app.include_router(cases_router)
    app.include_router(evidence_router)
    app.include_router(live_ws_router)
    app.include_router(supervisor_router)

    return app


app = create_app()
