"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    ai,
    analysis,
    auto_evaluations,
    clusters,
    evaluations,
    feedback,
    health,
    imports,
    insights,
    priorities,
    stats,
)
from app.config import get_settings
from app.errors import register_exception_handlers
from app.services.analysis import recover_interrupted_runs

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.staging_dir.mkdir(parents=True, exist_ok=True)
    # A run left "running" by a previous process can never finish; mark it
    # interrupted so the UI offers a retry instead of spinning forever.
    try:
        recover_interrupted_runs()
    except Exception:  # pragma: no cover - startup must not fail on this
        pass
    yield


app = FastAPI(
    title="Feedback Intelligence API",
    description="用户反馈分析平台 · Stage 2 AI 分析 / Stage 3 问题聚类 / Stage 3.5 模型配置 API",
    version="2.0.0-p4.2",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

# Tests may replace this with a scripted/mock factory. Production resolves the
# effective configuration from the database on every request and run.
app.state.provider_factory = None

app.include_router(health.router, prefix=settings.api_prefix)
app.include_router(stats.router, prefix=settings.api_prefix)
app.include_router(feedback.router, prefix=settings.api_prefix)
app.include_router(imports.router, prefix=settings.api_prefix)
app.include_router(ai.router, prefix=settings.api_prefix)
app.include_router(analysis.router, prefix=settings.api_prefix)
app.include_router(clusters.router, prefix=settings.api_prefix)
app.include_router(evaluations.router, prefix=settings.api_prefix)
app.include_router(auto_evaluations.router, prefix=settings.api_prefix)
app.include_router(insights.router, prefix=settings.api_prefix)
app.include_router(priorities.router, prefix=settings.api_prefix)


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {
        "name": "Feedback Intelligence API",
        "stage": "stage-3.5",
        "docs": "/api/docs",
        "health": "/api/health",
    }
