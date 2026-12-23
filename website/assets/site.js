/* workplace-app.de: Menü, Einblenden beim Scrollen, Muster der Statusanzeige. Ohne Cookies. Besucherstatistik über Umami (siehe Datenschutz). */
(function () {
  var top = document.querySelector(".top");
  if (top) { var f = function () { top.classList.toggle("sc", window.scrollY > 8) }; f(); window.addEventListener("scroll", f, {passive: true}) }
  var m = document.querySelector(".menu"), n = document.querySelector(".nav");
  if (m && n) m.addEventListener("click", function () { var o = n.classList.toggle("open"); m.setAttribute("aria-expanded", o) });

  var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var els = document.querySelectorAll(".rv");
  if (!still && "IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target) } }) }, {rootMargin: "0px 0px -8% 0px"});
    els.forEach(function (e) { io.observe(e) });
  } else els.forEach(function (e) { e.classList.add("in") });

  /* Statusanzeige: wechselt durch die Zustände, die auch das Logo in der App zeigt */
  document.querySelectorAll("[data-status]").forEach(function (box) {
    var steps; try { steps = JSON.parse(box.getAttribute("data-status")) } catch (e) { return }
    var t = box.querySelector(".t"), i = 0;
    function show() {
      var s = steps[i % steps.length]; box.className = "status st-" + s[0]; t.style.opacity = 0;
      setTimeout(function () { t.textContent = s[1]; t.style.opacity = 1 }, 180); i++;
    }
    show(); if (!still) setInterval(show, 2600);
  });

  /* Bühne richtet sich beim Scrollen auf */
  var tilt = document.querySelector(".tilt");
  if (tilt) setTimeout(function () { tilt.classList.add("flat") }, still ? 0 : 700);

  /* Filme: Platzhalter wird zum Video, sobald eine Datei hinterlegt ist (data-src) */
  document.querySelectorAll(".film[data-src]").forEach(function (fm) {
    var src = fm.getAttribute("data-src"); if (!src) return;
    var mob = fm.getAttribute("data-src-m"); if (mob && window.matchMedia("(max-width:600px)").matches) src = mob;
    var ph = fm.querySelector(".ph");
    ph.addEventListener("click", function () {
      var v = document.createElement("video"); v.src = src; v.controls = true; v.autoplay = true; v.playsInline = true;
      var tr = fm.getAttribute("data-vtt"); if (tr) { var k = document.createElement("track"); k.kind = "captions"; k.src = tr; k.default = true; v.appendChild(k) }
      var ch = fm.getAttribute("data-chap"); if (ch) { var c = document.createElement("track"); c.kind = "chapters"; c.src = ch; v.appendChild(c) }
      ph.replaceWith(v);
    });
  });
})();
/* Design-Sets: wechseln alle 3 Sekunden, Klick wählt eins aus und hält an */
document.querySelectorAll(".dsw").forEach(function (w) {
  var bs = w.querySelectorAll(".dtabs button"), is = w.querySelectorAll(".dimgs img"), i = 0, t;
  function show(n) { i = n; bs.forEach(function (b, k) { b.classList.toggle("on", k === n) }); is.forEach(function (m, k) { m.classList.toggle("on", k === n); if (k === (n + 1) % is.length) m.loading = "eager" }) }
  bs.forEach(function (b, k) { b.addEventListener("click", function () { clearInterval(t); show(k) }) });
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches) t = setInterval(function () { show((i + 1) % is.length) }, 3000);
});
/* Datenschutz: Besucherstatistik (Umami) in diesem Browser ab- oder wieder einschalten.
   Umami sendet nichts, solange im Browserspeicher „umami.disabled“ gesetzt ist. Der Eintrag entsteht nur durch Klick. */
document.querySelectorAll("[data-umami-optout]").forEach(function (b) {
  var on = b.getAttribute("data-on"), off = b.getAttribute("data-off"), st = document.querySelector("[data-umami-state]");
  function get() { try { return localStorage.getItem("umami.disabled") === "1" } catch (e) { return false } }
  function paint() { var d = get(); b.textContent = d ? on : off; if (st) st.textContent = st.getAttribute(d ? "data-d" : "data-a") }
  b.addEventListener("click", function () { try { if (get()) localStorage.removeItem("umami.disabled"); else localStorage.setItem("umami.disabled", "1") } catch (e) {} paint() });
  paint();
});
/* Handbuch: Im langen Menü links steht das offene Kapitel gleich im Blick */
(function () { var n = document.querySelector(".hbnav"), a = n && n.querySelector("a.on"); if (a && n.scrollHeight > n.clientHeight) n.scrollTop = a.offsetTop - n.offsetTop - n.clientHeight / 2 })();
