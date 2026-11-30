// Adds a copy button to every code block. Progressive enhancement: without JavaScript, or
// without the Clipboard API, the page stays as it is. No network, no storage.
(function () {
  "use strict";
  if (!navigator.clipboard || !window.isSecureContext) return;

  var pt = (document.documentElement.lang || "").toLowerCase().indexOf("pt") === 0;
  var LABEL = pt ? "Copiar" : "Copy";
  var DONE = pt ? "Copiado" : "Copied";
  var FAIL = pt ? "Falhou" : "Failed";
  var ARIA = pt ? "Copiar o código" : "Copy the code";

  document.querySelectorAll("pre > code").forEach(function (code) {
    var pre = code.parentElement;
    var wrap = document.createElement("div");
    wrap.className = "codeblock";
    pre.parentNode.insertBefore(wrap, pre);
    wrap.appendChild(pre);

    var button = document.createElement("button");
    button.type = "button";
    button.className = "copy";
    button.textContent = LABEL;
    button.setAttribute("aria-label", ARIA);
    var status = document.createElement("span");
    status.className = "visually-hidden";
    status.setAttribute("aria-live", "polite");
    wrap.appendChild(button);
    wrap.appendChild(status);

    var timer;
    button.addEventListener("click", function () {
      navigator.clipboard.writeText(code.textContent.replace(/\n+$/, "")).then(
        function () { show(DONE); },
        function () { show(FAIL); }
      );
    });

    function show(text) {
      button.textContent = text;
      status.textContent = text;
      clearTimeout(timer);
      timer = setTimeout(function () {
        button.textContent = LABEL;
        status.textContent = "";
      }, 2000);
    }
  });
})();
