import math
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.pagination import PageParams


@dataclass(frozen=True)
class PageResult[T]:
    items: Sequence[T]
    page: int
    page_size: int
    total: int

    @property
    def total_pages(self) -> int:
        return math.ceil(self.total / self.page_size)


async def paginate[T](
    session: AsyncSession, statement: Select[tuple[T]], params: PageParams
) -> PageResult[T]:
    # O total usa a mesma consulta, sem ordenação, para contar só o que passa nos filtros.
    total = await session.scalar(
        select(func.count()).select_from(statement.order_by(None).subquery())
    )
    offset = (params.page - 1) * params.page_size
    result = await session.scalars(statement.limit(params.page_size).offset(offset))
    return PageResult(
        items=result.all(), page=params.page, page_size=params.page_size, total=total or 0
    )
