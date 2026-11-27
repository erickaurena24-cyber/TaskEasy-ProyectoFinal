"""Esquemas Pydantic v2 del microservicio de organizacion."""

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

PrioridadNombre = Literal["alta", "media", "baja"]

COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"
COLOR_DEFAULT = "#3B82F6"


def normalizar_utc(valor: datetime | None) -> datetime | None:
    """Convierte una fecha a UTC aware; las fechas naive se asumen UTC."""
    if valor is None:
        return None
    if valor.tzinfo is None:
        return valor.replace(tzinfo=timezone.utc)
    return valor.astimezone(timezone.utc)


class CategoriaCreate(BaseModel):
    """Datos de entrada para crear una categoria."""

    nombre: str = Field(min_length=1, max_length=80)
    color: str = Field(default=COLOR_DEFAULT, pattern=COLOR_PATTERN)


class CategoriaUpdate(BaseModel):
    """Actualizacion parcial de una categoria."""

    nombre: str | None = Field(default=None, min_length=1, max_length=80)
    color: str | None = Field(default=None, pattern=COLOR_PATTERN)


class CategoriaOut(BaseModel):
    """Representacion publica de una categoria."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nombre: str
    color: str
    created_at: datetime


class PrioridadOut(BaseModel):
    """Representacion publica de una prioridad del catalogo."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nombre: str
    orden: int


class EstadoOut(BaseModel):
    """Representacion publica de un estado del catalogo."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nombre: str
    orden: int


class ReglaSugeridaOut(BaseModel):
    """Sugerencia de prioridad calculada por las reglas simples."""

    prioridad_sugerida: PrioridadNombre
    razon: str
