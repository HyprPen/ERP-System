from __future__ import annotations

import math
from typing import Any

from fastapi import Query
from pydantic import BaseModel


class PageMeta(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class PaginationParams:
    def __init__(
        self,
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=200),
        sort_by: str | None = Query(None),
        sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    ) -> None:
        self.page = page
        self.page_size = page_size
        self.sort_by = sort_by
        self.sort_order = sort_order

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def build_meta(page: int, page_size: int, total: int) -> dict[str, int]:
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
    }


def ok(data: Any, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    if meta is not None:
        return {"data": data, "meta": meta}
    return {"data": data}
