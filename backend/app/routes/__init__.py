"""API routers. ``app.main`` includes every router here before mounting static files."""

from app.routes.stream import router as stream_router
from app.routes.system import router as system_router

ROUTERS = (system_router, stream_router)

__all__ = ["ROUTERS"]
