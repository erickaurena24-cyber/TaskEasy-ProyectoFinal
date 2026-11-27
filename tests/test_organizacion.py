"""Pruebas del microservicio de organizacion (catalogos y reglas)."""

from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient


@pytest.fixture
def servicio_nombre() -> str:
    return "organizacion"


async def test_prioridades_seed_por_defecto(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    respuesta = await client.get("/prioridades", headers=auth_headers)

    assert respuesta.status_code == 200, respuesta.text
    prioridades = respuesta.json()
    assert [p["nombre"] for p in prioridades] == ["alta", "media", "baja"]
    assert [p["orden"] for p in prioridades] == [1, 2, 3]


async def test_estados_seed_por_defecto(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    respuesta = await client.get("/estados", headers=auth_headers)

    assert respuesta.status_code == 200, respuesta.text
    estados = respuesta.json()
    assert [e["nombre"] for e in estados] == ["pendiente", "en_proceso", "completada"]
    assert [e["orden"] for e in estados] == [1, 2, 3]


async def test_categorias_seed_perezoso(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    primera = await client.get("/categorias", headers=auth_headers)
    segunda = await client.get("/categorias", headers=auth_headers)

    assert primera.status_code == 200, primera.text
    categorias = primera.json()
    assert [c["nombre"] for c in categorias] == ["Personal", "Trabajo", "Universidad"]
    assert [c["color"] for c in categorias] == ["#10B981", "#3B82F6", "#8B5CF6"]
    # El seed es perezoso pero idempotente: el segundo GET no duplica nada.
    assert len(segunda.json()) == 3


async def test_crear_y_duplicar_categoria(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    creada = await client.post(
        "/categorias",
        json={"nombre": "Universidad", "color": "#3B82F6"},
        headers=auth_headers,
    )
    duplicada = await client.post(
        "/categorias",
        json={"nombre": "universidad"},
        headers=auth_headers,
    )
    listado = await client.get("/categorias", headers=auth_headers)

    assert creada.status_code == 201, creada.text
    datos = creada.json()
    assert datos["nombre"] == "Universidad"
    assert datos["color"] == "#3B82F6"
    assert datos["created_at"]
    assert duplicada.status_code == 409
    assert [c["nombre"] for c in listado.json()] == ["Universidad"]


async def test_color_invalido_da_422(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    respuesta = await client.post(
        "/categorias",
        json={"nombre": "Sin color válido", "color": "azul"},
        headers=auth_headers,
    )

    assert respuesta.status_code == 422


async def test_reglas_vence_en_menos_de_48h(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    fecha = (datetime.now(timezone.utc) + timedelta(hours=6)).isoformat()

    respuesta = await client.get(
        "/reglas",
        params={"titulo": "Entregar reporte", "fecha_limite": fecha},
        headers=auth_headers,
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["prioridad_sugerida"] == "alta"
    assert "48" in datos["razon"]


async def test_reglas_palabra_clave_y_sin_urgencia(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    por_palabra = await client.get(
        "/reglas",
        params={"titulo": "Preparar examen final"},
        headers=auth_headers,
    )
    sin_urgencia = await client.get(
        "/reglas",
        params={"titulo": "Ordenar el escritorio"},
        headers=auth_headers,
    )

    assert por_palabra.json()["prioridad_sugerida"] == "alta"
    assert "palabra" in por_palabra.json()["razon"].lower()
    assert sin_urgencia.json()["prioridad_sugerida"] == "baja"


async def test_organizacion_sin_token(client: AsyncClient) -> None:
    assert (await client.get("/prioridades")).status_code == 401
