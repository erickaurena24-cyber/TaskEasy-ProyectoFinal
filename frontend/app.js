/* ============================================================
   TaskEasy - frontend vanilla (login + dashboard). Sin frameworks ni build.
   Todas las llamadas pasan por nginx en el mismo origen (/api/...).
   ============================================================ */
"use strict";

const TOKEN_KEY = "taskeasy_token";

const API = {
  usuarios: "/api/usuarios",
  tareas: "/api/tareas",
  organizacion: "/api/organizacion",
  ia: "/api/ia",
};

const PRIORIDADES_DEFECTO = ["alta", "media", "baja"];
const ESTADOS_DEFECTO = ["pendiente", "en_proceso", "completada"];

/* ============================================================
   TEMA CLARO / OSCURO (persistente en localStorage)
   ============================================================ */
const TEMA_CLAVE = "taskeasy_theme";

function temaActual() {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

function aplicarTema(tema) {
  document.documentElement.setAttribute("data-theme", tema);
  const oscuro = tema === "dark";
  document.querySelectorAll("[data-tema-toggle]").forEach((boton) => {
    boton.setAttribute("aria-pressed", String(oscuro));
    boton.setAttribute("aria-label", oscuro ? "Cambiar a modo claro" : "Cambiar a modo oscuro");
    boton.setAttribute("title", oscuro ? "Modo claro" : "Modo oscuro");
  });
}

function alternarTema() {
  const nuevo = temaActual() === "dark" ? "light" : "dark";
  try {
    localStorage.setItem(TEMA_CLAVE, nuevo);
  } catch (error) {
    /* almacenamiento no disponible: el tema solo dura la sesión */
  }
  aplicarTema(nuevo);
}

function engancharTema() {
  document.querySelectorAll("[data-tema-toggle]").forEach((boton) => {
    boton.addEventListener("click", alternarTema);
  });
  aplicarTema(temaActual());
}

/* ---------------- Utilidades ---------------- */
const val = (id) => document.getElementById(id).value.trim();

const esc = (valor) =>
  String(valor ?? "").replace(
    /[&<>"']/g,
    (caracter) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[caracter]
  );

const getToken = () => localStorage.getItem(TOKEN_KEY);
const guardarToken = (token) => localStorage.setItem(TOKEN_KEY, token);
const borrarToken = () => localStorage.removeItem(TOKEN_KEY);
const irA = (ruta) => { window.location.href = ruta; };

function fmtFecha(valor) {
  if (!valor) return "";
  const fecha = new Date(valor);
  if (Number.isNaN(fecha.getTime())) return "";
  return fecha.toLocaleString("es", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

function aInputLocal(valor) {
  if (!valor) return "";
  const fecha = new Date(valor);
  if (Number.isNaN(fecha.getTime())) return "";
  const desfase = fecha.getTimezoneOffset() * 60000;
  return new Date(fecha.getTime() - desfase).toISOString().slice(0, 16);
}

function deInputLocal(valor) {
  if (!valor) return null;
  const fecha = new Date(valor);
  return Number.isNaN(fecha.getTime()) ? null : fecha.toISOString();
}

function mensajeError(datos, respaldo) {
  if (!datos) return respaldo;
  const detalle = datos.detail ?? datos.message;
  if (typeof detalle === "string") return detalle;
  if (Array.isArray(detalle)) {
    return detalle.map((item) => item.msg ?? JSON.stringify(item)).join(" · ");
  }
  return respaldo;
}

const mostrarError = (el, mensaje) => { el.textContent = mensaje; el.hidden = false; };
const ocultarError = (el) => { el.textContent = ""; el.hidden = true; };

function cargando(el, mensaje) {
  el.hidden = false;
  el.innerHTML = `<p class="cargando"><span class="spinner"></span>${esc(mensaje)}</p>`;
}

/* ---------------- Cliente HTTP ---------------- */
async function api(ruta, opciones = {}) {
  const cabeceras = { "Content-Type": "application/json", ...(opciones.headers ?? {}) };
  const token = getToken();
  if (token) cabeceras.Authorization = `Bearer ${token}`;

  const respuesta = await fetch(ruta, { ...opciones, headers: cabeceras });

  if (respuesta.status === 401) {
    borrarToken();
    irA("/login.html");
    throw new Error("Sesión expirada");
  }
  if (respuesta.status === 204) return null;

  const texto = await respuesta.text();
  let datos = null;
  if (texto) {
    try { datos = JSON.parse(texto); } catch { datos = texto; }
  }
  if (!respuesta.ok) throw new Error(mensajeError(datos, `Error ${respuesta.status}`));
  return datos;
}

/* ============================================================
   LOGIN / REGISTRO
   ============================================================ */
function initLogin() {
  if (getToken()) { irA("/index.html"); return; }

  const formLogin = document.getElementById("form-login");
  const errLogin = document.getElementById("login-error");

  formLogin.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    ocultarError(errLogin);
    const boton = formLogin.querySelector("button[type=submit]");
    boton.disabled = true;
    boton.textContent = "Entrando…";
    try {
      const datos = await api(`${API.usuarios}/auth/login`, {
        method: "POST",
        body: JSON.stringify({ email: val("login-email"), password: val("login-password") }),
      });
      guardarToken(datos.access_token);
      irA("/index.html");
    } catch (error) {
      mostrarError(errLogin, error.message);
    } finally {
      boton.disabled = false;
      boton.textContent = "Entrar";
    }
  });

}

/* ============================================================
   REGISTRO (pagina independiente: /register.html)
   ============================================================ */
function initRegister() {
  if (getToken()) { irA("/index.html"); return; }

  const formRegistro = document.getElementById("form-registro");
  const errRegistro = document.getElementById("register-error");
  const okRegistro = document.getElementById("register-ok");

  formRegistro.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    ocultarError(errRegistro);
    if (okRegistro) { okRegistro.hidden = true; okRegistro.textContent = ""; }

    const credenciales = { email: val("reg-email"), password: val("reg-password") };
    const nombre = val("reg-nombre");
    if (!nombre) {
      mostrarError(errRegistro, "El nombre es obligatorio");
      return;
    }

    const boton = formRegistro.querySelector("button[type=submit]");
    boton.disabled = true;
    boton.textContent = "Creando cuenta…";
    try {
      await api(`${API.usuarios}/auth/register`, {
        method: "POST",
        body: JSON.stringify({ ...credenciales, nombre }),
      });
      // Registro correcto: se intenta iniciar sesion automaticamente.
      try {
        const datos = await api(`${API.usuarios}/auth/login`, {
          method: "POST",
          body: JSON.stringify(credenciales),
        });
        guardarToken(datos.access_token);
        irA("/index.html");
        return;
      } catch {
        if (okRegistro) {
          okRegistro.textContent = "Cuenta creada. Inicia sesión para continuar.";
          okRegistro.hidden = false;
        }
      }
    } catch (error) {
      mostrarError(errRegistro, error.message);
    } finally {
      boton.disabled = false;
      boton.textContent = "Crear cuenta";
    }
  });
}

/* ============================================================
   DASHBOARD
   ============================================================ */
const estado = {
  tareas: [],
  categorias: [],
  prioridades: [],
  estados: [],
  resumen: null,
  proyectos: [],
  equipo: [],
  usuario: null,
  proyectoEditandoId: null,
  editandoId: null,
  subtareas: [],
};

async function initApp() {
  if (!getToken()) { irA("/login.html"); return; }

  document.getElementById("btn-salir").addEventListener("click", () => {
    borrarToken();
    irA("/login.html");
  });

  engancharFiltros();
  engancharModalTarea();
  engancharIA();
  engancharNavegacion();
  engancharProyectos();
  engancharEquipo();
  engancharPerfil();

  try {
    await Promise.all([cargarCatalogos(), refrescar(), cargarPerfil(), cargarProyectos()]);
  } catch (error) {
    const lista = document.getElementById("lista");
    lista.innerHTML = `<li class="empty">No se pudo cargar la información: ${esc(error.message)}</li>`;
  } finally {
    document.getElementById("lista-cargando").hidden = true;
  }
}

/* ---------------- Catalogos ---------------- */
async function cargarCatalogos() {
  const [categorias, prioridades, estados] = await Promise.all([
    api(`${API.organizacion}/categorias`).catch(() => []),
    api(`${API.organizacion}/prioridades`).catch(() => []),
    api(`${API.organizacion}/estados`).catch(() => []),
  ]);
  estado.categorias = Array.isArray(categorias) ? categorias : [];
  estado.prioridades = Array.isArray(prioridades) ? prioridades : [];
  estado.estados = Array.isArray(estados) ? estados : [];
  llenarSelects();
}

function opciones(select, valores, etiquetaTodos) {
  const previo = select.value;
  select.innerHTML = "";
  if (etiquetaTodos !== undefined) {
    select.append(new Option(etiquetaTodos, ""));
  }
  valores.forEach((valor) => {
    const nombre = typeof valor === "string" ? valor : valor.nombre;
    select.append(new Option(nombre.replace("_", " "), nombre));
  });
  if (previo && Array.from(select.options).some((o) => o.value === previo)) {
    select.value = previo;
  }
}

function llenarSelects() {
  const nombresPrioridad = estado.prioridades.length
    ? estado.prioridades.map((p) => p.nombre)
    : PRIORIDADES_DEFECTO;
  const nombresEstado = estado.estados.length ? estado.estados.map((e) => e.nombre) : ESTADOS_DEFECTO;
  const nombresCategoria = estado.categorias.map((c) => c.nombre);

  opciones(document.getElementById("filtro-estado"), nombresEstado, "Todos los estados");
  opciones(document.getElementById("filtro-prioridad"), nombresPrioridad, "Todas las prioridades");
  opciones(document.getElementById("filtro-categoria"), nombresCategoria, "Todas las categorías");
  opciones(document.getElementById("t-prioridad"), nombresPrioridad);
  opciones(document.getElementById("t-estado"), nombresEstado);
  opciones(document.getElementById("t-categoria"), nombresCategoria, "Sin categoría");
  llenarProyectos();
}

/* ---------------- Proyectos en el modal de tarea ---------------- */
function nombreProyecto(proyectoId) {
  if (!proyectoId) return "";
  const proyecto = estado.proyectos.find((item) => item.id === proyectoId);
  return proyecto ? proyecto.nombre : "";
}

function llenarProyectos(valorSeleccionado) {
  const select = document.getElementById("tarea-proyecto");
  if (!select) return;
  const previo = valorSeleccionado ?? select.value;
  select.innerHTML = '<option value="">Sin proyecto</option>';
  estado.proyectos.forEach((proyecto) => {
    select.append(new Option(proyecto.nombre, proyecto.id));
  });
  if (previo && Array.from(select.options).some((opcion) => opcion.value === previo)) {
    select.value = previo;
  }
}

/* ---------------- Carga de datos ---------------- */
async function cargarResumen() {
  const resumen = await api(`${API.tareas}/tasks/resumen`);
  estado.resumen = resumen ?? null;
  const porEstado = resumen?.por_estado ?? {};
  document.getElementById("res-total").textContent = resumen?.total ?? 0;
  document.getElementById("res-pendiente").textContent = porEstado.pendiente ?? 0;
  document.getElementById("res-en_proceso").textContent = porEstado.en_proceso ?? 0;
  document.getElementById("res-completada").textContent = porEstado.completada ?? 0;
  actualizarStatsProyectos();
}

function queryFiltros() {
  const params = new URLSearchParams();
  const estadoFiltro = val("filtro-estado");
  const prioridadFiltro = val("filtro-prioridad");
  const categoriaFiltro = val("filtro-categoria");
  if (estadoFiltro) params.set("estado", estadoFiltro);
  if (prioridadFiltro) params.set("prioridad", prioridadFiltro);
  if (categoriaFiltro) params.set("categoria", categoriaFiltro);
  if (document.getElementById("filtro-vencidas").checked) params.set("vencidas", "true");
  return params.toString();
}

async function cargarTareas() {
  const qs = queryFiltros();
  const tareas = await api(`${API.tareas}/tasks${qs ? `?${qs}` : ""}`);
  estado.tareas = Array.isArray(tareas) ? tareas : [];
  renderTareas();
}

async function refrescar() {
  await Promise.all([cargarResumen(), cargarTareas()]);
}

/* ---------------- Render ---------------- */
function esVencida(tarea) {
  if (!tarea.fecha_limite || tarea.estado === "completada") return false;
  return new Date(tarea.fecha_limite).getTime() < Date.now();
}

function renderTareas() {
  const lista = document.getElementById("lista");
  const vacia = document.getElementById("lista-vacia");

  if (!estado.tareas.length) {
    lista.innerHTML = "";
    vacia.hidden = false;
    return;
  }
  vacia.hidden = true;

  lista.innerHTML = estado.tareas
    .map((tarea) => {
      const completada = tarea.estado === "completada";
      const vencida = esVencida(tarea);
      const proyecto = nombreProyecto(tarea.proyecto_id);
      return `
        <li class="task" data-id="${esc(tarea.id)}">
          <input type="checkbox" class="task-check" data-accion="completar"
                 aria-label="Marcar como completada" ${completada ? "checked" : ""}>
          <div class="task-main">
            <p class="task-title ${completada ? "done" : ""}">${esc(tarea.titulo)}</p>
            ${tarea.descripcion ? `<p class="task-desc">${esc(tarea.descripcion)}</p>` : ""}
            <div class="task-meta">
              <span class="badge prio-${esc(tarea.prioridad)}">${esc(tarea.prioridad)}</span>
              <span class="badge estado-${esc(tarea.estado)}">${esc(tarea.estado.replace("_", " "))}</span>
              ${proyecto ? `<span class="badge badge-proyecto" title="Proyecto">${esc(proyecto)}</span>` : ""}
              ${tarea.categoria ? `<span class="badge badge-cat">${esc(tarea.categoria)}</span>` : ""}
              ${tarea.fecha_limite
                ? `<span class="fecha ${vencida ? "vencida" : ""}">⏰ ${esc(fmtFecha(tarea.fecha_limite))}${vencida ? " (vencida)" : ""}</span>`
                : ""}
            </div>
          </div>
          <div class="task-actions">
            <button type="button" class="btn btn-ghost" data-accion="editar">Editar</button>
            <button type="button" class="btn btn-danger" data-accion="eliminar">Eliminar</button>
          </div>
        </li>`;
    })
    .join("");
}

/* ---------------- Acciones sobre tareas ---------------- */
function engancharFiltros() {
  ["filtro-estado", "filtro-prioridad", "filtro-categoria", "filtro-vencidas"].forEach((id) => {
    document.getElementById(id).addEventListener("change", () => {
      cargarTareas().catch((error) => mostrarError(document.getElementById("t-error"), error.message));
    });
  });

  document.getElementById("btn-limpiar").addEventListener("click", () => {
    document.getElementById("filtro-estado").value = "";
    document.getElementById("filtro-prioridad").value = "";
    document.getElementById("filtro-categoria").value = "";
    document.getElementById("filtro-vencidas").checked = false;
    cargarTareas();
  });

  document.getElementById("btn-nueva").addEventListener("click", () => abrirModalTarea(null));

  const lista = document.getElementById("lista");
  lista.addEventListener("click", (evento) => {
    const boton = evento.target.closest("button[data-accion]");
    if (!boton) return;
    const id = boton.closest("li").dataset.id;
    if (boton.dataset.accion === "editar") {
      abrirModalTarea(estado.tareas.find((tarea) => tarea.id === id) ?? null);
    } else if (boton.dataset.accion === "eliminar") {
      eliminarTarea(id);
    }
  });

  lista.addEventListener("change", (evento) => {
    if (!evento.target.matches("input[data-accion='completar']")) return;
    const id = evento.target.closest("li").dataset.id;
    cambiarEstado(id, evento.target.checked ? "completada" : "pendiente");
  });
}

async function cambiarEstado(id, nuevoEstado) {
  try {
    await api(`${API.tareas}/tasks/${id}/estado`, {
      method: "PATCH",
      body: JSON.stringify({ estado: nuevoEstado }),
    });
    await refrescar();
  } catch (error) {
    window.alert(`No se pudo cambiar el estado: ${error.message}`);
    await refrescar();
  }
}

async function eliminarTarea(id) {
  const tarea = estado.tareas.find((item) => item.id === id);
  const titulo = tarea ? tarea.titulo : "esta tarea";
  if (!window.confirm(`¿Eliminar "${titulo}"?`)) return;
  try {
    await api(`${API.tareas}/tasks/${id}`, { method: "DELETE" });
    await refrescar();
  } catch (error) {
    window.alert(`No se pudo eliminar: ${error.message}`);
  }
}

/* ---------------- Modal crear / editar ---------------- */
function seleccionarCategoria(valor) {
  const select = document.getElementById("t-categoria");
  if (!valor) { select.value = ""; return; }
  if (!Array.from(select.options).some((opcion) => opcion.value === valor)) {
    select.append(new Option(valor, valor));
  }
  select.value = valor;
}

function abrirModalTarea(tarea) {
  estado.editandoId = tarea ? tarea.id : null;
  document.getElementById("dlg-tarea-titulo").textContent = tarea ? "Editar tarea" : "Nueva tarea";
  document.getElementById("t-titulo").value = tarea?.titulo ?? "";
  document.getElementById("t-descripcion").value = tarea?.descripcion ?? "";
  document.getElementById("t-prioridad").value = tarea?.prioridad ?? "media";
  document.getElementById("t-estado").value = tarea?.estado ?? "pendiente";
  seleccionarCategoria(tarea?.categoria ?? "");
  llenarProyectos(tarea?.proyecto_id ?? "");
  document.getElementById("t-fecha").value = aInputLocal(tarea?.fecha_limite);
  ocultarError(document.getElementById("t-error"));
  document.getElementById("dlg-tarea").showModal();
}

function engancharModalTarea() {
  document.getElementById("form-tarea").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const err = document.getElementById("t-error");
    ocultarError(err);

    const cuerpo = {
      titulo: val("t-titulo"),
      descripcion: document.getElementById("t-descripcion").value.trim(),
      prioridad: val("t-prioridad"),
      estado: val("t-estado"),
      categoria: val("t-categoria") || null,
      proyecto_id: val("tarea-proyecto") || null,
      fecha_limite: deInputLocal(document.getElementById("t-fecha").value),
    };
    if (!cuerpo.titulo) {
      mostrarError(err, "El título es obligatorio");
      return;
    }

    const boton = document.getElementById("t-guardar");
    boton.disabled = true;
    boton.textContent = "Guardando…";
    try {
      if (estado.editandoId) {
        await api(`${API.tareas}/tasks/${estado.editandoId}`, {
          method: "PUT",
          body: JSON.stringify(cuerpo),
        });
      } else {
        await api(`${API.tareas}/tasks`, { method: "POST", body: JSON.stringify(cuerpo) });
      }
      document.getElementById("dlg-tarea").close();
      await refrescar();
    } catch (error) {
      mostrarError(err, error.message);
    } finally {
      boton.disabled = false;
      boton.textContent = "Guardar";
    }
  });
}

/* ---------------- Ayuda IA ---------------- */
function engancharIA() {
  document.getElementById("btn-ia").addEventListener("click", () => {
    document.getElementById("dlg-ia").showModal();
  });

  document.querySelectorAll("[data-ia-tab]").forEach((boton) => {
    boton.addEventListener("click", () => seleccionarTabIA(boton.dataset.iaTab));
  });

  document.getElementById("btn-analizar").addEventListener("click", analizarConIA);
  document.getElementById("btn-subtareas").addEventListener("click", sugerirSubtareas);
  document.getElementById("btn-crear-subtareas").addEventListener("click", crearSubtareas);
  document.getElementById("btn-reorganizar").addEventListener("click", reorganizarDia);
}

function seleccionarTabIA(nombre) {
  document.querySelectorAll("[data-ia-tab]").forEach((boton) => {
    const activo = boton.dataset.iaTab === nombre;
    boton.classList.toggle("active", activo);
    boton.setAttribute("aria-selected", String(activo));
  });
  ["analizar", "subtareas", "reorganizar"].forEach((panel) => {
    document.getElementById(`panel-${panel}`).hidden = panel !== nombre;
  });
}

async function analizarConIA() {
  const resultado = document.getElementById("ia-res-analizar");
  const titulo = val("ia-titulo");
  if (!titulo) {
    resultado.hidden = false;
    resultado.innerHTML = '<p class="error">Escribe un título para analizar.</p>';
    return;
  }

  cargando(resultado, "Consultando IA…");
  try {
    const datos = await api(`${API.ia}/ia/analizar`, {
      method: "POST",
      body: JSON.stringify({
        titulo,
        descripcion: document.getElementById("ia-descripcion").value.trim(),
        fecha_limite: deInputLocal(document.getElementById("ia-fecha").value),
      }),
    });
    resultado.innerHTML = `
      <div class="ia-linea">
        <strong>Prioridad sugerida:</strong>
        <span class="badge prio-${esc(datos.prioridad_sugerida)}">${esc(datos.prioridad_sugerida)}</span>
      </div>
      <p><strong>Razón:</strong> ${esc(datos.razon)}</p>
      <p><strong>¿Es compleja?:</strong> ${datos.es_compleja ? "Sí" : "No"}</p>
      <p><strong>Fuente:</strong> ${datos.fuente === "ia" ? "modelo de IA" : "reglas locales"}</p>`;
  } catch (error) {
    resultado.innerHTML = `<p class="error">${esc(error.message)}</p>`;
  }
}

async function sugerirSubtareas() {
  const resultado = document.getElementById("ia-res-subtareas");
  const botonCrear = document.getElementById("btn-crear-subtareas");
  const titulo = val("ia-sub-titulo");
  if (!titulo) {
    resultado.hidden = false;
    resultado.innerHTML = '<p class="error">Escribe un título para dividir en subtareas.</p>';
    return;
  }

  botonCrear.hidden = true;
  cargando(resultado, "Consultando IA…");
  try {
    const datos = await api(`${API.ia}/ia/subtareas`, {
      method: "POST",
      body: JSON.stringify({
        titulo,
        descripcion: document.getElementById("ia-sub-descripcion").value.trim(),
      }),
    });
    estado.subtareas = datos.subtareas ?? [];
    resultado.innerHTML = `
      <p><strong>${estado.subtareas.length} subtareas propuestas</strong>
        <span class="hint">(fuente: ${datos.fuente === "ia" ? "modelo de IA" : "reglas locales"})</span></p>
      <ul>${estado.subtareas.map((paso) => `<li>${esc(paso)}</li>`).join("")}</ul>`;
    botonCrear.hidden = estado.subtareas.length === 0;
  } catch (error) {
    resultado.innerHTML = `<p class="error">${esc(error.message)}</p>`;
  }
}

async function crearSubtareas() {
  const boton = document.getElementById("btn-crear-subtareas");
  boton.disabled = true;
  boton.textContent = "Creando…";
  try {
    for (const titulo of estado.subtareas) {
      await api(`${API.tareas}/tasks`, {
        method: "POST",
        body: JSON.stringify({ titulo, prioridad: "media", estado: "pendiente" }),
      });
    }
    document.getElementById("ia-res-subtareas").insertAdjacentHTML(
      "afterbegin",
      `<p class="hint">Se crearon ${estado.subtareas.length} tareas.</p>`
    );
    boton.hidden = true;
    await refrescar();
  } catch (error) {
    window.alert(`No se pudieron crear las tareas: ${error.message}`);
  } finally {
    boton.disabled = false;
    boton.textContent = "Crear cada una como tarea";
  }
}

async function reorganizarDia() {
  const resultado = document.getElementById("ia-res-reorganizar");
  cargando(resultado, "Consultando IA…");
  try {
    const datos = await api(`${API.ia}/ia/reorganizar`, { method: "POST" });
    const plan = datos.plan ?? [];
    if (!plan.length) {
      resultado.innerHTML = '<p class="hint">No hay tareas para reorganizar.</p>';
      return;
    }
    resultado.innerHTML = `
      <p><strong>Plan propuesto</strong>
        <span class="hint">(fuente: ${datos.fuente === "ia" ? "modelo de IA" : "reglas locales"})</span></p>
      <ol>${plan
        .map(
          (item) =>
            `<li><strong>${esc(item.orden)}. ${esc(item.titulo)}</strong>
             <span class="badge prio-${esc(item.prioridad)}">${esc(item.prioridad)}</span>
             <br><span class="hint">${esc(item.razon)}</span></li>`
        )
        .join("")}</ol>`;
  } catch (error) {
    resultado.innerHTML = `<p class="error">${esc(error.message)}</p>`;
  }
}

/* ============================================================
   NAVEGACION ENTRE VISTAS
   ============================================================ */
const VISTAS = ["vista-tareas", "vista-proyectos", "vista-equipo", "vista-perfil"];

function mostrarVista(id) {
  document.querySelectorAll(".vista").forEach((vista) => {
    vista.hidden = vista.id !== id;
  });
  document.querySelectorAll("[data-vista]").forEach((enlace) => {
    const activo = enlace.dataset.vista === id;
    enlace.classList.toggle("is-active", activo);
    if (activo) {
      enlace.setAttribute("aria-current", "page");
    } else {
      enlace.removeAttribute("aria-current");
    }
  });

  if (id === "vista-proyectos") {
    cargarProyectos();
    cargarResumen().catch(() => {});
  }
  if (id === "vista-equipo") {
    cargarEquipo();
  }
  if (id === "vista-perfil") {
    cargarPerfil();
  }
}

function engancharNavegacion() {
  document.querySelectorAll("[data-vista]").forEach((enlace) => {
    enlace.addEventListener("click", (evento) => {
      evento.preventDefault();
      mostrarVista(enlace.dataset.vista);
      if (window.history && window.history.replaceState) {
        window.history.replaceState(null, "", enlace.getAttribute("href"));
      }
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });

  const inicial = (window.location.hash || "").replace("#", "");
  if (VISTAS.includes(inicial)) {
    mostrarVista(inicial);
  }
}

/* ============================================================
   PROYECTOS
   ============================================================ */
function iniciales(nombre) {
  const partes = String(nombre ?? "")
    .trim()
    .split(/\s+/)
    .filter((parte) => /[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ]/.test(parte))
    .slice(0, 2);
  const letras = partes.map((parte) => parte.charAt(0).toUpperCase()).join("");
  return letras || "?";
}

function actualizarStatsProyectos() {
  const resumen = estado.resumen ?? {};
  const porEstado = resumen.por_estado ?? {};
  const totalTareas = resumen.total ?? 0;
  const completadas = porEstado.completada ?? 0;
  const avance = totalTareas ? Math.round((completadas / totalTareas) * 100) : 0;

  document.getElementById("proy-total").textContent = estado.proyectos.length;
  document.getElementById("proy-tareas").textContent = totalTareas;
  document.getElementById("proy-completadas").textContent = completadas;
  document.getElementById("proy-avance").textContent = `${avance} %`;
}

async function cargarProyectos() {
  const lista = document.getElementById("lista-proyectos");
  const cargando = document.getElementById("proyectos-cargando");
  cargando.hidden = false;
  try {
    const proyectos = await api(`${API.tareas}/proyectos`);
    estado.proyectos = Array.isArray(proyectos) ? proyectos : [];
    renderProyectos();
    llenarProyectos();
    // Los badges de proyecto en las tareas dependen de esta lista.
    renderTareas();
  } catch (error) {
    lista.innerHTML = `<p class="empty">No se pudieron cargar los proyectos: ${esc(error.message)}</p>`;
  } finally {
    cargando.hidden = true;
    actualizarStatsProyectos();
  }
}

function renderProyectos() {
  const lista = document.getElementById("lista-proyectos");
  const tarjetas = estado.proyectos.map((proyecto) => `
    <article class="proyecto" data-id="${esc(proyecto.id)}">
      <header class="proyecto-head">
        <span class="chip" style="background: ${esc(proyecto.color)}">${esc(iniciales(proyecto.nombre))}</span>
        <span class="pill pill-curso">Proyecto</span>
      </header>
      <h3>${esc(proyecto.nombre)}</h3>
      <p class="proyecto-desc">${esc(proyecto.descripcion || "Sin descripción")}</p>
      <footer class="proyecto-foot">
        <span>Creado el ${esc(fmtFecha(proyecto.created_at))}</span>
        <span class="swatch" style="background: ${esc(proyecto.color)}" title="Color del proyecto"></span>
      </footer>
      <div class="proyecto-acciones">
        <button type="button" class="btn-proyecto" data-accion="editar-proyecto">Editar</button>
        <button type="button" class="btn-proyecto btn-proyecto--peligro" data-accion="eliminar-proyecto">Eliminar</button>
      </div>
    </article>`);

  tarjetas.push(`
    <button type="button" class="proyecto proyecto-nuevo" data-accion="nuevo-proyecto">
      <span class="mas" aria-hidden="true">+</span>
      <span class="proyecto-nuevo-titulo">Nuevo proyecto</span>
      <span class="proyecto-nuevo-desc">Crea una lista y añade tareas</span>
    </button>`);

  lista.innerHTML = tarjetas.join("");
}

async function eliminarProyecto(proyectoId) {
  const proyecto = estado.proyectos.find((item) => item.id === proyectoId);
  const nombre = proyecto ? proyecto.nombre : "este proyecto";
  if (!window.confirm(`¿Eliminar el proyecto "${nombre}"? Las tareas quedarán sin proyecto.`)) {
    return;
  }
  try {
    await api(`${API.tareas}/proyectos/${proyectoId}`, { method: "DELETE" });
    await cargarProyectos();
    await refrescar();
  } catch (error) {
    window.alert(`No se pudo eliminar el proyecto: ${error.message}`);
  }
}

function engancharProyectos() {
  const dialogo = document.getElementById("dlg-proyecto");
  const formulario = document.getElementById("form-proyecto");
  const titulo = document.getElementById("dlg-proyecto-titulo");
  const guardar = document.getElementById("p-guardar");
  const err = document.getElementById("p-error");

  const abrir = (proyectoId) => {
    const proyecto = proyectoId
      ? estado.proyectos.find((item) => item.id === proyectoId)
      : null;
    estado.proyectoEditandoId = proyecto ? proyecto.id : null;

    formulario.reset();
    document.getElementById("p-nombre").value = proyecto?.nombre ?? "";
    document.getElementById("p-descripcion").value = proyecto?.descripcion ?? "";
    document.getElementById("p-color").value = proyecto?.color ?? "#2563EB";
    titulo.textContent = proyecto ? "Editar proyecto" : "Nuevo proyecto";
    guardar.textContent = proyecto ? "Guardar cambios" : "Crear proyecto";
    ocultarError(err);
    dialogo.showModal();
  };

  document.getElementById("btn-nuevo-proyecto").addEventListener("click", () => abrir(null));
  document.getElementById("lista-proyectos").addEventListener("click", (evento) => {
    if (evento.target.closest('[data-accion="nuevo-proyecto"]')) {
      abrir(null);
      return;
    }

    const boton = evento.target.closest("[data-accion]");
    if (!boton) return;
    const tarjeta = boton.closest(".proyecto");
    const proyectoId = tarjeta?.dataset.id;
    if (!proyectoId) return;

    if (boton.dataset.accion === "editar-proyecto") abrir(proyectoId);
    if (boton.dataset.accion === "eliminar-proyecto") eliminarProyecto(proyectoId);
  });

  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    ocultarError(err);

    const cuerpo = {
      nombre: val("p-nombre"),
      descripcion: document.getElementById("p-descripcion").value.trim(),
      color: document.getElementById("p-color").value.toUpperCase(),
    };
    if (!cuerpo.nombre) {
      mostrarError(err, "El nombre del proyecto es obligatorio");
      return;
    }

    const editando = estado.proyectoEditandoId;
    guardar.disabled = true;
    guardar.textContent = editando ? "Guardando…" : "Creando…";
    try {
      if (editando) {
        await api(`${API.tareas}/proyectos/${editando}`, {
          method: "PUT",
          body: JSON.stringify(cuerpo),
        });
      } else {
        await api(`${API.tareas}/proyectos`, { method: "POST", body: JSON.stringify(cuerpo) });
      }
      dialogo.close();
      await cargarProyectos();
      await cargarTareas();
    } catch (error) {
      mostrarError(err, error.message);
    } finally {
      guardar.disabled = false;
      guardar.textContent = editando ? "Guardar cambios" : "Crear proyecto";
    }
  });
}

/* ============================================================
   EQUIPO
   ============================================================ */
async function cargarEquipo() {
  const lista = document.getElementById("lista-equipo");
  const cargando = document.getElementById("equipo-cargando");
  cargando.hidden = false;
  try {
    const usuarios = await api(`${API.usuarios}/users`);
    estado.equipo = Array.isArray(usuarios) ? usuarios : [];
    renderEquipo();
  } catch (error) {
    lista.innerHTML = `<p class="empty">No se pudo cargar el equipo: ${esc(error.message)}</p>`;
  } finally {
    cargando.hidden = true;
  }
}

const ROLES_EQUIPO = ["Administrador", "Editor", "Miembro"];

function renderEquipo() {
  const lista = document.getElementById("lista-equipo");
  const colores = ["avatar-teal", "avatar-morado", "avatar-cian", "avatar-gris"];

  if (!estado.equipo.length) {
    lista.innerHTML = "";
    return;
  }

  lista.innerHTML = estado.equipo
    .map((usuario, indice) => {
      const rolActual = ROLES_EQUIPO.includes(usuario.rol) ? usuario.rol : "Miembro";
      const opciones = ROLES_EQUIPO.map(
        (rol) => `<option value="${rol}" ${rol === rolActual ? "selected" : ""}>${rol}</option>`
      ).join("");
      return `
      <article class="miembro" data-id="${esc(usuario.id)}">
        <header class="miembro-head">
          <span class="avatar ${colores[indice % colores.length]}">${esc(iniciales(usuario.nombre))}</span>
          <select class="miembro-rol" data-usuario="${esc(usuario.id)}"
                  aria-label="Rol de ${esc(usuario.nombre)}">${opciones}</select>
        </header>
        <h3>${esc(usuario.nombre)}</h3>
        <p class="miembro-mail">${esc(usuario.email)}</p>
      </article>`;
    })
    .join("");
}

function engancharEquipo() {
  const dialogo = document.getElementById("dlg-miembro");
  const formulario = document.getElementById("form-miembro");
  const err = document.getElementById("m-error");

  document.getElementById("btn-anadir-miembro").addEventListener("click", () => {
    formulario.reset();
    ocultarError(err);
    dialogo.showModal();
  });

  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    ocultarError(err);

    const nombre = val("m-nombre");
    const email = val("m-email");
    const password = document.getElementById("m-password").value;

    if (!nombre || !email) {
      mostrarError(err, "Completa el nombre y el email");
      return;
    }
    if (password.length < 8) {
      mostrarError(err, "La contraseña debe tener al menos 8 caracteres");
      return;
    }

    const boton = document.getElementById("m-guardar");
    boton.disabled = true;
    boton.textContent = "Añadiendo…";
    try {
      await api(`${API.usuarios}/auth/register`, {
        method: "POST",
        body: JSON.stringify({ nombre, email, password }),
      });
      dialogo.close();
      await cargarEquipo();
    } catch (error) {
      mostrarError(err, error.message);
    } finally {
      boton.disabled = false;
      boton.textContent = "Añadir miembro";
    }
  });

  // Cambio de rol desde la tarjeta de cada miembro
  document.getElementById("lista-equipo").addEventListener("change", async (evento) => {
    const select = evento.target.closest("select[data-usuario]");
    if (!select) return;

    const usuarioId = select.dataset.usuario;
    const anterior = estado.equipo.find((item) => item.id === usuarioId)?.rol ?? "Miembro";
    try {
      const actualizado = await api(`${API.usuarios}/users/${usuarioId}/rol`, {
        method: "PUT",
        body: JSON.stringify({ rol: select.value }),
      });
      const indice = estado.equipo.findIndex((item) => item.id === usuarioId);
      if (indice >= 0) {
        estado.equipo[indice] = {
          ...estado.equipo[indice],
          rol: actualizado?.rol ?? select.value,
        };
      }
    } catch (error) {
      select.value = ROLES_EQUIPO.includes(anterior) ? anterior : "Miembro";
      window.alert(`No se pudo cambiar el rol: ${error.message}`);
    }
  });
}

/* ============================================================
   MI PERFIL
   ============================================================ */
async function cargarPerfil() {
  try {
    const usuario = await api(`${API.usuarios}/users/me`);
    estado.usuario = usuario;
    pintarPerfil(usuario);
  } catch (error) {
    mostrarError(document.getElementById("pf-error"), error.message);
  }
}

function pintarPerfil(usuario) {
  const letras = iniciales(usuario.nombre);
  document.getElementById("perfil-avatar").textContent = letras;
  document.getElementById("perfil-nombre").textContent = usuario.nombre;
  document.getElementById("perfil-email").textContent = usuario.email;
  document.getElementById("perfil-iniciales").textContent = letras;
  document.getElementById("perfil-nombre-header").textContent = usuario.nombre;
  document.getElementById("pf-nombre").value = usuario.nombre;
  document.getElementById("pf-email").value = usuario.email;
}

function mostrarOk(elemento, mensaje) {
  elemento.textContent = mensaje;
  elemento.hidden = false;
}

function ocultarOk(elemento) {
  elemento.textContent = "";
  elemento.hidden = true;
}

function engancharPerfil() {
  const irAPerfil = () => {
    mostrarVista("vista-perfil");
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, "", "#vista-perfil");
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const volverAlPanel = () => {
    mostrarVista("vista-tareas");
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, "", "#vista-tareas");
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  document.getElementById("btn-perfil").addEventListener("click", irAPerfil);
  document.getElementById("btn-perfil-volver").addEventListener("click", volverAlPanel);
  document.getElementById("btn-perfil-cancelar").addEventListener("click", volverAlPanel);

  document.querySelectorAll("[data-perfil-tab]").forEach((boton) => {
    boton.addEventListener("click", () => {
      document.querySelectorAll("[data-perfil-tab]").forEach((otro) => {
        otro.classList.toggle("is-active", otro === boton);
      });
      const destino = boton.dataset.perfilTab === "datos" ? "panel-datos" : "panel-seguridad";
      document.getElementById(destino).scrollIntoView({ behavior: "smooth", block: "start" });
    });
  });

  document.querySelectorAll("#form-password [data-toggle]").forEach((boton) => {
    boton.addEventListener("click", () => {
      const campo = document.getElementById(boton.dataset.toggle);
      const oculto = campo.type === "password";
      campo.type = oculto ? "text" : "password";
      boton.classList.toggle("is-visible", oculto);
      boton.setAttribute("aria-label", oculto ? "Ocultar contraseña" : "Mostrar contraseña");
    });
  });

  document.getElementById("form-perfil").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const err = document.getElementById("pf-error");
    const ok = document.getElementById("pf-ok");
    ocultarError(err);
    ocultarOk(ok);

    const nombre = val("pf-nombre");
    const email = val("pf-email");
    if (!nombre || !email) {
      mostrarError(err, "El nombre y el correo electrónico son obligatorios");
      return;
    }

    const boton = document.getElementById("pf-guardar");
    boton.disabled = true;
    boton.textContent = "Guardando…";
    try {
      const usuario = await api(`${API.usuarios}/users/me`, {
        method: "PUT",
        body: JSON.stringify({ nombre, email }),
      });
      estado.usuario = usuario;
      pintarPerfil(usuario);
      mostrarOk(ok, "Datos actualizados correctamente");
    } catch (error) {
      mostrarError(err, error.message);
    } finally {
      boton.disabled = false;
      boton.textContent = "Guardar cambios";
    }
  });

  document.getElementById("form-password").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const formulario = document.getElementById("form-password");
    const err = document.getElementById("pw-error");
    const ok = document.getElementById("pw-ok");
    ocultarError(err);
    ocultarOk(ok);

    const actual = document.getElementById("pw-actual").value;
    const nueva = document.getElementById("pw-nueva").value;
    const confirmar = document.getElementById("pw-confirmar").value;

    if (!actual || !nueva || !confirmar) {
      mostrarError(err, "Completa los tres campos de contraseña");
      return;
    }
    if (nueva.length < 8) {
      mostrarError(err, "La nueva contraseña debe tener al menos 8 caracteres");
      return;
    }
    if (nueva !== confirmar) {
      mostrarError(err, "La nueva contraseña y su confirmación no coinciden");
      return;
    }

    const boton = document.getElementById("pw-guardar");
    boton.disabled = true;
    boton.textContent = "Actualizando…";
    try {
      const respuesta = await api(`${API.usuarios}/users/me/password`, {
        method: "PUT",
        body: JSON.stringify({ password_actual: actual, password_nueva: nueva }),
      });
      formulario.reset();
      mostrarOk(ok, (respuesta && respuesta.msg) || "Contraseña actualizada");
    } catch (error) {
      mostrarError(err, error.message);
    } finally {
      boton.disabled = false;
      boton.textContent = "Actualizar contraseña";
    }
  });
}

/* ---------------- Arranque ---------------- */
function engancharCierres() {
  document.querySelectorAll("[data-close]").forEach((boton) => {
    boton.addEventListener("click", () => {
      document.getElementById(boton.dataset.close)?.close();
    });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  // El botón de tema funciona en todas las páginas (incluida landing.html)
  engancharTema();

  // landing.html es una página de presentación: no hay sesión, panel ni modales
  // que inicializar, así que se sale antes de tocar la API (evita errores en consola).
  if (document.body.classList.contains("landing-body")) return;

  engancharCierres();
  if (document.getElementById("form-registro")) {
    initRegister();
  } else if (document.getElementById("form-login")) {
    initLogin();
  } else if (document.getElementById("lista")) {
    initApp();
  }
});
