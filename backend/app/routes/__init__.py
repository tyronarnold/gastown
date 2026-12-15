"""API routers. ``app.main`` includes every router here before mounting static files."""

from app.routes.chat import router as chat_router
from app.routes.portfolio import router as portfolio_router
from app.routes.stream import router as stream_router
from app.routes.system import router as system_router
from app.routes.watchlist import router as watchlist_router

ROUTERS = (system_router, stream_router, portfolio_router, watchlist_router, chat_router)

__all__ = ["ROUTERS"]
