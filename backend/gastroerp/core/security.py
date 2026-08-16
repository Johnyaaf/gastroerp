"""
Dependencias FastAPI de autenticación/autorización. Traducen HTTP <-> los
casos de uso de application/auth — esta es la única capa que conoce FastAPI
(regla de 02_ARCHITECTURE.md §1.2).
"""

from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext, load_auth_context
from gastroerp.domain.errors import AuthenticationError
from gastroerp.infrastructure.db.session import get_db_session
from gastroerp.infrastructure.security.tokens import InvalidTokenError, decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
) -> AuthContext:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="No autenticado"
        )

    try:
        claims = decode_access_token(credentials.credentials)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido o expirado"
        ) from exc

    try:
        return await load_auth_context(session, claims.sub)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)
        ) from exc


def require_permission(code: str) -> Callable[[AuthContext], Awaitable[AuthContext]]:
    """
    Resuelve el permiso contra el estado ACTUAL de role_permissions en cada
    request (nunca contra el JWT, que no lo contiene). Esto es lo que permite
    que un cambio de permisos por un ADMIN tenga efecto inmediato sobre
    tokens ya emitidos.
    """

    async def _checker(
        auth: AuthContext = Depends(get_current_auth_context),
    ) -> AuthContext:
        if not auth.has_permission(code):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tiene permiso para realizar esta acción",
            )
        return auth

    return _checker


def require_any_permission(*codes: str) -> Callable[[AuthContext], Awaitable[AuthContext]]:
    """
    Puerta de entrada para endpoints donde el permiso EXACTO requerido
    depende de un dato que solo el caso de uso conoce (06_MODULE_02_SPEC.md
    §O: cancelar un order_item exige `order_items.manage` o
    `order_items.cancel_in_progress` según el estado ACTUAL del ítem, no un
    código fijo por ruta). Esta dependencia solo filtra a quien no tiene
    NINGUNO de los códigos (ej. COCINA/BODEGA, 403 inmediato) — la decisión
    fina de cuál de los dos aplica y si el actor lo tiene queda en el caso de
    uso, que sí conoce el estado del recurso.
    """

    async def _checker(
        auth: AuthContext = Depends(get_current_auth_context),
    ) -> AuthContext:
        if not any(auth.has_permission(code) for code in codes):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tiene permiso para realizar esta acción",
            )
        return auth

    return _checker
