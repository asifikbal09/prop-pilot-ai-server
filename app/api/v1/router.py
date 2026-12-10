from fastapi.routing import APIRouter

from app.modules.health.controllers import router as health_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(health_router)
