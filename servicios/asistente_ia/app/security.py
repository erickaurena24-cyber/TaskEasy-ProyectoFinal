"""Validacion del JWT compartido y extraccion del Bearer crudo para reenviarlo."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from jose import JWTError, jwt

from .config import get_settings

settings = get_settings()


def _unauthorized(detail: str = "Token invalido o ausente") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _token_from_header(authorization: str | None) -> str:
    """Extrae el token crudo del header Authorization; 401 si falta o es invalido."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise _unauthorized()
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise _unauthorized()
    return token


def get_bearer_token(authorization: Annotated[str | None, Header()] = None) -> str:
    """Devuelve el token Bearer crudo (para reenviarlo a otros servicios)."""
    return _token_from_header(authorization)


def get_current_user_id(authorization: Annotated[str | None, Header()] = None) -> UUID:
    """Lee el header Bearer, valida el JWT con JWT_SECRET y devuelve el user_id (claim `sub`)."""
    token = _token_from_header(authorization)
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        subject = payload.get("sub")
        if not subject:
            raise _unauthorized()
        return UUID(str(subject))
    except (JWTError, ValueError) as exc:
        raise _unauthorized() from exc


CurrentUserId = Annotated[UUID, Depends(get_current_user_id)]
BearerToken = Annotated[str, Depends(get_bearer_token)]
