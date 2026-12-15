"""FastAPI application entry point.

Run locally with: ``uv run uvicorn app.main:app --reload``
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from dotenv import find_dotenv, load_dotenv
from fastapi import FastAPI

# Load the project-root .env in local development (find_dotenv searches upward
# from this file). In the container there is no .env, so this is a no-op.
load_dotenv(find_dotenv())


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup/shutdown hook. Populated by later tasks (see planning/PLAN.md §3)."""
    yield


app = FastAPI(title="FinAlly", lifespan=lifespan)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
