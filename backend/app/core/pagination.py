from typing import Annotated

from fastapi import Query
from pydantic import BaseModel


class Page(BaseModel):
    page: Annotated[int, Query(ge=1)] = 1
    page_size: Annotated[int, Query(ge=1, le=100)] = 25

    @property
    def offset(self):
        return (self.page - 1) * self.page_size

    def meta(self, total: int):
        return {"page": self.page, "page_size": self.page_size, "total": total}
