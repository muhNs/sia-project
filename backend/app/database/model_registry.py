"""Muat seluruh model ORM ke Base.metadata."""

from app.database.models import account, ai_agent_thread, auth_session, branch, journal, journal_reference, user  # noqa: F401
