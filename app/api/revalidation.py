import logging

import httpx
from fastapi import BackgroundTasks

from app.core.config import Settings

logger = logging.getLogger(__name__)


async def revalidate_web_tags(url: str, secret: str, tags: tuple[str, ...]) -> None:
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            response = await client.post(
                url,
                json={"tags": list(tags)},
                headers={"X-Revalidate-Secret": secret},
            )
            response.raise_for_status()
    except Exception as exc:
        logger.warning("Web cache revalidation failed for %s: %s", tags, exc)


def schedule_revalidation(
    background_tasks: BackgroundTasks, settings: Settings, *tags: str
) -> None:
    if not tags or not settings.web_revalidate_url or not settings.web_revalidate_secret:
        return
    background_tasks.add_task(
        revalidate_web_tags,
        settings.web_revalidate_url,
        settings.web_revalidate_secret.get_secret_value(),
        tags,
    )
