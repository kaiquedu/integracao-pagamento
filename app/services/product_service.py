import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.errors import NotFoundError
from app.models import Product
from app.schemas.pagination import PageParams
from app.schemas.product import ProductCreate
from app.services.pagination import PageResult, paginate


async def create_product(session: AsyncSession, data: ProductCreate) -> Product:
    product = Product(**data.model_dump())
    session.add(product)
    await session.commit()
    await session.refresh(product)
    return product


async def list_products(session: AsyncSession, params: PageParams) -> PageResult[Product]:
    statement = select(Product).order_by(Product.created_at, Product.id)
    return await paginate(session, statement, params)


async def get_product(session: AsyncSession, product_id: uuid.UUID) -> Product:
    product = await session.get(Product, product_id)
    if product is None:
        raise NotFoundError("PRODUCT", "Produto não encontrado.")
    return product
