"""FastAPI dependencies."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session_factory
from app.services.ingestion import IngestionService


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Per-request async DB session."""

    factory = get_session_factory()
    async with factory() as session:
        yield session


def get_ingestion_service(request: Request) -> IngestionService:
    svc = getattr(request.app.state, "ingestion", None)
    if svc is None:
        raise RuntimeError("IngestionService is not initialised on app.state")
    return svc


SessionDep = Annotated[AsyncSession, Depends(get_db_session)]
IngestionDep = Annotated[IngestionService, Depends(get_ingestion_service)]
