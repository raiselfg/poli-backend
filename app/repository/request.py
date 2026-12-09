from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.media import Media
from app.models.request import Request, RequestAttachment


class RequestRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def by_id(self, request_id: UUID) -> Request | None:
        return await self.db.get(Request, request_id)

    async def list(
        self, status: str | None, *, limit: int | None = None, offset: int = 0
    ) -> list[Request]:
        stmt = select(Request).order_by(Request.created_at.desc(), Request.id.desc())
        if status is not None:
            stmt = stmt.where(Request.status == status)
        if offset > 0:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def ids_with_files(self, request_ids: list[UUID]) -> set[UUID]:
        if not request_ids:
            return set()
        stmt = (
            select(RequestAttachment.request_id)
            .where(RequestAttachment.request_id.in_(request_ids))
            .distinct()
        )
        result = await self.db.execute(stmt)
        return set(result.scalars().all())

    async def status_counts(self) -> dict[str, int]:
        stmt = select(Request.status, func.count(Request.id)).group_by(Request.status)
        result = await self.db.execute(stmt)
        return {status: count for status, count in result.all()}

    async def files(self, request_id: UUID) -> list[Media]:
        stmt = (
            select(Media)
            .join(RequestAttachment, Media.id == RequestAttachment.media_id)
            .where(RequestAttachment.request_id == request_id)
            .order_by(RequestAttachment.position)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def file(self, request_id: UUID, file_id: UUID | None = None) -> Media | None:
        stmt = (
            select(Media)
            .join(RequestAttachment, Media.id == RequestAttachment.media_id)
            .where(RequestAttachment.request_id == request_id)
            .order_by(RequestAttachment.position)
            .limit(1)
        )
        if file_id is not None:
            stmt = stmt.where(Media.id == file_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    def add(self, request: Request) -> None:
        self.db.add(request)

    def attach_files(self, request_id: UUID, media_ids: list[UUID]) -> None:
        self.db.add_all(
            [
                RequestAttachment(request_id=request_id, position=position, media_id=media_id)
                for position, media_id in enumerate(media_ids)
            ]
        )
