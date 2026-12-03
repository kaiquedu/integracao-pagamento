import logging
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import SessionDep

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok", "unavailable"]


@router.get(
    "/health",
    summary="Verificar saúde da API",
    description="Confere se a API está no ar e consegue consultar o banco de dados.",
    response_model=HealthResponse,
    responses={
        503: {
            "model": HealthResponse,
            "description": "Banco de dados indisponível.",
            "content": {"application/json": {"example": {"status": "unavailable"}}},
        }
    },
)
async def health(session: SessionDep) -> JSONResponse:
    try:
        await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError):
        logger.exception("health check falhou ao consultar o banco")
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return JSONResponse(content={"status": "ok"})
