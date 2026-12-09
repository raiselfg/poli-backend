from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.api.dependencies import ContactServiceDep, SettingsDep, get_current_session
from app.api.revalidation import schedule_revalidation
from app.schemas.contact import ContactRead, ContactUpdate
from app.services.contact import ContactNotFoundError

router = APIRouter(tags=["contacts"])


@router.get("/contacts", response_model=ContactRead)
async def get_contacts(service: ContactServiceDep):
    try:
        return await service.get()
    except ContactNotFoundError:
        raise HTTPException(status_code=404, detail="Contacts not found") from None


@router.patch(
    "/admin/contacts",
    response_model=ContactRead,
    dependencies=[Depends(get_current_session)],
)
async def update_contacts(
    body: ContactUpdate,
    service: ContactServiceDep,
    background_tasks: BackgroundTasks,
    settings: SettingsDep,
):
    try:
        updated = await service.update(body)
    except ContactNotFoundError:
        raise HTTPException(status_code=404, detail="Contacts not found") from None
    schedule_revalidation(background_tasks, settings, "contacts")
    return updated
