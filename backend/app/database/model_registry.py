"""Muat seluruh model ORM ke Base.metadata."""

from app.database.models import account, ai_agent_thread, auth_session, journal, user  # noqa: F401
