from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import CurrentSessionDep, RequestServiceDep, SettingsDep
from app.api.files import (
    MAX_REQUEST_FILE_SIZE,
    MAX_REQUEST_FILES,
    MAX_REQUEST_NOTE_FILES,
    CheckedFile,
    FileTooLargeError,
    InvalidFileError,
    check_file,
)
from app.schemas.request import (
    RequestCreated,
    RequestDetail,
    RequestListItem,
    RequestNoteCreate,
    RequestNoteRead,
    RequestStatus,
    RequestUpdate,
)
from app.services.request import OptimizedAttachmentTooLargeError, RequestNotFoundError
from app.services.telegram import notify_new_request
from app.storage.catalog_images import InvalidCatalogImageError

router = APIRouter(tags=["requests"])


@router.post("/requests", status_code=201, response_model=RequestCreated)
async def create_request(
    service: RequestServiceDep,
    settings: SettingsDep,
    request: Request,
    background_tasks: BackgroundTasks,
    name: Annotated[str, Form(min_length=1, max_length=100)],
    phone: Annotated[str, Form(min_length=1, max_length=40)],
    comment: Annotated[str | None, Form()] = None,
    file: Annotated[list[UploadFile] | None, File()] = None,
):
    if not name.strip() or not phone.strip():
        raise HTTPException(status_code=422, detail="Name and phone must not be blank")
    uploads = file or []
    checked: list[CheckedFile] = []
    try:
        if len(uploads) > MAX_REQUEST_FILES:
            raise HTTPException(status_code=400, detail="Too many files")
        for upload in uploads:
            checked.append(
                await check_file(upload, images_only=False, max_size=MAX_REQUEST_FILE_SIZE)
            )
        files = [
            (item.stream, item.original_name, item.mime_type, item.size, item.width, item.height)
            for item in checked
        ]
        created = await service.create(name, phone, comment, files)
        token = settings.telegram_bot_token
        if token:
            background_tasks.add_task(
                notify_new_request,
                request.app.state.session_factory,
                token.get_secret_value(),
                settings.allowed_origins,
                created,
                proxy_url=settings.telegram_proxy_url,
            )
        return created
    except FileTooLargeError:
        raise HTTPException(status_code=413, detail="File too large") from None
    except InvalidFileError:
        raise HTTPException(status_code=415, detail="Unsupported file") from None
    finally:
        for item in checked:
            item.stream.close()
        for upload in uploads:
            await upload.close()


@router.get("/admin/requests", response_model=list[RequestListItem])
async def list_requests(
    _current_session: CurrentSessionDep,
    service: RequestServiceDep,
    status: RequestStatus | None = None,
    limit: Annotated[int | None, Query(ge=1, le=500)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return await service.list(status, limit=limit, offset=offset)


@router.get("/admin/requests/summary", response_model=dict[RequestStatus, int])
async def summarize_requests(
    _current_session: CurrentSessionDep,
    service: RequestServiceDep,
):
    return await service.summary()


@router.get("/admin/requests/{request_id}", response_model=RequestDetail)
async def get_request(
    request_id: UUID, _current_session: CurrentSessionDep, service: RequestServiceDep
):
    try:
        return await service.detail(request_id)
    except RequestNotFoundError:
        raise HTTPException(status_code=404, detail="Request not found") from None


@router.get("/admin/requests/{request_id}/file")
async def download_request_file(
    request_id: UUID,
    service: RequestServiceDep,
    current_session: CurrentSessionDep,
    file_id: UUID | None = None,
):
    try:
        media, body = await service.file(request_id, file_id)
    except RequestNotFoundError:
        raise HTTPException(status_code=404, detail="File not found") from None

    return attachment_response(media, body)


def attachment_response(media, body) -> StreamingResponse:
    async def chunks():
        try:
            while chunk := await run_in_threadpool(body.read, 64 * 1024):
                yield chunk
        finally:
            await run_in_threadpool(body.close)

    filename = quote(media.original_name, safe="")
    return StreamingResponse(
        chunks(),
        media_type=media.mime_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
        },
    )


@router.patch("/admin/requests/{request_id}", response_model=RequestDetail)
async def update_request(
    request_id: UUID,
    body: RequestUpdate,
    current_session: CurrentSessionDep,
    service: RequestServiceDep,
):
    try:
        return await service.update(request_id, body.status)
    except RequestNotFoundError:
        raise HTTPException(status_code=404, detail="Request not found") from None


@router.get("/admin/requests/{request_id}/notes", response_model=list[RequestNoteRead])
async def list_request_notes(
    request_id: UUID, _current_session: CurrentSessionDep, service: RequestServiceDep
):
    try:
        return await service.list_notes(request_id)
    except RequestNotFoundError:
        raise HTTPException(status_code=404, detail="Request not found") from None


@router.post("/admin/requests/{request_id}/notes", status_code=201, response_model=RequestNoteRead)
async def create_request_note(
    request_id: UUID,
    body: RequestNoteCreate,
    _current_session: CurrentSessionDep,
    service: RequestServiceDep,
):
    try:
        return await service.add_note(request_id, body.text)
    except RequestNotFoundError:
        raise HTTPException(status_code=404, detail="Request not found") from None


@router.post(
    "/admin/requests/{request_id}/notes/with-files", status_code=201, response_model=RequestNoteRead
)
async def create_request_note_with_files(
    request_id: UUID,
    _current_session: CurrentSessionDep,
    service: RequestServiceDep,
    text: Annotated[str, Form(min_length=1)],
    file: Annotated[list[UploadFile], File()],
):
    clean_text = text.strip()
    if not clean_text:
        raise HTTPException(status_code=422, detail="Note must not be blank")
    checked: list[CheckedFile] = []
    try:
        if len(file) > MAX_REQUEST_NOTE_FILES:
            raise HTTPException(status_code=400, detail="Too many files")
        for upload in file:
            checked.append(
                await check_file(upload, images_only=False, max_size=MAX_REQUEST_FILE_SIZE)
            )
        files = [
            (item.stream, item.original_name, item.mime_type, item.size, item.width, item.height)
            for item in checked
        ]
        return await service.add_note(request_id, clean_text, files)
    except (FileTooLargeError, OptimizedAttachmentTooLargeError):
        raise HTTPException(status_code=413, detail="File too large") from None
    except (InvalidFileError, InvalidCatalogImageError):
        raise HTTPException(status_code=415, detail="Unsupported file") from None
    except RequestNotFoundError:
        raise HTTPException(status_code=404, detail="Request not found") from None
    finally:
        for item in checked:
            item.stream.close()
        for upload in file:
            await upload.close()


@router.get("/admin/requests/{request_id}/notes/{note_id}/files/{file_id}")
async def download_request_note_file(
    request_id: UUID,
    note_id: UUID,
    file_id: UUID,
    _current_session: CurrentSessionDep,
    service: RequestServiceDep,
):
    try:
        media, body = await service.note_file(request_id, note_id, file_id)
    except RequestNotFoundError:
        raise HTTPException(status_code=404, detail="File not found") from None
    return attachment_response(media, body)
