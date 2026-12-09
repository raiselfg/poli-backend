from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("Title must not be blank")
    return value


def _unique_media_ids(value: list[UUID]) -> list[UUID]:
    if len(value) != len(set(value)):
        raise ValueError("Media IDs must be unique")
    return value


Slug = Annotated[
    str,
    StringConstraints(min_length=1, max_length=120, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$"),
]
Title = Annotated[str, StringConstraints(min_length=1, max_length=160), AfterValidator(_not_blank)]
MediaIds = Annotated[list[UUID], AfterValidator(_unique_media_ids)]


class CategoryImageVariant(BaseModel):
    url: str
    width: int
    height: int


class CategoryImage(BaseModel):
    id: UUID
    url: str
    alt: str | None
    width: int | None
    height: int | None
    variants: list[CategoryImageVariant] = Field(default_factory=list)


class CategoryPublic(BaseModel):
    id: UUID
    slug: str
    title: str
    description: str
    images: list[CategoryImage]


class CategoryAdmin(CategoryPublic):
    is_published: bool
    sort_order: int
    created_at: datetime
    updated_at: datetime


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    slug: Slug
    title: Title
    description: str = ""
    is_published: bool = False
    sort_order: int = Field(default=0, ge=0)
    media_ids: MediaIds = Field(default_factory=list, alias="mediaIds")


class CategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    slug: Slug | None = None
    title: Title | None = None
    description: str | None = None
    is_published: bool | None = None
    sort_order: Annotated[int, Field(ge=0)] | None = None
    media_ids: MediaIds | None = Field(default=None, alias="mediaIds")

    @field_validator("slug", "title", "description", "is_published", "sort_order", "media_ids")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("Null is not allowed")
        return value


class CategoryOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[UUID]
