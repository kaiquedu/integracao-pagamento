from pydantic import BaseModel, Field

MAX_PAGE_SIZE = 100
# Acima disso o OFFSET estoura o limite do Postgres e a consulta falha.
MAX_PAGE = 1_000_000


class PageParams(BaseModel):
    page: int = Field(default=1, ge=1, le=MAX_PAGE, description="Página, começando em 1.")
    page_size: int = Field(default=20, ge=1, le=MAX_PAGE_SIZE, description="Itens por página.")


class Page[T](BaseModel):
    items: list[T]
    page: int
    page_size: int
    total: int = Field(description="Total de itens que atendem aos filtros.")
    total_pages: int
