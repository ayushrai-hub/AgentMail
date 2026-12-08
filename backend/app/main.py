from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.config import get_settings, parse_cors_origins
from app.db.session import Base, SessionLocal, engine
from app.logging import configure_logging
from app.models import *  # noqa: F401,F403
from app.seed import seed_database
from app.worker.runner import backfill_missing_execution_traces

logger = logging.getLogger(__name__)


def _is_serverless_runtime() -> bool:
    return bool(os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    serverless = _is_serverless_runtime()
    try:
        # Alembic owns schema on hosted deployments. Avoid DDL through the
        # Supabase Transaction Pooler on every cold start.
        if not serverless:
            Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_database(db)
            if not serverless:
                backfill_missing_execution_traces(db)
        finally:
            db.close()
    except Exception:
        # Keep the ASGI app alive so /health can report database status instead
        # of crashing the whole Python process with FUNCTION_INVOCATION_FAILED.
        logger.exception("Startup database initialization failed")
    yield


settings = get_settings()
app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=parse_cors_origins(settings.frontend_origin),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def require_lab_token(request: Request, call_next):
    token = get_settings().lab_api_token
    if token and request.method != "OPTIONS" and request.url.path not in {"/health", "/docs", "/openapi.json", "/redoc"}:
        header = request.headers.get("authorization") or ""
        if header != f"Bearer {token}":
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
    return await call_next(request)


app.include_router(router)
