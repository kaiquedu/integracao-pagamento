import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.dependencies import SessionDep
from app.api.docs import MALFORMED_JSON, VALIDATION_ERROR, not_found
from app.schemas.pagination import Page, PageParams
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


@router.get(
    "",
    summary="Listar produtos",
    description="Lista paginada, do produto mais antigo ao mais novo.",
    responses={**VALIDATION_ERROR},
)
async def list_products(
    params: Annotated[PageParams, Query()], session: SessionDep
) -> Page[ProductResponse]:
    result = await product_service.list_products(session, params)
    return Page[ProductResponse](
        items=[ProductResponse.model_validate(product) for product in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
        total_pages=result.total_pages,
    )


@router.get(
    "/{product_id}",
    summary="Consultar produto",
    responses={**PRODUCT_NOT_FOUND, **VALIDATION_ERROR},
)
async def get_product(product_id: uuid.UUID, session: SessionDep) -> ProductResponse:
    product = await product_service.get_product(session, product_id)
    return ProductResponse.model_validate(product)
