from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Response, UploadFile

from app.api.dependencies import CurrentSessionDep, MediaServiceDep, SettingsDep
from app.api.files import FileTooLargeError, InvalidFileError, check_file
from app.api.revalidation import schedule_revalidation
from app.schemas.media import MediaRead, MediaUpdate
from app.services.media import MediaInUseError, MediaNotFoundError
from app.storage.catalog_images import InvalidCatalogImageError

router = APIRouter(prefix="/admin/media", tags=["media"])


@router.get("", response_model=list[MediaRead])
async def list_media(_current_session: CurrentSessionDep, service: MediaServiceDep):
    return await service.list()


@router.post("", response_model=MediaRead, status_code=201)
async def upload_media(
    _current_session: CurrentSessionDep,
    service: MediaServiceDep,
    file: Annotated[UploadFile, File()],
    alt: Annotated[str, Form(min_length=1, max_length=200)],
):
    if not alt.strip():
        raise HTTPException(status_code=422, detail="Alt must not be blank")
    try:
        checked = await check_file(file, images_only=True)
    except FileTooLargeError:
        raise HTTPException(status_code=413, detail="File too large") from None
    except InvalidFileError:
        raise HTTPException(status_code=415, detail="Unsupported file") from None
    try:
        return await service.upload(checked.stream, checked.original_name, alt)
    except InvalidCatalogImageError:
        raise HTTPException(status_code=415, detail="Unsupported file") from None
    finally:
        checked.stream.close()
        await file.close()


@router.patch("/{media_id}", response_model=MediaRead)
async def update_media(
    media_id: UUID,
    body: MediaUpdate,
    _current_session: CurrentSessionDep,
    service: MediaServiceDep,
    background_tasks: BackgroundTasks,
    settings: SettingsDep,
):
    try:
        updated = await service.update(media_id, body.alt)
    except MediaNotFoundError:
        raise HTTPException(status_code=404, detail="Media not found") from None
    schedule_revalidation(background_tasks, settings, "catalog")
    return updated


@router.delete("/{media_id}", status_code=204)
async def delete_media(
    media_id: UUID,
    _current_session: CurrentSessionDep,
    service: MediaServiceDep,
    background_tasks: BackgroundTasks,
    settings: SettingsDep,
    category_id: UUID | None = None,
):
    try:
        await service.delete(media_id, category_id=category_id)
    except MediaNotFoundError:
        raise HTTPException(status_code=404, detail="Media not found") from None
    except MediaInUseError:
        raise HTTPException(status_code=409, detail="Media is in use") from None
    schedule_revalidation(background_tasks, settings, "catalog")
    return Response(status_code=204)
