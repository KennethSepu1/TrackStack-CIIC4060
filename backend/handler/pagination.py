"""Shared pagination contract for the Phase III API."""

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

from backend.handler.validation import BIGINT_MAX

T = TypeVar("T")


class PageQuery(BaseModel):
    """Select a bounded page of records in stable order."""

    limit: int = Field(100, ge=1, le=1000, description="Maximum items in this page.")
    offset: int = Field(0, ge=0, le=BIGINT_MAX, description="Number of items to skip.")


class Page(BaseModel, Generic[T]):
    """A page with the total number of matching records before pagination."""

    items: list[T]
    limit: int
    offset: int
    count: int
