"""Acceso a datos y reglas de sugerencia del microservicio de organizacion."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import Categoria, Estado, Prioridad, utcnow
from .schemas import CategoriaCreate, CategoriaUpdate, ReglaSugeridaOut, normalizar_utc

# --- Valores por defecto de los catalogos (seed perezoso) ---
PRIORIDADES_DEFAULT: tuple[tuple[str, int], ...] = (("alta", 1), ("media", 2), ("baja", 3))
ESTADOS_DEFAULT: tuple[tuple[str, int], ...] = (
    ("pendiente", 1),
    ("en_proceso", 2),
    ("completada", 3),
)
CATEGORIAS_DEFAULT: tuple[tuple[str, str], ...] = (
    ("Personal", "#10B981"),
    ("Trabajo", "#3B82F6"),
    ("Universidad", "#8B5CF6"),
)

# --- Reglas simples de sugerencia de prioridad ---
PALABRAS_CLAVE: tuple[str, ...] = ("examen", "entrega", "proyecto", "final", "urgente")
VENTANA_URGENTE: timedelta = timedelta(hours=48)
VENTANA_SEMANA: timedelta = timedelta(days=7)


# --------------------------------------------------------------------------
# Catalogos por usuario
# --------------------------------------------------------------------------
def get_or_seed_prioridades(db: Session, user_id: UUID) -> list[Prioridad]:
    """Devuelve las prioridades del usuario; si no tiene, crea las por defecto."""
    prioridades = list_prioridades(db, user_id)
    if prioridades:
        return prioridades

    db.add_all(
        [
            Prioridad(user_id=user_id, nombre=nombre, orden=orden)
            for nombre, orden in PRIORIDADES_DEFAULT
        ]
    )
    try:
        db.commit()
    except IntegrityError:
        # Otra peticion simultanea ya hizo el seed.
        db.rollback()
    return list_prioridades(db, user_id)


def get_or_seed_estados(db: Session, user_id: UUID) -> list[Estado]:
    """Devuelve los estados del usuario; si no tiene, crea los por defecto."""
    estados = list_estados(db, user_id)
    if estados:
        return estados

    db.add_all(
        [Estado(user_id=user_id, nombre=nombre, orden=orden) for nombre, orden in ESTADOS_DEFAULT]
    )
    try:
        db.commit()
    except IntegrityError:
        # Otra peticion simultanea ya hizo el seed.
        db.rollback()
    return list_estados(db, user_id)


def list_prioridades(db: Session, user_id: UUID) -> list[Prioridad]:
    """Lista las prioridades del usuario ordenadas por `orden`."""
    stmt = (
        select(Prioridad)
        .where(Prioridad.user_id == user_id)
        .order_by(Prioridad.orden.asc(), Prioridad.nombre.asc())
    )
    return list(db.execute(stmt).scalars().all())


def list_estados(db: Session, user_id: UUID) -> list[Estado]:
    """Lista los estados del usuario ordenados por `orden`."""
    stmt = (
        select(Estado)
        .where(Estado.user_id == user_id)
        .order_by(Estado.orden.asc(), Estado.nombre.asc())
    )
    return list(db.execute(stmt).scalars().all())


# --------------------------------------------------------------------------
# Categorias
# --------------------------------------------------------------------------
def list_categorias(db: Session, user_id: UUID) -> list[Categoria]:
    """Lista las categorias del usuario (vacio si aun no creo ninguna)."""
    stmt = (
        select(Categoria)
        .where(Categoria.user_id == user_id)
        .order_by(Categoria.nombre.asc())
    )
    return list(db.execute(stmt).scalars().all())


def get_or_seed_categorias(db: Session, user_id: UUID) -> list[Categoria]:
    """Devuelve las categorias del usuario; si no tiene ninguna, crea las 3 por defecto."""
    categorias = list_categorias(db, user_id)
    if categorias:
        return categorias

    db.add_all(
        [
            Categoria(user_id=user_id, nombre=nombre, color=color)
            for nombre, color in CATEGORIAS_DEFAULT
        ]
    )
    try:
        db.commit()
    except IntegrityError:
        # Otra peticion simultanea ya hizo el seed.
        db.rollback()
    return list_categorias(db, user_id)


def get_categoria(db: Session, categoria_id: UUID, user_id: UUID) -> Categoria | None:
    """Devuelve la categoria si existe y pertenece al usuario."""
    stmt = select(Categoria).where(Categoria.id == categoria_id, Categoria.user_id == user_id)
    return db.execute(stmt).scalar_one_or_none()


def get_categoria_por_nombre(db: Session, user_id: UUID, nombre: str) -> Categoria | None:
    """Busca una categoria del usuario por nombre (sin distinguir mayusculas)."""
    stmt = select(Categoria).where(
        Categoria.user_id == user_id,
        func.lower(Categoria.nombre) == nombre.strip().lower(),
    )
    return db.execute(stmt).scalar_one_or_none()


def create_categoria(db: Session, user_id: UUID, data: CategoriaCreate) -> Categoria:
    """Crea una categoria para el usuario."""
    categoria = Categoria(
        user_id=user_id,
        nombre=data.nombre.strip(),
        color=data.color.upper(),
    )
    db.add(categoria)
    db.commit()
    db.refresh(categoria)
    return categoria


def update_categoria(
    db: Session,
    categoria_id: UUID,
    user_id: UUID,
    data: CategoriaUpdate,
) -> Categoria | None:
    """Aplica los campos enviados a la categoria del usuario."""
    categoria = get_categoria(db, categoria_id, user_id)
    if categoria is None:
        return None

    cambios = data.model_dump(exclude_unset=True)
    if "nombre" in cambios and cambios["nombre"] is not None:
        categoria.nombre = str(cambios["nombre"]).strip()
    if "color" in cambios and cambios["color"] is not None:
        categoria.color = str(cambios["color"]).upper()

    db.commit()
    db.refresh(categoria)
    return categoria


def delete_categoria(db: Session, categoria_id: UUID, user_id: UUID) -> bool:
    """Elimina la categoria del usuario; False si no existe."""
    categoria = get_categoria(db, categoria_id, user_id)
    if categoria is None:
        return False

    db.delete(categoria)
    db.commit()
    return True


# --------------------------------------------------------------------------
# Reglas de sugerencia
# --------------------------------------------------------------------------
def sugerir_prioridad(
    titulo: str | None = None,
    descripcion: str | None = None,
    fecha_limite: datetime | None = None,
) -> ReglaSugeridaOut:
    """Aplica las reglas simples en orden y devuelve la primera que coincida."""
    ahora = utcnow()
    limite = normalizar_utc(fecha_limite)

    if limite is not None and limite < ahora + VENTANA_URGENTE:
        return ReglaSugeridaOut(
            prioridad_sugerida="alta",
            razon="vence en menos de 48 horas",
        )

    texto = f"{titulo or ''} {descripcion or ''}".lower()
    if any(palabra in texto for palabra in PALABRAS_CLAVE):
        return ReglaSugeridaOut(
            prioridad_sugerida="alta",
            razon="palabra clave detectada",
        )

    if limite is not None and limite < ahora + VENTANA_SEMANA:
        return ReglaSugeridaOut(
            prioridad_sugerida="media",
            razon="vence esta semana",
        )

    return ReglaSugeridaOut(
        prioridad_sugerida="baja",
        razon="sin urgencia detectada",
    )
