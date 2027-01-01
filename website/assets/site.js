/* workplace-app.de: Menü, Einblenden beim Scrollen, Muster der Statusanzeige. Ohne Cookies. Besucherstatistik über Umami (siehe Datenschutz). */
(function () {
  var top = document.querySelector(".top");
  if (top) { var f = function () { top.classList.toggle("sc", window.scrollY > 8) }; f(); window.addEventListener("scroll", f, {passive: true}) }
  var m = document.querySelector(".menu"), n = document.querySelector(".nav");
  if (m && n) {
    var all = [].slice.call(n.querySelectorAll(".ni.has")), breit = window.matchMedia("(min-width:1101px)");
    var set = function (ni, o) { ni.classList.toggle("open", o); ni.querySelector(".nb").setAttribute("aria-expanded", o) };
    var zu = function (ausser) { all.forEach(function (x) { if (x !== ausser) set(x, false) }) };
    var menu = function (o) { n.classList.toggle("open", o); m.setAttribute("aria-expanded", o); if (!o) zu() };
    m.addEventListener("click", function () { menu(!n.classList.contains("open")) });
    all.forEach(function (ni) {
      var t, perMaus = false, b = ni.querySelector(".nb");
      /* Breites Fenster: die Maus öffnet das Untermenü, beim Verlassen schließt es kurz verzögert */
      ni.addEventListener("pointerenter", function (e) { if (e.pointerType !== "mouse" || !breit.matches) return; clearTimeout(t); perMaus = !ni.classList.contains("open") || perMaus; zu(ni); set(ni, true) });
      ni.addEventListener("pointerleave", function (e) { if (e.pointerType !== "mouse" || !breit.matches) return; t = setTimeout(function () { perMaus = false; set(ni, false) }, 180) });
      /* Klick auf den Pfeil: auf und zu. Hat die Maus gerade erst geöffnet, bleibt es beim ersten Klick offen */
      b.addEventListener("click", function () { if (perMaus) { perMaus = false; return } var o = !ni.classList.contains("open"); zu(ni); set(ni, o) });
      ni.addEventListener("focusout", function (e) { if (breit.matches && e.relatedTarget && !ni.contains(e.relatedTarget)) set(ni, false) });
      ni.querySelector(".sub").addEventListener("click", function (e) { if (e.target.closest("a")) { clearTimeout(t); perMaus = false; menu(false) } });
    });
    document.addEventListener("click", function (e) { if (!n.contains(e.target) && !m.contains(e.target)) menu(false) });
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape") return;
      var o = n.querySelector(".ni.open"); if (o) { if (o.contains(document.activeElement)) o.querySelector(".nb").focus(); zu() } else if (n.classList.contains("open")) { menu(false); m.focus() }
    });
    breit.addEventListener("change", function () { menu(false) });
  }
  var hm = document.querySelector(".hbmob");
  if (hm) hm.addEventListener("click", function () { hm.setAttribute("aria-expanded", hm.parentNode.classList.toggle("open")) });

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
/* Bilder zum Durchklicken: wechseln von selbst, solange sie im Blick sind. Maus oder Tastatur darauf hält an, ein Klick wählt aus und beendet den Wechsel */
document.querySelectorAll(".dsw").forEach(function (w) {
  var bs = w.querySelectorAll(".dtabs button"), is = w.querySelectorAll(".dimgs a"), i = 0, t, seen = false, held = false, done = false;
  var pb = w.querySelector(".dpause"), stop = false, still = matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window);
  function fetch(n) { is[n].querySelectorAll("img[data-src]").forEach(function (m) { m.src = m.getAttribute("data-src"); m.removeAttribute("data-src") }) }
  /* Schleifen: laufen nur, solange ihr Bild zu sehen ist, und laden erst dann */
  function film(n) { return is[n].querySelector("video") }
  function play() {
    is.forEach(function (_, k) {
      var v = film(k); if (!v) return;
      if (k !== i || !seen || stop || still) return v.pause();
      if (v.hasAttribute("data-src")) { v.src = v.getAttribute("data-src"); v.removeAttribute("data-src"); v.muted = true; v.addEventListener("playing", function () { v.classList.add("live") }) }
      var p = v.play(); if (p) p.catch(function () {});
    });
    if (pb) pb.hidden = still || !film(i);
  }
  function show(n) { i = n; fetch(n); bs.forEach(function (b, k) { b.classList.toggle("on", k === n); b.setAttribute("aria-pressed", k === n) }); is.forEach(function (m, k) { m.classList.toggle("on", k === n) }); var v = film(n); if (v && v.src) v.currentTime = 0; play() }
  /* Bilder stehen vier Sekunden, eine Schleife läuft einmal ganz durch */
  function run() { clearTimeout(t); if (!seen || held || done || stop) return; var v = film(i), s = v ? Math.max(4, v.duration ? v.duration - v.currentTime : 10) : 4; t = setTimeout(function () { show((i + 1) % is.length); fetch((i + 1) % is.length); run() }, s * 1000) }
  function hold(h) { return function () { held = h; run() } }
  bs.forEach(function (b, k) { b.addEventListener("click", function () { done = true; run(); show(k) }) });
  if (still) return;
  if (pb) pb.addEventListener("click", function () { stop = !stop; pb.classList.toggle("off", stop); var x = pb.getAttribute(stop ? "data-play" : "data-pause"); pb.setAttribute("aria-label", x); pb.title = x; play(); run() });
  w.addEventListener("pointerenter", function (e) { if (e.pointerType === "mouse") hold(true)() }); w.addEventListener("pointerleave", hold(false));
  w.addEventListener("focusin", hold(true)); w.addEventListener("focusout", hold(false));
  new IntersectionObserver(function (es) { seen = es[es.length - 1].isIntersecting; if (seen) fetch(1); play(); run() }, {threshold: .5}).observe(w);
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
