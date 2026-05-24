"""FastAPI app entrypoint.

Wires the database, Riot client and ingestion service into one ASGI app.
All Riot calls run inside ingestion tasks; HTTP handlers only read from
Postgres or schedule background work.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api.v1.router import api_router
from app.config import get_settings
from app.core.logging import configure_logging
from app.db import dispose_engine, init_engine
from app.riot.client import RiotAPIClient
from app.schemas import HealthOut
from app.services.ingestion import IngestionService

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    logger.info("riot-stats starting (version=%s)", __version__)

    init_engine()

    riot = RiotAPIClient(settings=settings)
    await riot.start()

    ingestion = IngestionService(riot, settings=settings)

    app.state.settings = settings
    app.state.riot = riot
    app.state.ingestion = ingestion

    try:
        yield
    finally:
        logger.info("riot-stats shutting down")
        await riot.aclose()
        await dispose_engine()


app = FastAPI(
    title="riot-stats",
    version=__version__,
    description=(
        "Read-only API over a Postgres-backed cache of Riot League of Legends "
        "match data. Resolve a player by Riot ID, see their ranked snapshot, "
        "their latest matches and per-champion aggregates. Riot calls run as "
        "background tasks — handlers never block on the upstream."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url=None,
)

app.include_router(api_router)


@app.get(
    "/healthz",
    response_model=HealthOut,
    tags=["meta"],
    summary="Cheap liveness probe (no DB, no Riot).",
)
async def healthz() -> HealthOut:
    return HealthOut()
