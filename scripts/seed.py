"""Carga datos de demostracion en TaskEasy a traves del gateway nginx.

Uso:
    python scripts/seed.py
    python scripts/seed.py --url http://localhost:8080

El script es idempotente: si el usuario demo, las categorias o las tareas ya
existen, no se duplican.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

import httpx

API_POR_DEFECTO: str = os.environ.get("SEED_API_URL", "http://localhost:8080")

DEMO: dict[str, str] = {
    "nombre": "Usuario Demo",
    "email": "demo@taskeasy.local",
    "password": "demo1234",
}

CATEGORIAS: tuple[tuple[str, str], ...] = (
    ("Universidad", "#2563EB"),
    ("Trabajo", "#06B6D4"),
    ("Personal", "#10B981"),
)

# Indice del usuario en el listado -> rol de demostracion
ROLES_EQUIPO: tuple[tuple[int, str], ...] = ((0, "Administrador"), (1, "Editor"))

# Una vencida, una completada, una en proceso y prioridades repartidas.
TAREAS: tuple[dict[str, Any], ...] = (
    {
        "titulo": "Entregar proyecto final de programación",
        "descripcion": "Subir el repositorio y el informe en PDF antes de la fecha límite.",
        "prioridad": "alta",
        "estado": "pendiente",
        "categoria": "Universidad",
        "delta": timedelta(days=-2),
    },
    {
        "titulo": "Estudiar para el examen de cálculo",
        "descripcion": "Repasar derivadas e integrales del capítulo 5.",
        "prioridad": "alta",
        "estado": "en_proceso",
        "categoria": "Universidad",
        "delta": timedelta(hours=20),
    },
    {
        "titulo": "Preparar presentación de bases de datos",
        "descripcion": "Diapositivas sobre normalización y transacciones.",
        "prioridad": "media",
        "estado": "pendiente",
        "categoria": "Universidad",
        "delta": timedelta(days=5),
    },
    {
        "titulo": "Informe mensual de ventas",
        "descripcion": "Enviar el consolidado del mes al área comercial.",
        "prioridad": "alta",
        "estado": "completada",
        "categoria": "Trabajo",
        "delta": timedelta(days=-1),
    },
    {
        "titulo": "Reunión con el equipo",
        "descripcion": "Revisar el avance del sprint y bloqueos.",
        "prioridad": "media",
        "estado": "pendiente",
        "categoria": "Trabajo",
        "delta": timedelta(days=3),
    },
    {
        "titulo": "Revisar correos pendientes",
        "descripcion": "Responder los mensajes sin leer de la semana.",
        "prioridad": "baja",
        "estado": "pendiente",
        "categoria": "Trabajo",
        "delta": None,
    },
    {
        "titulo": "Comprar víveres",
        "descripcion": "Lista del súper: arroz, pasta, café y fruta.",
        "prioridad": "baja",
        "estado": "pendiente",
        "categoria": "Personal",
        "delta": None,
    },
    {
        "titulo": "Rutina de ejercicio semanal",
        "descripcion": "Tres sesiones de 30 minutos entre semana.",
        "prioridad": "baja",
        "estado": "pendiente",
        "categoria": "Personal",
        "delta": timedelta(days=7),
    },
)


# Proyectos de ejemplo (se crean despues de las tareas)
PROYECTOS: tuple[dict[str, str], ...] = (
    {
        "nombre": "TaskEasy — Proyecto final",
        "descripcion": "Aplicación web de gestión de tareas con microservicios",
        "color": "#2563EB",
    },
    {
        "nombre": "Base de datos",
        "descripcion": "Normalización y modelo entidad-relación",
        "color": "#7C3AED",
    },
    {
        "nombre": "Portafolio profesional",
        "descripcion": "Casos y proyectos para el portafolio",
        "color": "#10B981",
    },
)


def _fecha_iso(delta: timedelta | None) -> str | None:
    """Devuelve la fecha UTC (now + delta) en ISO-8601, o None."""
    if delta is None:
        return None
    return (datetime.now(timezone.utc) + delta).isoformat()


def _fallo(respuesta: httpx.Response, contexto: str) -> None:
    raise RuntimeError(f"{contexto}: HTTP {respuesta.status_code} -> {respuesta.text}")


def autenticar(cliente: httpx.Client) -> str:
    """Registra el usuario demo (o hace login si ya existe) y devuelve el token."""
    registro = cliente.post("/api/usuarios/auth/register", json=DEMO)
    if registro.status_code == 201:
        print(f"  + usuario creado: {DEMO['email']}")
    elif registro.status_code == 409:
        print(f"  = usuario ya existente: {DEMO['email']}")
    else:
        _fallo(registro, "registro de usuario demo")

    login = cliente.post(
        "/api/usuarios/auth/login",
        json={"email": DEMO["email"], "password": DEMO["password"]},
    )
    if login.status_code != 200:
        _fallo(login, "login de usuario demo")
    print("  = sesión iniciada")
    return login.json()["access_token"]


def crear_categorias(cliente: httpx.Client, cabeceras: dict[str, str]) -> int:
    """Crea las categorias que falten y devuelve cuantas se crearon."""
    respuesta = cliente.get("/api/organizacion/categorias", headers=cabeceras)
    if respuesta.status_code != 200:
        _fallo(respuesta, "listar categorías")
    existentes = {categoria["nombre"] for categoria in respuesta.json()}

    creadas = 0
    for nombre, color in CATEGORIAS:
        if nombre in existentes:
            print(f"  = categoría ya existente: {nombre}")
            continue
        alta = cliente.post(
            "/api/organizacion/categorias",
            json={"nombre": nombre, "color": color},
            headers=cabeceras,
        )
        if alta.status_code not in (201, 409):
            _fallo(alta, f"crear categoría {nombre}")
        print(f"  + categoría creada: {nombre}")
        creadas += 1
    return creadas


def crear_tareas(cliente: httpx.Client, cabeceras: dict[str, str]) -> int:
    """Crea las tareas que falten (por titulo) y devuelve cuantas se crearon."""
    respuesta = cliente.get("/api/tareas/tasks", headers=cabeceras)
    if respuesta.status_code != 200:
        _fallo(respuesta, "listar tareas")
    existentes = {tarea["titulo"] for tarea in respuesta.json()}

    creadas = 0
    for tarea in TAREAS:
        if tarea["titulo"] in existentes:
            print(f"  = tarea ya existente: {tarea['titulo']}")
            continue
        cuerpo = {
            "titulo": tarea["titulo"],
            "descripcion": tarea["descripcion"],
            "prioridad": tarea["prioridad"],
            "estado": tarea["estado"],
            "categoria": tarea["categoria"],
            "fecha_limite": _fecha_iso(tarea["delta"]),
        }
        alta = cliente.post("/api/tareas/tasks", json=cuerpo, headers=cabeceras)
        if alta.status_code not in (201, 409):
            _fallo(alta, f"crear tarea {tarea['titulo']}")
        print(f"  + tarea creada: {tarea['titulo']}")
        creadas += 1
    return creadas


def crear_proyectos(cliente: httpx.Client, cabeceras: dict[str, str]) -> int:
    """Crea los proyectos que falten (por nombre) y devuelve cuantos se crearon."""
    respuesta = cliente.get("/api/tareas/proyectos", headers=cabeceras)
    if respuesta.status_code != 200:
        _fallo(respuesta, "listar proyectos")
    existentes = {proyecto["nombre"] for proyecto in respuesta.json()}

    creados = 0
    for proyecto in PROYECTOS:
        if proyecto["nombre"] in existentes:
            print(f"  = proyecto ya existente: {proyecto['nombre']}")
            continue
        alta = cliente.post("/api/tareas/proyectos", json=proyecto, headers=cabeceras)
        if alta.status_code not in (201, 409):
            _fallo(alta, f"crear proyecto {proyecto['nombre']}")
        print(f"  + proyecto creado: {proyecto['nombre']}")
        creados += 1
    return creados


def asignar_roles(cliente: httpx.Client, cabeceras: dict[str, str]) -> int:
    """Asigna roles de demostracion: el usuario demo Administrador y el siguiente Editor."""
    respuesta = cliente.get("/api/usuarios/users", headers=cabeceras)
    if respuesta.status_code != 200:
        _fallo(respuesta, "listar usuarios")
    usuarios = respuesta.json()

    demo = next((usuario for usuario in usuarios if usuario["email"] == DEMO["email"]), None)
    ordenados = [usuario for usuario in usuarios if usuario is not demo]
    if demo is not None:
        ordenados.insert(0, demo)

    cambios = 0
    for indice, rol in ROLES_EQUIPO:
        if indice >= len(ordenados):
            continue
        usuario = ordenados[indice]
        if usuario.get("rol") == rol:
            print(f"  = rol ya asignado: {usuario['nombre']} -> {rol}")
            continue
        respuesta_rol = cliente.put(
            f"/api/usuarios/users/{usuario['id']}/rol",
            json={"rol": rol},
            headers=cabeceras,
        )
        if respuesta_rol.status_code != 200:
            _fallo(respuesta_rol, f"asignar rol {rol} a {usuario['nombre']}")
        print(f"  + rol asignado: {usuario['nombre']} -> {rol}")
        cambios += 1
    return cambios


def main(argv: Iterable[str] | None = None) -> int:
    """Punto de entrada del seed."""
    parser = argparse.ArgumentParser(description="Carga datos de demostración en TaskEasy")
    parser.add_argument(
        "--url",
        default=API_POR_DEFECTO,
        help=f"URL del gateway (default: {API_POR_DEFECTO})",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    print(f"TaskEasy · seed contra {args.url}")
    try:
        with httpx.Client(base_url=args.url, timeout=20.0) as cliente:
            token = autenticar(cliente)
            cabeceras = {"Authorization": f"Bearer {token}"}
            print("Categorías:")
            nuevas_categorias = crear_categorias(cliente, cabeceras)
            print("Tareas:")
            nuevas_tareas = crear_tareas(cliente, cabeceras)
            print("Proyectos:")
            nuevos_proyectos = crear_proyectos(cliente, cabeceras)
            print("Roles del equipo:")
            roles_cambiados = asignar_roles(cliente, cabeceras)

            resumen = cliente.get("/api/tareas/tasks/resumen", headers=cabeceras)
            if resumen.status_code == 200:
                datos = resumen.json()
                print(
                    "Resumen: total={total} · pendiente={p} · en_proceso={e} · completada={c} · vencidas={v}".format(
                        total=datos.get("total", 0),
                        p=datos.get("por_estado", {}).get("pendiente", 0),
                        e=datos.get("por_estado", {}).get("en_proceso", 0),
                        c=datos.get("por_estado", {}).get("completada", 0),
                        v=datos.get("vencidas", 0),
                    )
                )
    except httpx.HTTPError as error:
        print(f"ERROR de conexión con el gateway: {error}", file=sys.stderr)
        print("¿Está levantado el stack? Ejecuta `make up` primero.", file=sys.stderr)
        return 1
    except RuntimeError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print(
        "Listo. Categorías nuevas: {c} · Tareas nuevas: {t} · Proyectos nuevos: {p} "
        "· Roles ajustados: {r}".format(
            c=nuevas_categorias,
            t=nuevas_tareas,
            p=nuevos_proyectos,
            r=roles_cambiados,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
