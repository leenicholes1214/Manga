"""Authentication, session management, device limit, and COIAO adult verification."""

from backend.app.auth.deps import get_current_user, get_optional_user
from backend.app.auth.routes import router

__all__ = ["get_current_user", "get_optional_user", "router"]
