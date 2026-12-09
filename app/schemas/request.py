from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

RequestStatus = Literal[
    "new", "in_progress", "clarifying", "quote_sent", "waiting_reply", "completed", "cancelled"
]
MAX_REQUEST_FILE_SIZE = 5 * 1024 * 1024


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("Value must not be blank")
    return value


RequestName = Annotated[
    str, StringConstraints(min_length=1, max_length=100), AfterValidator(_not_blank)
]
RequestPhone = Annotated[
    str, StringConstraints(min_length=1, max_length=40), AfterValidator(_not_blank)
]
NoteText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class RequestCreated(BaseModel):
    id: UUID
    status: RequestStatus
    has_file: bool = Field(serialization_alias="hasFile")
    created_at: datetime = Field(serialization_alias="createdAt")


class RequestListItem(BaseModel):
    id: UUID
    name: str
    phone: str
    comment: str | None
    status: RequestStatus
    has_file: bool = Field(serialization_alias="hasFile")
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")


class RequestFile(BaseModel):
    id: UUID
    original_name: str = Field(serialization_alias="originalName")
    mime_type: str = Field(serialization_alias="mimeType")
    size_bytes: int = Field(serialization_alias="sizeBytes")
    download_url: str = Field(serialization_alias="downloadUrl")


class RequestDetail(BaseModel):
    id: UUID
    name: str
    phone: str
    comment: str | None
    status: RequestStatus
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")
    file: RequestFile | None
    files: list[RequestFile]


class RequestUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: RequestStatus


class RequestNoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: NoteText


class RequestNoteRead(BaseModel):
    id: UUID
    text: str
    created_at: datetime = Field(serialization_alias="createdAt")
    files: list[RequestFile] = Field(default_factory=list)
