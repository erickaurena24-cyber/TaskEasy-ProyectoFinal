"""Configuracion de base de datos del microservicio de tareas (SQLAlchemy 2)."""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

settings = get_settings()

engine: Engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)

SessionLocal: sessionmaker[Session] = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base declarativa de los modelos del servicio de tareas."""


def get_db() -> Generator[Session, None, None]:
    """Dependencia de FastAPI que entrega una sesion por peticion."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Crea las tablas del servicio y completa el esquema existente."""
    from . import models  # noqa: F401  # registra los modelos en Base.metadata

    Base.metadata.create_all(bind=engine)
    _completar_esquema()


def _completar_esquema() -> None:
    """Agrega columnas nuevas a tablas ya creadas (create_all no las altera).

    Se ejecuta en cada arranque con sentencias idempotentes, de modo que tanto una
    base de datos nueva como una existente quedan con el mismo esquema.
    """
    sentencias: tuple[str, ...] = (
        "ALTER TABLE tareas ADD COLUMN IF NOT EXISTS proyecto_id UUID "
        "REFERENCES proyectos (id) ON DELETE SET NULL",
        "CREATE INDEX IF NOT EXISTS ix_tareas_proyecto_id ON tareas (proyecto_id)",
    )
    with engine.begin() as conexion:
        for sentencia in sentencias:
            conexion.execute(text(sentencia))
