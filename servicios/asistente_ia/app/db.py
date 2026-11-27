"""Configuracion de base de datos del microservicio asistente IA (SQLAlchemy 2).

El servicio no guarda datos todavia, pero se mantiene la estructura comun.
"""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine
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
    """Base declarativa del servicio (sin modelos por ahora)."""


def get_db() -> Generator[Session, None, None]:
    """Dependencia de FastAPI que entrega una sesion por peticion."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Crea tablas si existieran modelos; hoy no hay ninguno registrado."""
    Base.metadata.create_all(bind=engine)
