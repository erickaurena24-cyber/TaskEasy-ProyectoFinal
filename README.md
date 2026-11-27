# TaskEasy

Aplicación web de gestión de tareas basada en **microservicios**, con un asistente de IA que
sugiere prioridades, divide tareas complejas en subtareas y propone un plan de trabajo diario.

- **Backend:** Python 3.11 · FastAPI · SQLAlchemy 2 · Pydantic v2 · PostgreSQL 16
- **Frontend:** HTML5 + CSS3 + JavaScript ES2020 vanilla (sin frameworks ni build)
- **Infraestructura:** Docker · Docker Compose · nginx como gateway y servidor de estáticos
- **IA:** API externa compatible con OpenAI `chat/completions`, con **fallback por reglas locales**

---

## 1. Arquitectura

```
                                ┌──────────────────────────────────────┐
   Navegador (HTML/CSS/JS) ────▶│  nginx :8080                         │
                                │  · sirve la SPA (login/register/app) │
                                │  · gateway /api/<servicio>/*         │
                                └───────────────┬──────────────────────┘
                                                │  (elimina el prefijo /api/<servicio>/)
             ┌──────────────┬───────────────────┴───────────────┬────────────────────┐
             ▼              ▼                                   ▼                    ▼
      ┌─────────────┐ ┌─────────────┐                    ┌──────────────┐    ┌────────────────┐
      │ usuarios    │ │ tareas      │                    │ organizacion │    │ asistente_ia   │
      │ :8001       │ │ :8002       │◀── HTTP GET /tasks │ :8003        │    │ :8004          │
      │ auth + JWT  │ │ CRUD tareas │    (Bearer usuario)│ catálogos +  │    │ IA + fallback  │
      └──────┬──────┘ └──────┬──────┘                    │ reglas       │    │ por reglas     │
             │               │                           └──────┬───────┘    └───────┬────────┘
             ▼               ▼                                  ▼                    ▼
      taskeasy_usuarios  taskeasy_tareas            taskeasy_organizacion   taskeasy_ia
             └───────────────┴──────────── PostgreSQL :5432 (4 bases) ───────────────┘
```

Cada microservicio tiene su **propia base de datos** y valida el JWT por su cuenta: el token
HS256 firmado con `JWT_SECRET` lleva el UUID del usuario en el claim `sub`, así que no hay
llamadas de validación entre servicios. El único servicio que se comunica por HTTP con otro es
`asistente_ia`, que reenvía el `Bearer` del usuario a `tareas` para leer sus tareas.

### Estructura del repositorio

```
proyecto2/
├── docker-compose.yml        # postgres + 4 microservicios + nginx
├── Dockerfile                # genérico, reutilizado por los 4 servicios
├── Makefile                  # up / down / logs / rebuild / health / test / seed
├── nginx/nginx.conf          # upstreams /api/* + SPA estática
├── db/init/                  # creación de las 4 bases de datos
├── frontend/                 # login.html, register.html, index.html, app.js, styles.css
├── servicios/
│   ├── usuarios/             # app/: main, config, db, models, schemas, crud, routes
│   ├── tareas/
│   ├── organizacion/
│   └── asistente_ia/         # app/: + security.py, ia_client.py
├── scripts/seed.py           # datos de demostración (idempotente)
└── tests/                    # pytest + httpx (SQLite en memoria)
```

---

## 2. Requisitos

- Docker Desktop (o Docker Engine + Compose v2)
- GNU Make (Linux/macOS; en Windows con WSL o Git Bash)
- Python 3.11+ (solo para ejecutar el seed y los tests fuera de Docker)

---

## 3. Puesta en marcha

```bash
# 1) Variables de entorno (crea .env a partir de .env.example)
make env            # o: cp .env.example .env

# 2) Levantar el stack completo (build + start)
make up

# 3) Comprobar la salud de los 4 servicios a través del gateway
make health

# 4) Cargar datos de demostración (usuario demo, 3 categorías, 8 tareas)
python scripts/seed.py        # equivale a: make seed
```

Abrir **http://localhost:8080** → landing page pública; el botón «Iniciar sesión» lleva a `/login.html`.

| Recurso   | URL                                  |
|-----------|--------------------------------------|
| Frontend  | http://localhost:8080                |
| Gateway   | http://localhost:8080/health         |
| Usuarios  | http://localhost:8001/docs           |
| Tareas    | http://localhost:8002/docs           |
| Organización | http://localhost:8003/docs        |
| Asistente IA | http://localhost:8004/docs        |

Otros comandos útiles:

```bash
make logs      # logs en vivo de todos los contenedores
make ps        # estado de los contenedores
make down      # detener (conserva datos)
make clean     # detener y borrar volúmenes (destruye datos)
make rebuild   # reconstruir imágenes sin caché
```

> Tras reconstruir un microservicio, nginx conserva las IPs antiguas de los upstreams: ejecuta
> `docker compose restart nginx` para que el gateway vuelva a resolverlas.

---

## 4. Tests

La suite usa **pytest + httpx** (`AsyncClient` sobre `ASGITransport`) con **SQLite en memoria**,
sin contenedores: cada servicio se carga como paquete independiente y se sustituye `get_db`.

```bash
make test      # instala tests/requirements-dev.txt y ejecuta pytest
# o bien:
python -m pip install -r tests/requirements-dev.txt
python -m pytest -v
```

Cobertura actual: usuarios (registro/login/401/409), tareas (CRUD, filtros, resumen, aislamiento
por usuario), organización (seed perezoso, categorías, reglas) y asistente IA (reglas locales y
LLM simulado con `monkeypatch`).

---

## 5. Endpoints

Todas las rutas del frontend pasan por el gateway y **pierden el prefijo** `/api/<servicio>/`.
Por ejemplo, `POST /api/usuarios/auth/login` llega al servicio de usuarios como `/auth/login`.

| Servicio | Método | Ruta pública (vía :8080) | Auth | Descripción |
|---|---|---|---|---|
| usuarios | POST | `/api/usuarios/auth/register` | — | Registro (201; 409 si el email existe) |
| usuarios | POST | `/api/usuarios/auth/login` | — | Devuelve `{access_token, token_type}` |
| usuarios | GET | `/api/usuarios/users/me` | Bearer | Datos del usuario autenticado |
| usuarios | GET | `/api/usuarios/users` | — | Listado interno de usuarios (`id`, `nombre`, `email`) para la vista Equipo |
| usuarios | GET | `/api/usuarios/users/{id}` | — | Consulta interna entre servicios |
| tareas | GET | `/api/tareas/tasks` | Bearer | Lista con filtros `estado`, `prioridad`, `categoria`, `vencidas` |
| tareas | POST | `/api/tareas/tasks` | Bearer | Crea tarea (201) |
| tareas | GET | `/api/tareas/tasks/{id}` | Bearer | Detalle (404 si es de otro usuario) |
| tareas | PUT | `/api/tareas/tasks/{id}` | Bearer | Actualización parcial |
| tareas | PATCH | `/api/tareas/tasks/{id}/estado` | Bearer | Cambia solo el estado |
| tareas | DELETE | `/api/tareas/tasks/{id}` | Bearer | Elimina (204) |
| tareas | GET | `/api/tareas/tasks/resumen` | Bearer | Totales, por estado, por prioridad y vencidas |
| tareas | GET | `/api/tareas/proyectos` | Bearer | Lista los proyectos del usuario |
| tareas | POST | `/api/tareas/proyectos` | Bearer | Crea un proyecto (201) |
| tareas | PUT/DELETE | `/api/tareas/proyectos/{id}` | Bearer | Actualiza / elimina un proyecto |
| organizacion | GET/POST | `/api/organizacion/categorias` | Bearer | Lista / crea categorías (409 duplicado) |
| organizacion | PUT/DELETE | `/api/organizacion/categorias/{id}` | Bearer | Actualiza / elimina |
| organizacion | GET | `/api/organizacion/prioridades` | Bearer | Catálogo (seed perezoso: alta, media, baja) |
| organizacion | GET | `/api/organizacion/estados` | Bearer | Catálogo (pendiente, en_proceso, completada) |
| organizacion | GET | `/api/organizacion/reglas` | Bearer | Sugerencia por reglas (`titulo`, `descripcion`, `fecha_limite`) |
| asistente_ia | POST | `/api/ia/ia/analizar` | Bearer | `{prioridad_sugerida, razon, es_compleja, fuente}` |
| asistente_ia | POST | `/api/ia/ia/subtareas` | Bearer | `{subtareas[], fuente}` (3–6 pasos) |
| asistente_ia | POST | `/api/ia/ia/reorganizar` | Bearer | `{plan[], fuente}` ordenado, sin persistir |
| gateway | GET | `/health` | — | `{"status":"ok","service":"gateway"}` |

> El prefijo `/api/ia/` corresponde al servicio y la ruta interna del asistente también empieza
> por `/ia/`, de ahí `/api/ia/ia/analizar`.

**Valores válidos:** prioridad `alta | media | baja` · estado `pendiente | en_proceso | completada`.
Las fechas se manejan en UTC (ISO-8601) y se muestran en la hora local del navegador.

---

## 6. Frontend

| Página | Descripción |
|---|---|
| `/landing.html` | Página de presentación (servida en `/`): hero, funciones, pasos, estadísticas, testimonio y CTA |
| `/landing.css` | Estilos propios de la landing page |
| `/login.html` | Inicio de sesión (enlace a crear cuenta) |
| `/register.html` | Registro; al crear la cuenta se inicia sesión y se entra al panel |
| `/index.html` | Panel: 4 tarjetas de resumen, filtros, alta/edición en `<dialog>`, lista con badges y acciones |
| `/app.js` | Toda la lógica: `api()`, render, filtros, modales y llamadas a la IA |
| `/styles.css` | Estilos (azul `#2563EB`, turquesa `#06B6D4`, fondo `#F8FAFC`) |

El token se guarda en `localStorage` (`taskeasy_token`); si una llamada devuelve 401 se cierra
la sesión y se redirige a `/login.html`. La "Ayuda IA" abre un diálogo con tres pestañas:
analizar una tarea, sugerir subtareas (con opción de crearlas como tareas reales) y reorganizar el día.

---

## 7. Credenciales de demostración

| Campo | Valor |
|---|---|
| Email | `demo@taskeasy.local` |
| Contraseña | `demo1234` |

El usuario y los datos de ejemplo se crean con `python scripts/seed.py` (idempotente: si ya
existen, no se duplican). También se puede crear una cuenta nueva desde `/register.html`.

---

## 8. Nota sobre la IA y el fallback

El asistente usa la API externa solo si `IA_API_KEY` está definida en `.env`
(`IA_BASE_URL`, `IA_MODEL`). El prompt exige **JSON estricto** y la respuesta se valida con
Pydantic; si el parseo falla se reintenta **una vez** con una instrucción reforzada.

Si no hay clave, el proveedor no responde, tarda más de `IA_TIMEOUT_SECONDS` o la respuesta no
es un JSON válido, el servicio responde igualmente (`HTTP 200`) usando **reglas locales** y lo
indica en el campo `fuente` (`"ia"` o `"reglas"`). Nunca se devuelve un error al cliente por un
fallo del modelo.

Reglas locales de prioridad (en orden):

1. `fecha_limite` en menos de **48 h** → `alta` · *"vence en menos de 48h"*
2. El título o la descripción contienen `examen`, `entrega`, `proyecto`, `final` o `urgente` → `alta` · *"palabra clave detectada"*
3. `fecha_limite` dentro de **7 días** → `media` · *"vence esta semana"*
4. En otro caso → `baja` · *"sin urgencia detectada"*

Las respuestas se cachean en memoria durante `CACHE_TTL_SECONDS` (300 s por defecto).

---

## 9. Variables de entorno

Definidas en `.env` (ver `.env.example`): `POSTGRES_USER`, `POSTGRES_PASSWORD`,
`POSTGRES_DB_USUARIOS`, `POSTGRES_DB_TAREAS`, `POSTGRES_DB_ORGANIZACION`, `POSTGRES_DB_IA`,
`POSTGRES_HOST`, `POSTGRES_PORT`, `JWT_SECRET`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES`,
`IA_API_KEY`, `IA_BASE_URL`, `IA_MODEL`, `IA_TIMEOUT_SECONDS`, `CACHE_TTL_SECONDS`.

> Ningún secreto está codificado en el código: si falta `JWT_SECRET`, `POSTGRES_USER` o
> `POSTGRES_PASSWORD`, el servicio falla al arrancar con un error de validación.
