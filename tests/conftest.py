"""Fixtures compartidas de la suite de pruebas de TaskEasy.

Cada microservicio vive en su propio directorio y su paquete `app` usa imports
relativos, por lo que no pueden convivir bajo el mismo nombre de modulo: aqui se
carga cada uno con un nombre unico (`usuarios_app`, `tareas_app`, ...).

La base de datos se sustituye por SQLite en memoria (override de `get_db`) y se
usa `httpx.ASGITransport`, que no ejecuta el lifespan (asi `create_all` no toca
PostgreSQL).
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.util
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, AsyncIterator, Callable, Iterator
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from jose import jwt
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

RAIZ = Path(__file__).resolve().parents[1]
DIR_SERVICIOS = RAIZ / "servicios"

PAQUETES: dict[str, str] = {
    "usuarios": "usuarios_app",
    "tareas": "tareas_app",
    "organizacion": "organizacion_app",
    "asistente_ia": "asistente_ia_app",
}

# Debe fijarse ANTES de importar las apps: config.py lee el entorno al importarse.
ENTORNO_PRUEBAS: dict[str, str] = {
    "POSTGRES_USER": "test",
    "POSTGRES_PASSWORD": "test",
    "POSTGRES_HOST": "localhost",
    "POSTGRES_PORT": "5432",
    "POSTGRES_DB_USUARIOS": "test_usuarios",
    "POSTGRES_DB_TAREAS": "test_tareas",
    "POSTGRES_DB_ORGANIZACION": "test_organizacion",
    "POSTGRES_DB_IA": "test_ia",
    "JWT_SECRET": "secreto-de-pruebas",
    "JWT_ALGORITHM": "HS256",
    "JWT_EXPIRE_MINUTES": "60",
    "IA_API_KEY": "",
    "IA_BASE_URL": "http://localhost:9/v1",
    "IA_MODEL": "modelo-de-pruebas",
    "IA_TIMEOUT_SECONDS": "2",
    "TAREAS_URL": "http://localhost:9",
    "CACHE_TTL_SECONDS": "300",
}

os.environ.update(ENTORNO_PRUEBAS)

DATOS_DEMO: dict[str, str] = {
    "nombre": "Usuario Demo",
    "email": "demo@taskeasy.local",
    "password": "demo1234",
}

_SERVICIOS_CARGADOS: dict[str, SimpleNamespace] = {}


# --------------------------------------------------------------------------
# Carga de las aplicaciones
# --------------------------------------------------------------------------
def _importar_opcional(nombre_modulo: str) -> Any | None:
    """Importa un submodulo del paquete o devuelve None si no existe."""
    try:
        return importlib.import_module(nombre_modulo)
    except ModuleNotFoundError:
        return None


def cargar_servicio(nombre: str) -> SimpleNamespace:
    """Importa (una sola vez) el paquete app/ del servicio con nombre unico."""
    if nombre in _SERVICIOS_CARGADOS:
        return _SERVICIOS_CARGADOS[nombre]
    if nombre not in PAQUETES:
        raise ValueError(f"Servicio desconocido: {nombre}")

    paquete = PAQUETES[nombre]
    ruta_app = DIR_SERVICIOS / nombre / "app"
    if not ruta_app.is_dir():
        raise FileNotFoundError(f"No existe el paquete del servicio: {ruta_app}")

    spec = importlib.util.spec_from_file_location(
        paquete,
        ruta_app / "__init__.py",
        submodule_search_locations=[str(ruta_app)],
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"No se pudo crear el modulo para {ruta_app}")

    modulo = importlib.util.module_from_spec(spec)
    sys.modules[paquete] = modulo
    spec.loader.exec_module(modulo)

    servicio = SimpleNamespace(
        nombre=nombre,
        paquete=paquete,
        main=importlib.import_module(f"{paquete}.main"),
        db=importlib.import_module(f"{paquete}.db"),
        routes=_importar_opcional(f"{paquete}.routes"),
        models=_importar_opcional(f"{paquete}.models"),
        crud=_importar_opcional(f"{paquete}.crud"),
    )
    _SERVICIOS_CARGADOS[nombre] = servicio
    return servicio


# --------------------------------------------------------------------------
# Base de datos de pruebas
# --------------------------------------------------------------------------
def _motor_sqlite() -> Engine:
    """Motor SQLite en memoria compartido por una sola conexion."""
    return create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )


def _override_get_db(servicio: SimpleNamespace, motor: Engine) -> Callable[[], Iterator[Session]]:
    """Crea las tablas y devuelve un reemplazo de la dependencia get_db."""
    if servicio.models is not None:
        servicio.db.Base.metadata.create_all(bind=motor)

    sesiones: sessionmaker[Session] = sessionmaker(
        bind=motor,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )

    def get_db_override() -> Iterator[Session]:
        sesion = sesiones()
        try:
            yield sesion
        finally:
            sesion.close()

    return get_db_override


@contextlib.contextmanager
def _dependencia_parcheada(
    app: Any,
    get_db: Callable[..., Any],
    override: Callable[..., Any],
) -> Iterator[None]:
    """Instala el override de get_db restaurando el valor previo al salir."""
    previo = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override
    try:
        yield
    finally:
        if previo is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previo


# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------
@pytest.fixture
def servicio_nombre() -> str:
    """Servicio bajo prueba; cada modulo de test lo sobrescribe."""
    return "usuarios"


@pytest.fixture
def servicio(servicio_nombre: str) -> SimpleNamespace:
    """Modulos importados del servicio bajo prueba."""
    return cargar_servicio(servicio_nombre)


@pytest.fixture
async def client(servicio: SimpleNamespace) -> AsyncIterator[AsyncClient]:
    """httpx.AsyncClient contra la app ASGI del servicio, con SQLite en memoria."""
    motor = _motor_sqlite()
    override = _override_get_db(servicio, motor)
    app = servicio.main.app

    with _dependencia_parcheada(app, servicio.db.get_db, override):
        transporte = ASGITransport(app=app)
        async with AsyncClient(transport=transporte, base_url="http://test") as cliente:
            yield cliente

    motor.dispose()


@pytest.fixture
async def usuario_demo() -> dict[str, Any]:
    """Registra el usuario demo via HTTP y devuelve su token y su id."""
    usuarios = cargar_servicio("usuarios")
    motor = _motor_sqlite()
    override = _override_get_db(usuarios, motor)
    app = usuarios.main.app

    datos: dict[str, Any] = {}
    with _dependencia_parcheada(app, usuarios.db.get_db, override):
        transporte = ASGITransport(app=app)
        async with AsyncClient(transport=transporte, base_url="http://test") as cliente:
            registro = await cliente.post(
                "/auth/register",
                json={
                    "nombre": DATOS_DEMO["nombre"],
                    "email": DATOS_DEMO["email"],
                    "password": DATOS_DEMO["password"],
                },
            )
            assert registro.status_code == 201, registro.text

            login = await cliente.post(
                "/auth/login",
                json={"email": DATOS_DEMO["email"], "password": DATOS_DEMO["password"]},
            )
            assert login.status_code == 200, login.text

            datos = {
                "token": login.json()["access_token"],
                "user_id": registro.json()["id"],
                "email": DATOS_DEMO["email"],
            }

    motor.dispose()
    return datos


@pytest.fixture
async def auth_headers(usuario_demo: dict[str, Any]) -> dict[str, str]:
    """Cabecera Authorization con el token del usuario demo."""
    return {"Authorization": f"Bearer {usuario_demo['token']}"}


@pytest.fixture
def token_jwt() -> Callable[..., str]:
    """Fabrica tokens JWT validos para cualquier user_id (util para 'otro usuario')."""

    def _crear(user_id: UUID | None = None) -> str:
        ahora = datetime.now(timezone.utc)
        payload = {
            "sub": str(user_id or uuid4()),
            "iat": ahora,
            "exp": ahora + timedelta(minutes=30),
        }
        return jwt.encode(
            payload,
            ENTORNO_PRUEBAS["JWT_SECRET"],
            algorithm=ENTORNO_PRUEBAS["JWT_ALGORITHM"],
        )

    return _crear
