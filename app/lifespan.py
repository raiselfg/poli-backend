import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.concurrency import run_in_threadpool

from app.core.security import utc_now
from app.db.session import create_database
from app.repository.session import SessionRepository
from app.services.telegram import poll_telegram_links
from app.storage.configure import check_buckets
from app.storage.s3 import S3Storage

logger = logging.getLogger(__name__)


async def cleanup_expired_sessions(sessions: async_sessionmaker[AsyncSession]) -> None:
    await asyncio.sleep(60)
    while True:
        try:
            async with sessions() as db:
                await SessionRepository(db).delete_expired(utc_now())
                await db.commit()
        except Exception:
            logger.exception("Could not clean up expired sessions")
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = app.state.settings
    database = create_database(settings)
    storage = S3Storage(settings)
    app.state.engine = database.engine
    app.state.session_factory = database.session_factory
    app.state.storage = storage
    app.state.telegram_wakeup = asyncio.Event()
    telegram_task = None
    session_cleanup_task = asyncio.create_task(cleanup_expired_sessions(database.session_factory))
    try:
        await run_in_threadpool(check_buckets, storage)
        if settings.telegram_bot_token:
            telegram_task = asyncio.create_task(
                poll_telegram_links(
                    database.session_factory,
                    settings.telegram_bot_token.get_secret_value(),
                    settings.telegram_proxy_url,
                    settings.allowed_origins,
                    wakeup=app.state.telegram_wakeup,
                )
            )
        yield
    finally:
        for task in (telegram_task, session_cleanup_task):
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        await database.engine.dispose()
