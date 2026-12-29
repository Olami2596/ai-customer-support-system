from fastapi import FastAPI

from app.core.config import settings
from app.api.routes.classification import router as classification_router
from app.api.routes.support import router as support_router
from app.api.routes.csat import router as csat_router
from app.api.routes import agent
from app.api.routes import analytics
from app.api.routes import reports

app = FastAPI(
    title=settings.app_name,
    description="AI-powered customer support automation platform",
    version="1.0.0",
    debug=settings.debug,
)

app.include_router(
    classification_router,
    prefix="/api/v1",
)

app.include_router(
    support_router,
    prefix="/api/v1",
)

app.include_router(
    csat_router,
    prefix="/api/v1",
)

app.include_router(
    agent.router,
    prefix="/api/v1",
)

app.include_router(
    analytics.router,
    prefix="/api/v1",
)

app.include_router(
    reports.router,
    prefix="/api/v1",
)

@app.get("/")
async def root():
    return {
        "message": "AI Customer Support System is running",
        "environment": settings.app_env,
    }


@app.get("/api/v1/health")
async def health_check():
    return {
        "status": "healthy",
        "application": settings.app_name,
    }
