"""Configuracion de base de datos del microservicio de organizacion (SQLAlchemy 2)."""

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
    """Base declarativa de los modelos del servicio de organizacion."""


def get_db() -> Generator[Session, None, None]:
    """Dependencia de FastAPI que entrega una sesion por peticion."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Crea las tablas del servicio al arrancar (sin migraciones todavia)."""
    from . import models  # noqa: F401  # registra los modelos en Base.metadata

    Base.metadata.create_all(bind=engine)
