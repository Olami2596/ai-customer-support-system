from fastapi import FastAPI

from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    description="AI-powered customer support automation platform",
    version="1.0.0",
    debug=settings.debug,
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
