"""Pruebas del microservicio de usuarios (auth + consulta interna)."""

from uuid import uuid4

import pytest
from httpx import AsyncClient

CUERPO: dict[str, str] = {
    "nombre": "Ana Torres",
    "email": "ana@taskeasy.local",
    "password": "secreto123",
}


@pytest.fixture
def servicio_nombre() -> str:
    return "usuarios"


async def test_register_ok(client: AsyncClient) -> None:
    respuesta = await client.post("/auth/register", json=CUERPO)

    assert respuesta.status_code == 201, respuesta.text
    datos = respuesta.json()
    assert datos["email"] == CUERPO["email"]
    assert datos["nombre"] == CUERPO["nombre"]
    assert datos["activo"] is True
    assert datos["id"]
    assert datos["created_at"]
    assert "password_hash" not in datos


async def test_register_duplicado(client: AsyncClient) -> None:
    assert (await client.post("/auth/register", json=CUERPO)).status_code == 201

    respuesta = await client.post("/auth/register", json={**CUERPO, "email": CUERPO["email"].upper()})

    assert respuesta.status_code == 409
    assert "registrado" in respuesta.json()["detail"]


async def test_login_ok(client: AsyncClient) -> None:
    await client.post("/auth/register", json=CUERPO)

    respuesta = await client.post(
        "/auth/login",
        json={"email": CUERPO["email"], "password": CUERPO["password"]},
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["token_type"] == "bearer"
    assert datos["access_token"]


async def test_login_credenciales_invalidas(client: AsyncClient) -> None:
    await client.post("/auth/register", json=CUERPO)

    respuesta = await client.post(
        "/auth/login",
        json={"email": CUERPO["email"], "password": "clave-equivocada"},
    )

    assert respuesta.status_code == 401


async def test_users_me_con_token(client: AsyncClient) -> None:
    await client.post("/auth/register", json=CUERPO)
    token = (
        await client.post(
            "/auth/login",
            json={"email": CUERPO["email"], "password": CUERPO["password"]},
        )
    ).json()["access_token"]

    respuesta = await client.get("/users/me", headers={"Authorization": f"Bearer {token}"})

    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["email"] == CUERPO["email"]


async def test_users_me_sin_token(client: AsyncClient) -> None:
    respuesta = await client.get("/users/me")

    assert respuesta.status_code == 401


async def test_users_por_id_interno(client: AsyncClient) -> None:
    creado = (await client.post("/auth/register", json=CUERPO)).json()

    encontrado = await client.get(f"/users/{creado['id']}")
    inexistente = await client.get(f"/users/{uuid4()}")

    assert encontrado.status_code == 200
    assert encontrado.json()["id"] == creado["id"]
    assert inexistente.status_code == 404
