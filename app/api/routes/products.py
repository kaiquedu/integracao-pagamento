import uuid

from fastapi import APIRouter, status

from app.api.dependencies import SessionDep
from app.schemas.product import ProductCreate, ProductResponse
from app.services import product_service

router = APIRouter(prefix="/products", tags=["products"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_product(data: ProductCreate, session: SessionDep) -> ProductResponse:
    product = await product_service.create_product(session, data)
    return ProductResponse.model_validate(product)


@router.get("")
async def list_products(session: SessionDep) -> list[ProductResponse]:
    products = await product_service.list_products(session)
    return [ProductResponse.model_validate(product) for product in products]


@router.get("/{product_id}")
async def get_product(product_id: uuid.UUID, session: SessionDep) -> ProductResponse:
    product = await product_service.get_product(session, product_id)
    return ProductResponse.model_validate(product)
