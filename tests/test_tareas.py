"""Pruebas del microservicio de tareas (CRUD autenticado con Bearer)."""

from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

TAREA: dict[str, Any] = {
    "titulo": "Estudiar cálculo",
    "descripcion": "Capítulo 3 del libro",
    "prioridad": "alta",
    "estado": "pendiente",
    "categoria": "Universidad",
}


@pytest.fixture
def servicio_nombre() -> str:
    return "tareas"


async def test_crear_tarea(
    client: AsyncClient,
    auth_headers: dict[str, str],
    usuario_demo: dict[str, Any],
) -> None:
    respuesta = await client.post("/tasks", json=TAREA, headers=auth_headers)

    assert respuesta.status_code == 201, respuesta.text
    datos = respuesta.json()
    assert datos["titulo"] == TAREA["titulo"]
    assert datos["prioridad"] == "alta"
    assert datos["estado"] == "pendiente"
    assert datos["categoria"] == "Universidad"
    assert datos["user_id"] == usuario_demo["user_id"]
    assert datos["created_at"]
    assert datos["updated_at"]


async def test_listar_tareas_con_filtros(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    await client.post("/tasks", json=TAREA, headers=auth_headers)
    await client.post("/tasks", json={**TAREA, "titulo": "Pagar renta", "prioridad": "baja"}, headers=auth_headers)

    todas = await client.get("/tasks", headers=auth_headers)
    altas = await client.get("/tasks", params={"prioridad": "alta"}, headers=auth_headers)
    resumen = await client.get("/tasks/resumen", headers=auth_headers)

    assert todas.status_code == 200
    assert len(todas.json()) == 2
    assert [t["titulo"] for t in altas.json()] == [TAREA["titulo"]]
    assert resumen.status_code == 200
    assert resumen.json()["total"] == 2
    assert resumen.json()["por_estado"]["pendiente"] == 2


async def test_obtener_tarea_ajena_da_404(
    client: AsyncClient,
    auth_headers: dict[str, str],
    token_jwt: Any,
) -> None:
    creada = (await client.post("/tasks", json=TAREA, headers=auth_headers)).json()
    otro_usuario = {"Authorization": f"Bearer {token_jwt()}"}

    ajena = await client.get(f"/tasks/{creada['id']}", headers=otro_usuario)
    propia = await client.get(f"/tasks/{creada['id']}", headers=auth_headers)

    assert ajena.status_code == 404
    assert propia.status_code == 200
    assert propia.json()["id"] == creada["id"]


async def test_actualizar_tarea(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    creada = (await client.post("/tasks", json=TAREA, headers=auth_headers)).json()

    respuesta = await client.put(
        f"/tasks/{creada['id']}",
        json={"titulo": "Estudiar cálculo integral", "prioridad": "media"},
        headers=auth_headers,
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["titulo"] == "Estudiar cálculo integral"
    assert datos["prioridad"] == "media"
    # PUT parcial: lo no enviado se conserva.
    assert datos["categoria"] == "Universidad"
    assert datos["estado"] == "pendiente"


async def test_cambiar_estado(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    creada = (await client.post("/tasks", json=TAREA, headers=auth_headers)).json()

    completada = await client.patch(
        f"/tasks/{creada['id']}/estado",
        json={"estado": "completada"},
        headers=auth_headers,
    )
    invalido = await client.patch(
        f"/tasks/{creada['id']}/estado",
        json={"estado": "archivada"},
        headers=auth_headers,
    )

    assert completada.status_code == 200
    assert completada.json()["estado"] == "completada"
    assert invalido.status_code == 422


async def test_eliminar_tarea(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    creada = (await client.post("/tasks", json=TAREA, headers=auth_headers)).json()

    respuesta = await client.delete(f"/tasks/{creada['id']}", headers=auth_headers)
    posterior = await client.get(f"/tasks/{creada['id']}", headers=auth_headers)

    assert respuesta.status_code == 204
    assert respuesta.content == b""
    assert posterior.status_code == 404


async def test_tareas_sin_token(client: AsyncClient) -> None:
    respuesta = await client.get("/tasks")

    assert respuesta.status_code == 401


async def test_tarea_inexistente_da_404(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    assert (await client.get(f"/tasks/{uuid4()}", headers=auth_headers)).status_code == 404
