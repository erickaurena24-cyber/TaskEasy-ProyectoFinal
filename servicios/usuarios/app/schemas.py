"""Esquemas Pydantic v2 del microservicio de usuarios."""

import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

# `EmailStr` (email-validator) rechaza los dominios de uso especial como `.local`,
# pero las cuentas de demostracion de TaskEasy usan `demo@taskeasy.local`.
# Se valida con un patron laxo para que el registro siga siendo estricto en lo
# basico (usuario@dominio.tld, sin espacios) sin rechazar esos dominios.
PATRON_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
EMAIL_MAX_LARGO = 254


def _validar_email(valor: str) -> str:
    """Valida y normaliza (minusculas) el email, admitiendo dominios reservados."""
    limpio = valor.strip()
    if len(limpio) > EMAIL_MAX_LARGO or not PATRON_EMAIL.match(limpio):
        raise ValueError("El email no tiene un formato valido")
    return limpio.lower()


EmailLaxo = Annotated[str, AfterValidator(_validar_email)]

Rol = Literal["Administrador", "Editor", "Miembro"]
ROLES: tuple[Rol, ...] = ("Administrador", "Editor", "Miembro")


class UsuarioCreate(BaseModel):
    """Datos de entrada para el registro de un usuario."""

    email: EmailLaxo
    password: str = Field(min_length=8, max_length=128)
    nombre: str = Field(min_length=1, max_length=120)


class UsuarioLogin(BaseModel):
    """Credenciales de inicio de sesion."""

    email: EmailLaxo
    password: str = Field(min_length=1, max_length=128)


class UsuarioOut(BaseModel):
    """Representacion publica de un usuario (nunca expone password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailLaxo
    nombre: str
    activo: bool
    rol: Rol
    created_at: datetime


class TokenOut(BaseModel):
    """Token de acceso devuelto por el login."""

    access_token: str
    token_type: str = "bearer"


class UsuarioUpdate(BaseModel):
    """Datos editables del perfil del usuario autenticado."""

    nombre: str = Field(min_length=1, max_length=120)
    email: EmailLaxo


class RolUpdate(BaseModel):
    """Cambio de rol de un miembro del equipo."""

    rol: Rol


class PasswordUpdate(BaseModel):
    """Cambio de contrasena del usuario autenticado."""

    password_actual: str = Field(min_length=1, max_length=128)
    password_nueva: str = Field(min_length=8, max_length=128)


class MensajeOut(BaseModel):
    """Respuesta simple con un mensaje de confirmacion."""

    msg: str


class UsuarioResumen(BaseModel):
    """Datos minimos de un usuario para el listado interno (vista Equipo)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nombre: str
    email: EmailLaxo
    rol: Rol
