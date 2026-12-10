"""Import every model here so Alembic autogenerate can see it."""

from app.modules.chat.models import ChatMessageRecord, ChatSession  # noqa: F401
from app.modules.followups.models import FollowUp  # noqa: F401
from app.modules.knowledge.models import KnowledgeChunk  # noqa: F401
from app.modules.leads.models import Lead  # noqa: F401
from app.modules.properties.models import Property  # noqa: F401
from app.modules.users.models import User  # noqa: F401
