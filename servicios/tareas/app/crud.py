"""Operaciones de acceso a datos del microservicio de tareas."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .models import Proyecto, Tarea, utcnow
from .schemas import (
    ESTADO_COMPLETADA,
    ESTADOS,
    PRIORIDADES,
    ProyectoCreate,
    ProyectoUpdate,
    TareaCreate,
    TareaUpdate,
)


def create_tarea(db: Session, user_id: UUID, data: TareaCreate) -> Tarea:
    """Crea una tarea asociada al usuario indicado."""
    tarea = Tarea(user_id=user_id, **data.model_dump())
    db.add(tarea)
    db.commit()
    db.refresh(tarea)
    return tarea


def get_tarea(db: Session, tarea_id: UUID, user_id: UUID) -> Tarea | None:
    """Devuelve la tarea si existe y pertenece al usuario."""
    stmt = select(Tarea).where(Tarea.id == tarea_id, Tarea.user_id == user_id)
    return db.execute(stmt).scalar_one_or_none()


def list_tareas(
    db: Session,
    user_id: UUID,
    estado: str | None = None,
    prioridad: str | None = None,
    categoria: str | None = None,
    vencidas: bool | None = None,
    proyecto_id: UUID | None = None,
) -> list[Tarea]:
    """Lista las tareas del usuario aplicando los filtros opcionales."""
    stmt = select(Tarea).where(Tarea.user_id == user_id)

    if estado is not None:
        stmt = stmt.where(Tarea.estado == estado)
    if prioridad is not None:
        stmt = stmt.where(Tarea.prioridad == prioridad)
    if categoria is not None:
        stmt = stmt.where(Tarea.categoria == categoria)
    if proyecto_id is not None:
        stmt = stmt.where(Tarea.proyecto_id == proyecto_id)

    ahora = utcnow()
    if vencidas is True:
        stmt = stmt.where(
            Tarea.fecha_limite.is_not(None),
            Tarea.fecha_limite < ahora,
            Tarea.estado != ESTADO_COMPLETADA,
        )
    elif vencidas is False:
        stmt = stmt.where(
            or_(
                Tarea.fecha_limite.is_(None),
                Tarea.fecha_limite >= ahora,
                Tarea.estado == ESTADO_COMPLETADA,
            )
        )

    stmt = stmt.order_by(Tarea.fecha_limite.asc().nulls_last(), Tarea.created_at.desc())
    return list(db.execute(stmt).scalars().all())


def update_tarea(db: Session, tarea_id: UUID, user_id: UUID, data: TareaUpdate) -> Tarea | None:
    """Aplica los campos enviados a la tarea del usuario."""
    tarea = get_tarea(db, tarea_id, user_id)
    if tarea is None:
        return None

    cambios = data.model_dump(exclude_unset=True)
    for campo, valor in cambios.items():
        setattr(tarea, campo, valor)

    db.commit()
    db.refresh(tarea)
    return tarea


def update_estado(db: Session, tarea_id: UUID, user_id: UUID, estado: str) -> Tarea | None:
    """Cambia unicamente el estado de la tarea del usuario."""
    tarea = get_tarea(db, tarea_id, user_id)
    if tarea is None:
        return None

    tarea.estado = estado
    db.commit()
    db.refresh(tarea)
    return tarea


def delete_tarea(db: Session, tarea_id: UUID, user_id: UUID) -> bool:
    """Elimina la tarea del usuario; devuelve False si no existe."""
    tarea = get_tarea(db, tarea_id, user_id)
    if tarea is None:
        return False

    db.delete(tarea)
    db.commit()
    return True


def resumen(db: Session, user_id: UUID) -> dict[str, Any]:
    """Agrega totales por estado, por prioridad y tareas vencidas del usuario."""
    ahora = utcnow()

    total = db.execute(
        select(func.count()).select_from(Tarea).where(Tarea.user_id == user_id)
    ).scalar_one()

    filas_estado = db.execute(
        select(Tarea.estado, func.count())
        .where(Tarea.user_id == user_id)
        .group_by(Tarea.estado)
    ).all()

    filas_prioridad = db.execute(
        select(Tarea.prioridad, func.count())
        .where(Tarea.user_id == user_id)
        .group_by(Tarea.prioridad)
    ).all()

    vencidas = db.execute(
        select(func.count())
        .select_from(Tarea)
        .where(
            Tarea.user_id == user_id,
            Tarea.fecha_limite.is_not(None),
            Tarea.fecha_limite < ahora,
            Tarea.estado != ESTADO_COMPLETADA,
        )
    ).scalar_one()

    por_estado: dict[str, int] = {estado: 0 for estado in ESTADOS}
    por_estado.update({str(k): int(v) for k, v in filas_estado})

    por_prioridad: dict[str, int] = {prioridad: 0 for prioridad in PRIORIDADES}
    por_prioridad.update({str(k): int(v) for k, v in filas_prioridad})

    return {
        "total": int(total),
        "por_estado": por_estado,
        "por_prioridad": por_prioridad,
        "vencidas": int(vencidas),
    }


# --------------------------------------------------------------------------
# Proyectos
# --------------------------------------------------------------------------
def create_proyecto(db: Session, user_id: UUID, data: ProyectoCreate) -> Proyecto:
    """Crea un proyecto asociado al usuario indicado."""
    proyecto = Proyecto(
        user_id=user_id,
        nombre=data.nombre.strip(),
        descripcion=data.descripcion.strip() if data.descripcion else None,
        color=data.color.upper(),
    )
    db.add(proyecto)
    db.commit()
    db.refresh(proyecto)
    return proyecto


def get_proyecto(db: Session, proyecto_id: UUID, user_id: UUID) -> Proyecto | None:
    """Devuelve el proyecto si existe y pertenece al usuario."""
    stmt = select(Proyecto).where(Proyecto.id == proyecto_id, Proyecto.user_id == user_id)
    return db.execute(stmt).scalar_one_or_none()


def list_proyectos(db: Session, user_id: UUID) -> list[Proyecto]:
    """Lista los proyectos del usuario, del mas reciente al mas antiguo."""
    stmt = (
        select(Proyecto)
        .where(Proyecto.user_id == user_id)
        .order_by(Proyecto.created_at.desc(), Proyecto.nombre.asc())
    )
    return list(db.execute(stmt).scalars().all())


def update_proyecto(
    db: Session,
    proyecto_id: UUID,
    user_id: UUID,
    data: ProyectoUpdate,
) -> Proyecto | None:
    """Aplica los campos enviados al proyecto del usuario."""
    proyecto = get_proyecto(db, proyecto_id, user_id)
    if proyecto is None:
        return None

    cambios = data.model_dump(exclude_unset=True)
    if "nombre" in cambios and cambios["nombre"] is not None:
        proyecto.nombre = str(cambios["nombre"]).strip()
    if "descripcion" in cambios:
        valor = cambios["descripcion"]
        proyecto.descripcion = str(valor).strip() if valor else None
    if "color" in cambios and cambios["color"] is not None:
        proyecto.color = str(cambios["color"]).upper()

    db.commit()
    db.refresh(proyecto)
    return proyecto


def delete_proyecto(db: Session, proyecto_id: UUID, user_id: UUID) -> bool:
    """Elimina el proyecto del usuario; False si no existe."""
    proyecto = get_proyecto(db, proyecto_id, user_id)
    if proyecto is None:
        return False

    db.delete(proyecto)
    db.commit()
    return True
