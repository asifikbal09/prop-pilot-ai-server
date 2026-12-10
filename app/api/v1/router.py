from fastapi.routing import APIRouter

from app.modules.chat.controllers import router as chat_router
from app.modules.followups.controllers import router as followup_router
from app.modules.health.controllers import router as health_router
from app.modules.knowledge.controllers import router as knowledge_router
from app.modules.leads.controllers import router as lead_router
from app.modules.properties.controllers import router as property_router
from app.modules.users.controllers import router as auth_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(property_router)
api_router.include_router(lead_router)
api_router.include_router(followup_router)
api_router.include_router(knowledge_router)
api_router.include_router(chat_router)
