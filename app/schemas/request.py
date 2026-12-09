from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class RequestStatus(StrEnum):
    new = "new"
    in_progress = "in_progress"
    clarifying = "clarifying"
    quote_sent = "quote_sent"
    waiting_reply = "waiting_reply"
    completed = "completed"
    cancelled = "cancelled"


MAX_REQUEST_FILE_SIZE = 5 * 1024 * 1024

RequestName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
RequestPhone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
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
