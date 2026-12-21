from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class SavedViewCreate(BaseModel):
    page: str = Field(max_length=40)
    name: str = Field(min_length=1, max_length=80)
    query: str = Field(default="", max_length=1000)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("name must not be blank")
        return v

    @field_validator("page")
    @classmethod
    def _page(cls, v: str) -> str:
        from app.services.saved_view_service import PAGES

        if v not in PAGES:
            raise ValueError(f"page must be one of {sorted(PAGES)}")
        return v


class SavedViewResponse(BaseModel):
    id: str
    page: str
    name: str
    query: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
