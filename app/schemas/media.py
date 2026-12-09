from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

AltText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class MediaRead(BaseModel):
    id: UUID
    url: str
    original_name: str
    mime_type: str
    size_bytes: int
    width: int | None
    height: int | None
    alt: str | None
    created_at: datetime


class MediaUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alt: AltText
