"""Rutas HTTP del microservicio de organizacion (sin prefijo /api/organizacion: lo quita nginx)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from . import crud
from .db import get_db
from .models import Categoria, Estado, Prioridad
from .schemas import (
    CategoriaCreate,
    CategoriaOut,
    CategoriaUpdate,
    EstadoOut,
    PrioridadOut,
    ReglaSugeridaOut,
)
from .security import CurrentUserId

router: APIRouter = APIRouter(tags=["organizacion"])

DbSession = Annotated[Session, Depends(get_db)]


def _duplicado(nombre: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=f"Ya existe una categoria con el nombre '{nombre}'",
    )


def _no_encontrada() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Categoria no encontrada",
    )


# --------------------------------------------------------------------------
# Categorias
# --------------------------------------------------------------------------
@router.get("/categorias", response_model=list[CategoriaOut], summary="Listar categorias")
def listar_categorias(db: DbSession, user_id: CurrentUserId) -> list[Categoria]:
    """Categorias del usuario; si no tiene ninguna, se crean Personal/Trabajo/Universidad."""
    return crud.get_or_seed_categorias(db, user_id)


@router.post(
    "/categorias",
    response_model=CategoriaOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear una categoria",
)
def crear_categoria(payload: CategoriaCreate, db: DbSession, user_id: CurrentUserId) -> Categoria:
    """Crea una categoria; 409 si el nombre ya existe para el usuario."""
    if crud.get_categoria_por_nombre(db, user_id, payload.nombre) is not None:
        raise _duplicado(payload.nombre)
    return crud.create_categoria(db, user_id, payload)


@router.put("/categorias/{categoria_id}", response_model=CategoriaOut, summary="Actualizar categoria")
def actualizar_categoria(
    categoria_id: UUID,
    payload: CategoriaUpdate,
    db: DbSession,
    user_id: CurrentUserId,
) -> Categoria:
    """Actualiza los campos enviados de la categoria del usuario."""
    existente = crud.get_categoria(db, categoria_id, user_id)
    if existente is None:
        raise _no_encontrada()

    if payload.nombre is not None:
        duplicada = crud.get_categoria_por_nombre(db, user_id, payload.nombre)
        if duplicada is not None and duplicada.id != existente.id:
            raise _duplicado(payload.nombre)

    categoria = crud.update_categoria(db, categoria_id, user_id, payload)
    if categoria is None:
        raise _no_encontrada()
    return categoria


@router.delete(
    "/categorias/{categoria_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar categoria",
)
def eliminar_categoria(categoria_id: UUID, db: DbSession, user_id: CurrentUserId) -> None:
    """Elimina la categoria del usuario autenticado."""
    if not crud.delete_categoria(db, categoria_id, user_id):
        raise _no_encontrada()


# --------------------------------------------------------------------------
# Catalogos de prioridades y estados (seed perezoso)
# --------------------------------------------------------------------------
@router.get("/prioridades", response_model=list[PrioridadOut], summary="Listar prioridades")
def listar_prioridades(db: DbSession, user_id: CurrentUserId) -> list[Prioridad]:
    """Prioridades del usuario; si no tiene, se crean alta/media/baja (orden 1/2/3)."""
    return crud.get_or_seed_prioridades(db, user_id)


@router.get("/estados", response_model=list[EstadoOut], summary="Listar estados")
def listar_estados(db: DbSession, user_id: CurrentUserId) -> list[Estado]:
    """Estados del usuario; si no tiene, se crean pendiente/en_proceso/completada."""
    return crud.get_or_seed_estados(db, user_id)


# --------------------------------------------------------------------------
# Reglas de sugerencia
# --------------------------------------------------------------------------
@router.get("/reglas", response_model=ReglaSugeridaOut, summary="Sugerir prioridad")
def obtener_reglas(
    user_id: CurrentUserId,
    titulo: Annotated[str | None, Query(max_length=200, description="Titulo de la tarea")] = None,
    descripcion: Annotated[str | None, Query(max_length=5000, description="Descripcion")] = None,
    fecha_limite: Annotated[datetime | None, Query(description="Fecha limite ISO 8601")] = None,
) -> ReglaSugeridaOut:
    """Devuelve la prioridad sugerida segun las reglas simples de urgencia."""
    return crud.sugerir_prioridad(titulo, descripcion, fecha_limite)
