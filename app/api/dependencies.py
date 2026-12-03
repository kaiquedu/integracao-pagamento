from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.database import get_session
from app.gateways.base import PaymentGateway


def get_gateway(request: Request) -> PaymentGateway:
    return request.app.state.gateway


SessionDep = Annotated[AsyncSession, Depends(get_session)]
GatewayDep = Annotated[PaymentGateway, Depends(get_gateway)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
