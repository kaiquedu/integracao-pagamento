import uuid

from fastapi import APIRouter, status

from app.api.dependencies import SessionDep
from app.api.docs import MALFORMED_JSON, VALIDATION_ERROR, not_found
from app.schemas.product import ProductCreate, ProductResponse
from app.services import product_service

router = APIRouter(prefix="/products", tags=["products"])

PRODUCT_NOT_FOUND = not_found("PRODUCT", "Produto não encontrado.")


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Cadastrar produto",
    responses={**MALFORMED_JSON, **VALIDATION_ERROR},
)
async def create_product(data: ProductCreate, session: SessionDep) -> ProductResponse:
    product = await product_service.create_product(session, data)
    return ProductResponse.model_validate(product)


@router.get("", summary="Listar produtos")
async def list_products(session: SessionDep) -> list[ProductResponse]:
    products = await product_service.list_products(session)
    return [ProductResponse.model_validate(product) for product in products]


@router.get(
    "/{product_id}",
    summary="Consultar produto",
    responses={**PRODUCT_NOT_FOUND, **VALIDATION_ERROR},
)
async def get_product(product_id: uuid.UUID, session: SessionDep) -> ProductResponse:
    product = await product_service.get_product(session, product_id)
    return ProductResponse.model_validate(product)
