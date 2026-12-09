from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile

from app.api.dependencies import MediaServiceDep, SettingsDep, get_current_session
from app.api.files import FileTooLargeError, InvalidFileError, check_file
from app.api.revalidation import schedule_revalidation
from app.schemas.media import AltText, MediaRead, MediaUpdate
from app.services.media import MediaInUseError, MediaNotFoundError
from app.storage.catalog_images import InvalidCatalogImageError

router = APIRouter(
    prefix="/admin/media",
    tags=["media"],
    dependencies=[Depends(get_current_session)],
)


@router.get("", response_model=list[MediaRead])
async def list_media(service: MediaServiceDep):
    return await service.list()


@router.post("", response_model=MediaRead, status_code=201)
async def upload_media(
    service: MediaServiceDep,
    file: Annotated[UploadFile, File()],
    alt: Annotated[AltText, Form()],
):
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
