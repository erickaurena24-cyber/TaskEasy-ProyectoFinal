"""Modelos SQLAlchemy 2 del microservicio de organizacion (catalogos por usuario)."""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Integer, String, UniqueConstraint, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    """Fecha/hora actual en UTC (aware)."""
    return datetime.now(timezone.utc)


class CatalogoBase(Base):
    """Columnas comunes a los catalogos (categorias, prioridades, estados)."""

    __abstract__ = True

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), index=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )


class Categoria(CatalogoBase):
    """Categoria creada por el usuario."""

    __tablename__ = "categorias"
    __table_args__ = (UniqueConstraint("user_id", "nombre", name="uq_categorias_user_nombre"),)

    color: Mapped[str] = mapped_column(
        String(7), nullable=False, default="#3B82F6", server_default=text("'#3B82F6'")
    )

    def __repr__(self) -> str:
        return f"<Categoria id={self.id} nombre={self.nombre}>"


class Prioridad(CatalogoBase):
    """Prioridad del catalogo del usuario (alta, media, baja por defecto)."""

    __tablename__ = "prioridades"
    __table_args__ = (UniqueConstraint("user_id", "nombre", name="uq_prioridades_user_nombre"),)

    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))

    def __repr__(self) -> str:
        return f"<Prioridad id={self.id} nombre={self.nombre} orden={self.orden}>"


class Estado(CatalogoBase):
    """Estado del catalogo del usuario (pendiente, en_proceso, completada por defecto)."""

    __tablename__ = "estados"
    __table_args__ = (UniqueConstraint("user_id", "nombre", name="uq_estados_user_nombre"),)

    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))

    def __repr__(self) -> str:
        return f"<Estado id={self.id} nombre={self.nombre} orden={self.orden}>"
