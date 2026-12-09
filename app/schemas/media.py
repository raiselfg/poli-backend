from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints


def _alt_not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("Alt must not be blank")
    return value


AltText = Annotated[
    str,
    StringConstraints(min_length=1, max_length=200),
    AfterValidator(_alt_not_blank),
]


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
