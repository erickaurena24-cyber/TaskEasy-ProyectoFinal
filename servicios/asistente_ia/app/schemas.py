"""Esquemas Pydantic v2 del microservicio asistente IA."""

from datetime import datetime, timezone
from typing import Any, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError, field_validator

PrioridadNombre = Literal["alta", "media", "baja"]
Fuente = Literal["ia", "reglas"]

RAZON_MAX: int = 300
SUBTAREA_MAX: int = 200


def normalizar_utc(valor: datetime | None) -> datetime | None:
    """Convierte una fecha a UTC aware; las fechas naive se asumen UTC."""
    if valor is None:
        return None
    if valor.tzinfo is None:
        return valor.replace(tzinfo=timezone.utc)
    return valor.astimezone(timezone.utc)


class AnalizarRequest(BaseModel):
    """Tarea a analizar."""

    titulo: str = Field(min_length=1, max_length=200)
    descripcion: str = Field(default="", max_length=5000)
    fecha_limite: datetime | None = None

    @field_validator("fecha_limite")
    @classmethod
    def _fecha_utc(cls, valor: datetime | None) -> datetime | None:
        return normalizar_utc(valor)


class AnalizarResponse(BaseModel):
    """Resultado del analisis: prioridad sugerida y complejidad."""

    prioridad_sugerida: PrioridadNombre
    razon: str
    es_compleja: bool
    fuente: Fuente


class SubtareasRequest(BaseModel):
    """Tarea que se quiere descomponer en subtareas."""

    titulo: str = Field(min_length=1, max_length=200)
    descripcion: str = Field(default="", max_length=5000)


class SubtareasResponse(BaseModel):
    """Lista de subtareas propuestas."""

    subtareas: list[str] = Field(min_length=1)
    fuente: Fuente

    @field_validator("subtareas")
    @classmethod
    def _limpiar(cls, valores: list[str]) -> list[str]:
        limpias = [str(v).strip()[:SUBTAREA_MAX] for v in valores if str(v).strip()]
        if not limpias:
            raise ValueError("La lista de subtareas no puede estar vacia")
        return limpias[:6]


class PlanItem(BaseModel):
    """Elemento del plan de reorganizacion."""

    tarea_id: UUID
    titulo: str
    prioridad: PrioridadNombre
    orden: int
    razon: str


class ReorganizarResponse(BaseModel):
    """Plan ordenado propuesto (no se persiste nada)."""

    plan: list[PlanItem]
    fuente: Fuente


# --------------------------------------------------------------------------
# Modelos internos para validar lo que devuelve el LLM
# --------------------------------------------------------------------------
class AnalizarIA(BaseModel):
    """Subconjunto validado de la respuesta del LLM en /ia/analizar."""

    prioridad_sugerida: PrioridadNombre
    razon: str = Field(min_length=1)
    es_compleja: bool = False

    @field_validator("prioridad_sugerida", mode="before")
    @classmethod
    def _normalizar_prioridad(cls, valor: Any) -> Any:
        return str(valor).strip().lower() if valor is not None else valor

    @field_validator("razon")
    @classmethod
    def _recortar_razon(cls, valor: str) -> str:
        return valor.strip()[:RAZON_MAX]


class SubtareasIA(BaseModel):
    """Subconjunto validado de la respuesta del LLM en /ia/subtareas."""

    subtareas: list[str] = Field(min_length=1)

    @field_validator("subtareas")
    @classmethod
    def _limpiar(cls, valores: list[str]) -> list[str]:
        limpias = [str(v).strip()[:SUBTAREA_MAX] for v in valores if str(v).strip()]
        if not limpias:
            raise ValueError("La lista de subtareas no puede estar vacia")
        return limpias[:6]


class PlanItemIA(BaseModel):
    """Elemento del plan devuelto por el LLM (el titulo puede venir o no)."""

    tarea_id: UUID
    prioridad: PrioridadNombre
    orden: int = 1
    razon: str = ""
    titulo: str | None = None

    @field_validator("prioridad", mode="before")
    @classmethod
    def _normalizar_prioridad(cls, valor: Any) -> Any:
        return str(valor).strip().lower() if valor is not None else valor

    @field_validator("razon")
    @classmethod
    def _recortar_razon(cls, valor: str) -> str:
        return valor.strip()[:RAZON_MAX]


class PlanIA(BaseModel):
    """Respuesta completa del LLM en /ia/reorganizar."""

    plan: list[PlanItemIA] = Field(default_factory=list)


ModeloIA = TypeVar("ModeloIA", bound=BaseModel)


def validar_ia(modelo: type[ModeloIA], datos: dict[str, Any] | None) -> ModeloIA | None:
    """Valida `datos` con el modelo indicado; None si no cumple el esquema."""
    if not datos:
        return None
    try:
        return modelo.model_validate(datos)
    except ValidationError:
        return None
