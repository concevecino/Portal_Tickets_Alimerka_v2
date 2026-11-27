// Descarga de gráficas: añade botones SVG y PNG bajo cada <figure data-chart="nombre"> con un SVG dentro.
(function () {
  "use strict";

  function guardar(blob, nombre) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = nombre;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  function textoSvg(svg) {
    var copia = svg.cloneNode(true);
    copia.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + new XMLSerializer().serializeToString(copia);
  }

  function medidas(svg) {
    var vb = svg.viewBox && svg.viewBox.baseVal;
    if (vb && vb.width) return { w: vb.width, h: vb.height };
    var r = svg.getBoundingClientRect();
    return { w: r.width, h: r.height };
  }

  function descargarPng(svg, nombre, boton) {
    var m = medidas(svg), escala = 2;
    var img = new Image();
    var url = URL.createObjectURL(new Blob([textoSvg(svg)], { type: "image/svg+xml;charset=utf-8" }));
    boton.disabled = true;
    img.onload = function () {
      var canvas = document.createElement("canvas");
      canvas.width = Math.round(m.w * escala);
      canvas.height = Math.round(m.h * escala);
      var ctx = canvas.getContext("2d");
      ctx.fillStyle = "#FFFFFF";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(url);
      canvas.toBlob(function (blob) { guardar(blob, nombre + ".png"); boton.disabled = false; }, "image/png");
    };
    img.onerror = function () { URL.revokeObjectURL(url); boton.disabled = false; };
    img.src = url;
  }

  function boton(texto, etiqueta, accion) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "chart-download-button";
    b.textContent = texto;
    b.setAttribute("aria-label", etiqueta);
    b.addEventListener("click", function () { accion(b); });
    return b;
  }

  document.querySelectorAll("figure[data-chart]").forEach(function (fig) {
    var svg = fig.querySelector("svg");
    if (!svg) return;
    var nombre = fig.getAttribute("data-chart");
    var titulo = fig.getAttribute("data-title") || nombre;
    var barra = document.createElement("div");
    barra.className = "chart-downloads";
    var rotulo = document.createElement("span");
    rotulo.textContent = "Descargar:";
    barra.appendChild(rotulo);
    barra.appendChild(boton("SVG", "Descargar " + titulo + " en SVG", function () {
      guardar(new Blob([textoSvg(svg)], { type: "image/svg+xml" }), nombre + ".svg");
    }));
    barra.appendChild(boton("PNG", "Descargar " + titulo + " en PNG", function (b) { descargarPng(svg, nombre, b); }));
    fig.appendChild(barra);
  });
})();
