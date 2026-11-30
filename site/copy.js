// Adds a copy button to every code block. Progressive enhancement: without JavaScript, or
// without the Clipboard API, the page stays as it is. No network, no storage.
(function () {
  "use strict";
  if (!navigator.clipboard || !window.isSecureContext) return;

  var pt = (document.documentElement.lang || "").toLowerCase().indexOf("pt") === 0;
  var DONE = pt ? "Copiado" : "Copied";
  var FAIL = pt ? "Falhou" : "Failed";
  var ARIA = pt ? "Copiar o código" : "Copy the code";
  var SVG = "http://www.w3.org/2000/svg";
  // 16x16 outline icons drawn in currentColor: two stacked sheets, a check, a cross.
  var ICONS = {
    copy: ["M5.5 5.5h7v8h-7z", "M3.5 10.5v-8h7"],
    done: ["M3 8.5l3.2 3L13 4.5"],
    fail: ["M4 4l8 8", "M12 4l-8 8"]
  };

  function icon(name) {
    var svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 16 16");
    svg.setAttribute("width", "18");
    svg.setAttribute("height", "18");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    ICONS[name].forEach(function (d) {
      var path = document.createElementNS(SVG, "path");
      path.setAttribute("d", d);
      svg.appendChild(path);
    });
    return svg;
  }

  document.querySelectorAll("pre > code").forEach(function (code) {
    var pre = code.parentElement;
    var wrap = document.createElement("div");
    wrap.className = "codeblock";
    pre.parentNode.insertBefore(wrap, pre);
    wrap.appendChild(pre);

    var button = document.createElement("button");
    button.type = "button";
    button.className = "copy";
    button.setAttribute("aria-label", ARIA);
    button.title = ARIA;
    button.appendChild(icon("copy"));
    var status = document.createElement("span");
    status.className = "visually-hidden";
    status.setAttribute("aria-live", "polite");
    wrap.appendChild(button);
    wrap.appendChild(status);

    var timer;
    button.addEventListener("click", function () {
      navigator.clipboard.writeText(code.textContent.replace(/\n+$/, "")).then(
        function () { show("done", DONE); },
        function () { show("fail", FAIL); }
      );
    });

    function show(name, text) {
      button.replaceChildren(icon(name));
      button.classList.toggle("done", name === "done");
      status.textContent = text;
      clearTimeout(timer);
      timer = setTimeout(function () {
        button.replaceChildren(icon("copy"));
        button.classList.remove("done");
        status.textContent = "";
      }, 2000);
    }
  });
})();
