/* Ordner des Vaults als Baum, für jede Stelle derselbe: Speicherort wählen, Datei verschieben, Ordner links im Editor.
   folMount(id, o) zeichnet in das Element mit dieser id. Ein Ordner wird erst gelesen, wenn er aufgeklappt wird.
   o: sel    gewählter Ordner
      pick   dir => …, ein Klick auf den Namen wählt den Ordner. Ohne pick klappt der Klick ihn nur auf.
      files  true: auch Dateien zeigen. Nur dann steht „Leer“ da, wo wirklich nichts liegt
      max    so viele Dateien je Ordner, 0 heißt alle
      row    f => HTML für eine Datei
      cur    offene Datei, der Weg dorthin ist aufgeklappt
      drop   (rel, dir) => …, eine Datei wurde auf einen Ordner gezogen
      all    Name der obersten Zeile für alle Ordner zusammen, gewählt ist dann ""
      any    true: Auch Ordner, in die nichts von Hand kommt, lassen sich wählen (zum Ansehen)
      root   Ordner, mit dem der Baum beginnt, sonst der ganze Vault
      tag    dir => HTML hinter dem Namen
      count  dir => Zahl der neuen Dateien darin, total() für die oberste Zeile, tip() für den Zeitraum
   Gelesen vor dem Programm in cockpit.html. */
"use strict";
const FOL = {}, folUp = r => r.split("/").slice(0, -1).join("/");
const folWay = r => r.split("/").map((_, i, L) => L.slice(0, i + 1).join("/"));
function folMount(id, o){ const F = FOL[id] = Object.assign(FOL[id] || {open: {}, at: {}, top: 0}, {pick: null, files: false, max: 0, row: null, drop: null, cur: "", sel: "", all: "", any: false, count: null, root: "", tag: null}, o), el = document.getElementById(id); if(!el) return;
 const goal = F.sel || folUp(F.cur); if(goal && F.goal !== goal){ F.goal = goal; F.show = true; (F.sel ? [...folWay(goal).slice(0, -1)] : folWay(goal)).forEach(d => { F.open[d] = true }) }
 el.onscroll = () => { F.top = el.scrollTop }; el.onkeydown = e => { const a = e.target.closest(".folr"); if(a && e.target === a && (e.key === "Enter" || e.key === " ")){ e.preventDefault(); a.click() } };
 if(F.drop){ const hit = e => e.target.closest && e.target.closest(".folr:not(.no)"), off = () => el.querySelectorAll(".over").forEach(x => x.classList.remove("over"));
  el.ondragstart = e => { const a = e.target.closest && e.target.closest("[data-rel]"); if(a){ F.drag = a.dataset.rel; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", F.drag) } }; el.ondragend = () => { F.drag = ""; off() };
  el.ondragover = e => { if(!F.drag) return; off(); const a = hit(e); if(a){ e.preventDefault(); a.classList.add("over") } }; el.ondrop = e => { if(!F.drag) return; e.preventDefault(); const a = hit(e), r = F.drag; F.drag = ""; off(); if(a && a.dataset.dir !== folUp(r)) F.drop(r, a.dataset.dir) } }
 folPaint(id); folLoad(id, F.root) }
/* Reads a folder and every open one inside it. fresh: read again what is already known */
async function folLoad(id, dir, fresh){ const F = FOL[id]; if(!F.at[dir] || fresh){ try { F.at[dir] = await API("/api/v2/place/level", {dir, files: F.files}) } catch(e){ if(dir === F.root) F.err = e.message; delete F.open[dir]; return folPaint(id) } F.err = ""; folPaint(id) }
 await Promise.all(F.at[dir].dirs.filter(d => F.open[d.rel]).map(d => folLoad(id, d.rel, fresh))) }
const folFresh = id => FOL[id] && document.getElementById(id) ? folLoad(id, FOL[id].root, true) : null;
const folNew = (n, F) => n ? `<em class="nw" title="${esc(F.tip())}">${n} neu</em>` : "";
const folAll = id => { const F = FOL[id], on = !F.sel; return F.all ? `<div class="folr${on ? " on" : ""}" role="button" tabindex="0" data-dir="" data-act="folPick" data-arg="${esc(id + "|")}" ${on ? 'aria-current="true"' : ""} style="padding-left:4px"><i class="folc"></i>${ic("folder")}<span>${esc(F.all)}</span>${F.count ? folNew(F.total(), F) : ""}</div>` : "" };
function folRows(id, dir, t){ const F = FOL[id], L = F.at[dir]; if(!L) return `<div class="mute small folw" style="padding-left:${10 + t * 10}px">Lade Ordner …</div>`;
 return L.dirs.map(d => { const o = !!F.open[d.rel], more = d.more || F.files, on = F.sel === d.rel, no = F.pick && d.no && !F.any, k = F.count ? F.count(d.rel) : 0;
  return `<div class="folr${on ? " on" : ""}${d.no && !F.any ? " no" : ""}" role="button" tabindex="0" data-dir="${esc(d.rel)}" data-act="${F.pick && !no ? "folPick" : "folTog"}" data-arg="${esc(id + "|" + d.rel)}" ${on ? 'aria-current="true"' : ""}${no ? ' title="Hier legt work/place selbst ab, der Ordner lässt sich nicht wählen"' : ""} style="padding-left:${4 + t * 10}px">${more ? `<i class="folc${o ? " o" : ""}" role="button" aria-label="${o ? "Zuklappen" : "Aufklappen"}" data-act="folTog" data-arg="${esc(id + "|" + d.rel)}">›</i>` : '<i class="folc"></i>'}${ic("folder")}<span data-noi18n${no ? "" : ` title="${esc(d.rel)}"`}>${esc(d.name)}</span>${F.tag ? F.tag(d.rel) : ""}${F.count ? folNew(k, F) : on ? ic("check") : ""}</div>${o ? folRows(id, d.rel, t + 1) : ""}` }).join("")
  + (F.files ? (F.max ? L.files.slice(0, F.max) : L.files).map(f => `<div class="folf" draggable="${!!F.drop}" data-rel="${esc(f.rel)}" style="padding-left:${t * 10}px">${F.row(f)}</div>`).join("") + (F.max && L.files.length > F.max ? `<div class="mute small folw" style="padding-left:${10 + t * 10}px">Und ${L.files.length - F.max} weitere.</div>` : "") : "") || (F.files && dir !== F.root ? `<div class="mute small folw" style="padding-left:${10 + t * 10}px">Leer</div>` : "") }
function folPaint(id){ const F = FOL[id], el = document.getElementById(id); if(!el) return; const f = document.activeElement, k = el.contains(f) ? f.dataset.dir : undefined, r = el.contains(f) ? f.dataset.rel : undefined, H = F.err ? `<p class="err">${esc(F.err)}</p>` : folAll(id) + folRows(id, F.root, 0);
 if(el.folH !== H || !el.firstChild){ el.folH = H; el.innerHTML = H; el.scrollTop = F.top }      // nothing new: the rows stay, a double click needs them
 if(k !== undefined){ const a = [...el.querySelectorAll(".folr")].find(x => x.dataset.dir === k); if(a) a.focus({preventScroll: true}) }
 if(r !== undefined){ const a = [...el.querySelectorAll(".folf [data-rel]")].find(x => x.dataset.rel === r); if(a) a.focus({preventScroll: true}) }
 if(F.show){ const a = el.querySelector(".folr.on") || F.cur && [...el.querySelectorAll(".folf")].find(x => x.dataset.rel === F.cur); if(a){ F.show = false; el.scrollTop = Math.max(0, a.getBoundingClientRect().top - el.getBoundingClientRect().top + el.scrollTop - 60); F.top = el.scrollTop } } }
const FOLACT = {
 folTog: a => { const i = a.indexOf("|"), id = a.slice(0, i), d = a.slice(i + 1), F = FOL[id]; F.open[d] = !F.open[d]; folPaint(id); if(F.open[d]) return folLoad(id, d) },
 folPick: a => { const i = a.indexOf("|"), F = FOL[a.slice(0, i)]; F.sel = a.slice(i + 1); if(F.any && F.sel && !F.open[F.sel]){ F.open[F.sel] = true; folPaint(a.slice(0, i)); folLoad(a.slice(0, i), F.sel) } else if(F.any) folPaint(a.slice(0, i)); return F.pick(F.sel) }
};
