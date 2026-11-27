"""Rutas HTTP del microservicio de tareas (sin prefijo /api/tareas: lo elimina nginx)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from . import crud
from .db import get_db
from .models import Proyecto, Tarea
from .schemas import (
    Estado,
    Prioridad,
    ProyectoCreate,
    ProyectoOut,
    ProyectoUpdate,
    ResumenOut,
    TareaCreate,
    TareaEstadoUpdate,
    TareaOut,
    TareaUpdate,
)
from .security import CurrentUserId

router: APIRouter = APIRouter(tags=["tareas"])

DbSession = Annotated[Session, Depends(get_db)]


def _no_encontrada() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Tarea no encontrada",
    )


def _proyecto_no_encontrado() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Proyecto no encontrado",
    )


def _validar_proyecto(db: Session, proyecto_id: UUID | None, user_id: UUID) -> None:
    """Comprueba que el proyecto exista y sea del usuario (si se envio uno)."""
    if proyecto_id is None:
        return
    if crud.get_proyecto(db, proyecto_id, user_id) is None:
        raise _proyecto_no_encontrado()


# NOTA: /tasks/resumen se declara antes de /tasks/{tarea_id} para que
# "resumen" no se interprete como un UUID.
@router.get("/tasks/resumen", response_model=ResumenOut, summary="Resumen de tareas del usuario")
def obtener_resumen(db: DbSession, user_id: CurrentUserId) -> ResumenOut:
    """Totales por estado, por prioridad y tareas vencidas."""
    return ResumenOut(**crud.resumen(db, user_id))


@router.get("/tasks", response_model=list[TareaOut], summary="Listar tareas del usuario")
def listar_tareas(
    db: DbSession,
    user_id: CurrentUserId,
    estado: Annotated[Estado | None, Query(description="pendiente | en_proceso | completada")] = None,
    prioridad: Annotated[Prioridad | None, Query(description="alta | media | baja")] = None,
    categoria: Annotated[str | None, Query(max_length=80)] = None,
    vencidas: Annotated[bool | None, Query(description="true solo vencidas, false solo no vencidas")] = None,
    proyecto_id: Annotated[UUID | None, Query(description="Filtra por proyecto")] = None,
) -> list[Tarea]:
    """Lista las tareas del usuario autenticado con filtros opcionales."""
    return crud.list_tareas(
        db,
        user_id,
        estado=estado,
        prioridad=prioridad,
        categoria=categoria,
        vencidas=vencidas,
        proyecto_id=proyecto_id,
    )


@router.post(
    "/tasks",
    response_model=TareaOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear una tarea",
)
def crear_tarea(payload: TareaCreate, db: DbSession, user_id: CurrentUserId) -> Tarea:
    """Crea una tarea para el usuario autenticado."""
    _validar_proyecto(db, payload.proyecto_id, user_id)
    return crud.create_tarea(db, user_id, payload)


@router.get("/tasks/{tarea_id}", response_model=TareaOut, summary="Obtener una tarea")
def obtener_tarea(tarea_id: UUID, db: DbSession, user_id: CurrentUserId) -> Tarea:
    """Devuelve la tarea si pertenece al usuario autenticado."""
    tarea = crud.get_tarea(db, tarea_id, user_id)
    if tarea is None:
        raise _no_encontrada()
    return tarea


@router.put("/tasks/{tarea_id}", response_model=TareaOut, summary="Actualizar una tarea")
def actualizar_tarea(
    tarea_id: UUID,
    payload: TareaUpdate,
    db: DbSession,
    user_id: CurrentUserId,
) -> Tarea:
    """Actualiza los campos enviados de la tarea del usuario."""
    _validar_proyecto(db, payload.proyecto_id, user_id)
    tarea = crud.update_tarea(db, tarea_id, user_id, payload)
    if tarea is None:
        raise _no_encontrada()
    return tarea


@router.patch(
    "/tasks/{tarea_id}/estado",
    response_model=TareaOut,
    summary="Cambiar el estado de una tarea",
)
def cambiar_estado(
    tarea_id: UUID,
    payload: TareaEstadoUpdate,
    db: DbSession,
    user_id: CurrentUserId,
) -> Tarea:
    """Cambia solo el estado de la tarea del usuario."""
    tarea = crud.update_estado(db, tarea_id, user_id, payload.estado)
    if tarea is None:
        raise _no_encontrada()
    return tarea


@router.delete(
    "/tasks/{tarea_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar una tarea",
)
def eliminar_tarea(tarea_id: UUID, db: DbSession, user_id: CurrentUserId) -> None:
    """Elimina la tarea del usuario autenticado."""
    if not crud.delete_tarea(db, tarea_id, user_id):
        raise _no_encontrada()


# --------------------------------------------------------------------------
# Proyectos
# --------------------------------------------------------------------------
@router.get("/proyectos", response_model=list[ProyectoOut], summary="Listar proyectos")
def listar_proyectos(db: DbSession, user_id: CurrentUserId) -> list[Proyecto]:
    """Proyectos del usuario autenticado."""
    return crud.list_proyectos(db, user_id)


@router.post(
    "/proyectos",
    response_model=ProyectoOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear un proyecto",
)
def crear_proyecto(payload: ProyectoCreate, db: DbSession, user_id: CurrentUserId) -> Proyecto:
    """Crea un proyecto para el usuario autenticado."""
    return crud.create_proyecto(db, user_id, payload)


@router.put("/proyectos/{proyecto_id}", response_model=ProyectoOut, summary="Actualizar un proyecto")
def actualizar_proyecto(
    proyecto_id: UUID,
    payload: ProyectoUpdate,
    db: DbSession,
    user_id: CurrentUserId,
) -> Proyecto:
    """Actualiza los campos enviados del proyecto del usuario."""
    proyecto = crud.update_proyecto(db, proyecto_id, user_id, payload)
    if proyecto is None:
        raise _proyecto_no_encontrado()
    return proyecto


@router.delete(
    "/proyectos/{proyecto_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar un proyecto",
)
def eliminar_proyecto(proyecto_id: UUID, db: DbSession, user_id: CurrentUserId) -> None:
    """Elimina el proyecto del usuario autenticado."""
    if not crud.delete_proyecto(db, proyecto_id, user_id):
        raise _proyecto_no_encontrado()
