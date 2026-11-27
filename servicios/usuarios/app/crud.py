"""Operaciones de acceso a datos y utilidades de contrasena del servicio de usuarios."""

from uuid import UUID

from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Usuario
from .schemas import UsuarioCreate, UsuarioUpdate

pwd_context: CryptContext = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Devuelve el hash bcrypt de una contrasena en claro."""
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Comprueba una contrasena en claro contra su hash."""
    return pwd_context.verify(password, password_hash)


def get_by_id(db: Session, user_id: UUID) -> Usuario | None:
    """Busca un usuario por su identificador."""
    return db.get(Usuario, user_id)


def get_by_email(db: Session, email: str) -> Usuario | None:
    """Busca un usuario por email normalizado (minusculas, sin espacios)."""
    stmt = select(Usuario).where(Usuario.email == email.strip().lower())
    return db.execute(stmt).scalar_one_or_none()


def create(db: Session, data: UsuarioCreate) -> Usuario:
    """Registra un usuario nuevo con la contrasena hasheada."""
    usuario = Usuario(
        email=data.email.strip().lower(),
        nombre=data.nombre.strip(),
        password_hash=hash_password(data.password),
        activo=True,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario


def authenticate(db: Session, email: str, password: str) -> Usuario | None:
    """Valida credenciales y devuelve el usuario, o None si son incorrectas."""
    usuario = get_by_email(db, email)
    if usuario is None or not usuario.activo:
        return None
    if not verify_password(password, usuario.password_hash):
        return None
    return usuario


def list_usuarios(db: Session) -> list[Usuario]:
    """Lista los usuarios activos (endpoint interno para la vista Equipo)."""
    stmt = (
        select(Usuario)
        .where(Usuario.activo.is_(True))
        .order_by(Usuario.created_at.asc(), Usuario.nombre.asc())
    )
    return list(db.execute(stmt).scalars().all())


def update_usuario(db: Session, usuario: Usuario, data: UsuarioUpdate) -> Usuario:
    """Actualiza nombre y email del usuario autenticado."""
    usuario.nombre = data.nombre.strip()
    usuario.email = data.email.strip().lower()
    db.commit()
    db.refresh(usuario)
    return usuario


def update_password(db: Session, usuario: Usuario, password_nueva: str) -> Usuario:
    """Reemplaza el hash de la contrasena del usuario autenticado."""
    usuario.password_hash = hash_password(password_nueva)
    db.commit()
    db.refresh(usuario)
    return usuario


def update_rol(db: Session, usuario: Usuario, rol: str) -> Usuario:
    """Cambia el rol de un miembro del equipo."""
    usuario.rol = rol
    db.commit()
    db.refresh(usuario)
    return usuario
