from fastapi import APIRouter, HTTPException, Request, Response

from app.api.dependencies import CurrentSessionDep, SettingsDep, TelegramServiceDep
from app.core.config import Settings
from app.schemas.telegram import (
    TelegramConfirmationRead,
    TelegramLink,
    TelegramLinkConfirm,
    TelegramStatusRead,
)
from app.services.telegram import TelegramNotConfiguredError
from app.telegram import TelegramError

router = APIRouter(prefix="/admin/telegram", tags=["telegram"])


def _allowed_origin(request: Request, settings: Settings) -> str | None:
    origin = request.headers.get("origin")
    return origin if origin in settings.allowed_origins else None


@router.get("", response_model=TelegramStatusRead)
async def get_telegram_status(_current_session: CurrentSessionDep, service: TelegramServiceDep):
    return TelegramStatusRead(status=await service.status())


@router.post("/link", response_model=TelegramLink)
async def create_telegram_link(
    _current_session: CurrentSessionDep,
    service: TelegramServiceDep,
    settings: SettingsDep,
    request: Request,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    try:
        link = await service.create_link(_allowed_origin(request, settings))
    except TelegramNotConfiguredError:
        raise HTTPException(status_code=503, detail="Telegram bot is not configured") from None
    except TelegramError:
        raise HTTPException(status_code=502, detail="Telegram API unavailable") from None
    wakeup = getattr(request.app.state, "telegram_wakeup", None)
    if wakeup is not None:
        wakeup.set()
    return link


@router.post("/link/confirm", response_model=TelegramConfirmationRead)
async def confirm_telegram_link(
    body: TelegramLinkConfirm,
    _current_session: CurrentSessionDep,
    service: TelegramServiceDep,
    settings: SettingsDep,
    request: Request,
):
    try:
        status = await service.confirm(body.code, _allowed_origin(request, settings))
    except TelegramNotConfiguredError:
        raise HTTPException(status_code=503, detail="Telegram bot is not configured") from None
    except TelegramError:
        raise HTTPException(status_code=502, detail="Telegram API unavailable") from None
    return TelegramConfirmationRead(status=status)


@router.delete("", response_model=TelegramStatusRead)
async def disconnect_telegram(_current_session: CurrentSessionDep, service: TelegramServiceDep):
    return TelegramStatusRead(status=await service.disconnect())
