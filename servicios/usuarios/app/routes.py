"""Rutas HTTP del microservicio de usuarios (sin prefijo /api/usuarios: lo elimina nginx)."""

from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from . import crud
from .config import get_settings
from .db import get_db
from .models import Usuario
from .schemas import (
    MensajeOut,
    PasswordUpdate,
    RolUpdate,
    TokenOut,
    UsuarioCreate,
    UsuarioLogin,
    UsuarioOut,
    UsuarioResumen,
    UsuarioUpdate,
)

settings = get_settings()
router: APIRouter = APIRouter(tags=["usuarios"])
bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def create_access_token(subject: str) -> str:
    """Genera un JWT HS256 con el id del usuario en el claim `sub`."""
    ahora = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iat": ahora,
        "exp": ahora + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def _unauthorized(detail: str = "Token invalido o ausente") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(credentials: BearerCredentials, db: DbSession) -> Usuario:
    """Dependencia que valida el Bearer JWT y devuelve el usuario autenticado."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        subject = payload.get("sub")
        if not subject:
            raise _unauthorized()
        user_id = UUID(str(subject))
    except (JWTError, ValueError) as exc:
        raise _unauthorized() from exc

    usuario = crud.get_by_id(db, user_id)
    if usuario is None or not usuario.activo:
        raise _unauthorized()
    return usuario


CurrentUser = Annotated[Usuario, Depends(get_current_user)]


@router.post(
    "/auth/register",
    response_model=UsuarioOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un usuario nuevo",
)
def register(payload: UsuarioCreate, db: DbSession) -> Usuario:
    """Crea la cuenta; 409 si el email ya esta registrado."""
    if crud.get_by_email(db, payload.email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El email ya esta registrado",
        )
    return crud.create(db, payload)


@router.post("/auth/login", response_model=TokenOut, summary="Iniciar sesion")
def login(payload: UsuarioLogin, db: DbSession) -> TokenOut:
    """Valida credenciales y devuelve un token JWT; 401 si son incorrectas."""
    usuario = crud.authenticate(db, payload.email, payload.password)
    if usuario is None:
        raise _unauthorized("Credenciales invalidas")
    return TokenOut(access_token=create_access_token(str(usuario.id)))


@router.get("/users/me", response_model=UsuarioOut, summary="Datos del usuario autenticado")
def read_me(current_user: CurrentUser) -> Usuario:
    """Devuelve el usuario dueno del token Bearer."""
    return current_user


@router.put("/users/me", response_model=UsuarioOut, summary="Actualizar mi perfil")
def update_me(payload: UsuarioUpdate, current_user: CurrentUser, db: DbSession) -> Usuario:
    """Actualiza nombre y email; 409 si el email lo usa otro usuario."""
    existente = crud.get_by_email(db, payload.email)
    if existente is not None and existente.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El email ya esta en uso por otro usuario",
        )
    return crud.update_usuario(db, current_user, payload)


@router.put(
    "/users/me/password",
    response_model=MensajeOut,
    summary="Cambiar mi contrasena",
)
def update_my_password(
    payload: PasswordUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> MensajeOut:
    """Valida la contrasena actual con bcrypt y guarda la nueva."""
    if not crud.verify_password(payload.password_actual, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contrasena actual no es correcta",
        )
    crud.update_password(db, current_user, payload.password_nueva)
    return MensajeOut(msg="Contraseña actualizada")


@router.get(
    "/users",
    response_model=list[UsuarioResumen],
    summary="Listado de usuarios (uso interno: vista Equipo)",
)
def read_users(db: DbSession) -> list[Usuario]:
    """Devuelve todos los usuarios activos (id, nombre, email y rol)."""
    return crud.list_usuarios(db)


@router.put(
    "/users/{user_id}/rol",
    response_model=UsuarioOut,
    summary="Cambiar el rol de un miembro del equipo",
)
def update_user_rol(
    user_id: UUID,
    payload: RolUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> Usuario:
    """Actualiza el rol indicado; 404 si el usuario no existe."""
    usuario = crud.get_by_id(db, user_id)
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado",
        )
    return crud.update_rol(db, usuario, payload.rol)


@router.get(
    "/users/{user_id}",
    response_model=UsuarioOut,
    summary="Consulta interna de un usuario por id",
)
def read_user(user_id: UUID, db: DbSession) -> Usuario:
    """Endpoint interno para que otros microservicios validen usuarios."""
    usuario = crud.get_by_id(db, user_id)
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado",
        )
    return usuario
