"""Esquemas Pydantic v2 del microservicio de tareas."""

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

Prioridad = Literal["alta", "media", "baja"]
Estado = Literal["pendiente", "en_proceso", "completada"]

PRIORIDADES: tuple[Prioridad, ...] = ("alta", "media", "baja")
ESTADOS: tuple[Estado, ...] = ("pendiente", "en_proceso", "completada")

ESTADO_COMPLETADA: Estado = "completada"


def normalizar_utc(valor: datetime | None) -> datetime | None:
    """Convierte una fecha a UTC aware; las fechas naive se asumen UTC."""
    if valor is None:
        return None
    if valor.tzinfo is None:
        return valor.replace(tzinfo=timezone.utc)
    return valor.astimezone(timezone.utc)


class TareaCreate(BaseModel):
    """Datos de entrada para crear una tarea."""

    titulo: str = Field(min_length=1, max_length=200)
    descripcion: str | None = Field(default=None, max_length=5000)
    prioridad: Prioridad = "media"
    estado: Estado = "pendiente"
    categoria: str | None = Field(default=None, max_length=80)
    proyecto_id: UUID | None = None
    fecha_limite: datetime | None = None

    @field_validator("fecha_limite")
    @classmethod
    def _fecha_utc(cls, valor: datetime | None) -> datetime | None:
        return normalizar_utc(valor)


class TareaUpdate(BaseModel):
    """Actualizacion parcial; solo se aplican los campos enviados."""

    titulo: str | None = Field(default=None, min_length=1, max_length=200)
    descripcion: str | None = Field(default=None, max_length=5000)
    prioridad: Prioridad | None = None
    estado: Estado | None = None
    categoria: str | None = Field(default=None, max_length=80)
    proyecto_id: UUID | None = None
    fecha_limite: datetime | None = None

    @field_validator("fecha_limite")
    @classmethod
    def _fecha_utc(cls, valor: datetime | None) -> datetime | None:
        return normalizar_utc(valor)


class TareaEstadoUpdate(BaseModel):
    """Cambio de estado de una tarea."""

    estado: Estado


class TareaOut(BaseModel):
    """Representacion publica de una tarea."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    titulo: str
    descripcion: str | None
    prioridad: Prioridad
    estado: Estado
    categoria: str | None
    proyecto_id: UUID | None
    fecha_limite: datetime | None
    created_at: datetime
    updated_at: datetime


class ResumenOut(BaseModel):
    """Resumen agregado de las tareas del usuario autenticado."""

    total: int
    por_estado: dict[str, int]
    por_prioridad: dict[str, int]
    vencidas: int


# --------------------------------------------------------------------------
# Proyectos
# --------------------------------------------------------------------------
COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"
COLOR_DEFAULT = "#2563EB"


class ProyectoCreate(BaseModel):
    """Datos de entrada para crear un proyecto."""

    nombre: str = Field(min_length=1, max_length=120)
    descripcion: str | None = Field(default=None, max_length=2000)
    color: str = Field(default=COLOR_DEFAULT, pattern=COLOR_PATTERN)


class ProyectoUpdate(BaseModel):
    """Actualizacion parcial de un proyecto."""

    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    descripcion: str | None = Field(default=None, max_length=2000)
    color: str | None = Field(default=None, pattern=COLOR_PATTERN)


class ProyectoOut(BaseModel):
    """Representacion publica de un proyecto."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nombre: str
    descripcion: str | None
    color: str
    created_at: datetime
