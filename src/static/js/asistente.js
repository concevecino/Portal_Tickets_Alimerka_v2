/* Asistente de decisiones flotante (manager).
 * Pinta todo con textContent (nunca HTML de la respuesta) y solo enlaza rutas internas /manager.
 * Guarda la conversación en sessionStorage como comodidad; si el navegador lo bloquea, el chat
 * sigue funcionando mientras la página esté abierta.
 */
(function () {
  "use strict";

  var root = document.querySelector("[data-bot]");
  if (!root) { return; }

  var api = root.getAttribute("data-api");
  var panel = root.querySelector(".bot-panel");
  var log = root.querySelector("[data-bot-log]");
  var form = root.querySelector("[data-bot-form]");
  var input = root.querySelector("#bot-input");
  var launcher = root.querySelector(".bot-launcher");
  var clearButton = root.querySelector("[data-bot-clear]");
  var STORAGE_KEY = "alimerka-asistente-decisiones";
  var OPEN_KEY = "alimerka-asistente-abierto";

  var messages = [];
  var suggestions = null;
  var busy = false;

  function leer(clave, defecto) {
    try { var v = sessionStorage.getItem(clave); return v === null ? defecto : JSON.parse(v); }
    catch (e) { return defecto; }
  }
  function guardar(clave, valor) {
    try { sessionStorage.setItem(clave, JSON.stringify(valor)); } catch (e) { /* bloqueado: solo memoria */ }
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined && text !== null) { node.textContent = text; }
    return node;
  }

  function row(side) {
    var r = el("div", "chat-row chat-row--" + side);
    if (side === "bot") { r.appendChild(el("span", "chat-avatar", "A")); }
    var bubble = el("div", "chat-bubble");
    r.appendChild(bubble);
    return { row: r, bubble: bubble };
  }

  function saludo() {
    var p = row("bot");
    p.bubble.appendChild(el("p", "chat-name", "Asistente de decisiones"));
    p.bubble.appendChild(el("p", null, "Hola. Te ayudo a decidir con los datos del portal: carga prevista por campaña, personal necesario, qué atender primero, servicios a reforzar, turnos y qué modelo de predicción usar."));
    return p.row;
  }

  function respuestaBot(r) {
    var p = row("bot");
    p.bubble.appendChild(el("p", "chat-name", r.titulo || "Respuesta"));
    (r.parrafos || []).forEach(function (t) { p.bubble.appendChild(el("p", null, t)); });
    if (r.decision) { p.bubble.appendChild(el("p", "chat-decision", "Recomendación: " + r.decision)); }
    (r.avisos || []).forEach(function (t) { p.bubble.appendChild(el("p", "chat-note", t)); });
    if (r.fuente) { p.bubble.appendChild(el("p", "chat-source", "Fuente: " + r.fuente)); }
    if (r.enlace && typeof r.enlace.url === "string" && r.enlace.url.indexOf("/manager") === 0) {
      var a = el("a", "chat-link", r.enlace.texto || "Ver más");
      a.href = r.enlace.url;
      p.bubble.appendChild(a);
    }
    return p.row;
  }

  function mensajeUsuario(texto) {
    var p = row("user");
    p.bubble.appendChild(el("p", null, texto));
    return p.row;
  }

  function escribiendo() {
    var p = row("bot");
    var puntos = el("span", "chat-typing");
    puntos.setAttribute("aria-label", "Calculando");
    for (var i = 0; i < 3; i++) { puntos.appendChild(el("span")); }
    p.bubble.appendChild(puntos);
    return p.row;
  }

  function sugerencias() {
    var box = el("div", "chat-suggestions bot-suggestions");
    box.setAttribute("aria-label", "Preguntas sugeridas");
    (suggestions || []).forEach(function (texto) {
      var chip = el("button", "chat-chip", texto);
      chip.type = "button";
      chip.addEventListener("click", function () { preguntar(texto); });
      box.appendChild(chip);
    });
    return box;
  }

  function render() {
    log.textContent = "";
    log.appendChild(saludo());
    if (messages.length === 0) { log.appendChild(sugerencias()); }
    messages.forEach(function (m) {
      log.appendChild(m.tipo === "user" ? mensajeUsuario(m.texto) : respuestaBot(m.respuesta));
    });
    if (busy) { log.appendChild(escribiendo()); }
    log.scrollTop = log.scrollHeight;
  }

  function fetchJson(url) {
    return fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) {
        if (!r.ok || (r.headers.get("content-type") || "").indexOf("json") < 0) { throw new Error("HTTP " + r.status); }
        return r.json();
      });
  }

  function cargarSugerencias() {
    if (suggestions) { return Promise.resolve(); }
    return fetchJson(api).then(function (d) { suggestions = d.preguntas || []; })
      .catch(function () { suggestions = []; });
  }

  function preguntar(texto) {
    texto = (texto || "").trim();
    if (!texto || busy) { return; }
    busy = true;
    messages.push({ tipo: "user", texto: texto });
    guardar(STORAGE_KEY, messages);
    render();
    fetchJson(api + "?pregunta=" + encodeURIComponent(texto))
      .then(function (d) { messages.push({ tipo: "bot", respuesta: d }); })
      .catch(function () {
        messages.push({ tipo: "bot", respuesta: {
          titulo: "No he podido responder",
          parrafos: ["Puede que la sesión haya caducado o que el servidor esté ocupado. Recarga la página e inténtalo de nuevo."]
        } });
      })
      .then(function () {
        busy = false;
        guardar(STORAGE_KEY, messages);
        render();
        input.focus();
      });
  }

  function abrir(abierto) {
    panel.hidden = !abierto;
    launcher.setAttribute("aria-expanded", abierto ? "true" : "false");
    guardar(OPEN_KEY, abierto);
    if (abierto) {
      cargarSugerencias().then(function () { render(); input.focus(); });
    }
  }

  root.querySelectorAll("[data-bot-toggle]").forEach(function (b) {
    b.addEventListener("click", function () { abrir(panel.hidden); });
  });
  clearButton.addEventListener("click", function () {
    messages = [];
    guardar(STORAGE_KEY, messages);
    render();
    input.focus();
  });
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var t = input.value;
    input.value = "";
    preguntar(t);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !panel.hidden) { abrir(false); launcher.focus(); }
  });

  messages = leer(STORAGE_KEY, []);
  if (!Array.isArray(messages)) { messages = []; }
  if (leer(OPEN_KEY, false)) { abrir(true); }  // sigue abierto al cambiar de pantalla
})();
