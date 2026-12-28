/* Ordner des Vaults als Baum, für jede Stelle derselbe: Speicherort wählen, Datei verschieben, Ordner links im Editor.
   folMount(id, o) zeichnet in das Element mit dieser id. Ein Ordner wird erst gelesen, wenn er aufgeklappt wird.
   o: sel    gewählter Ordner
      pick   dir => …, ein Klick auf den Namen wählt den Ordner. Ohne pick klappt der Klick ihn nur auf.
      files  true: auch Dateien zeigen
      row    f => HTML für eine Datei
      cur    offene Datei, der Weg dorthin ist aufgeklappt
      drop   (rel, dir) => …, eine Datei wurde auf einen Ordner gezogen
   Gelesen vor dem Programm in cockpit.html. */
"use strict";
const FOL = {}, folUp = r => r.split("/").slice(0, -1).join("/");
const folWay = r => r.split("/").map((_, i, L) => L.slice(0, i + 1).join("/"));
function folMount(id, o){ const F = FOL[id] = Object.assign(FOL[id] || {open: {}, at: {}, top: 0}, {pick: null, files: false, row: null, drop: null, cur: "", sel: ""}, o), el = document.getElementById(id); if(!el) return;
 const goal = F.sel || folUp(F.cur); if(goal && F.goal !== goal){ F.goal = goal; F.show = true; (F.sel ? [...folWay(goal).slice(0, -1)] : folWay(goal)).forEach(d => { F.open[d] = true }) }
 el.onscroll = () => { F.top = el.scrollTop }; el.onkeydown = e => { const a = e.target.closest(".folr"); if(a && e.target === a && (e.key === "Enter" || e.key === " ")){ e.preventDefault(); a.click() } };
 if(F.drop){ const hit = e => e.target.closest && e.target.closest(".folr:not(.no)"), off = () => el.querySelectorAll(".over").forEach(x => x.classList.remove("over"));
  el.ondragstart = e => { const a = e.target.closest && e.target.closest("[data-rel]"); if(a){ F.drag = a.dataset.rel; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", F.drag) } }; el.ondragend = () => { F.drag = ""; off() };
  el.ondragover = e => { if(!F.drag) return; off(); const a = hit(e); if(a){ e.preventDefault(); a.classList.add("over") } }; el.ondrop = e => { if(!F.drag) return; e.preventDefault(); const a = hit(e), r = F.drag; F.drag = ""; off(); if(a && a.dataset.dir !== folUp(r)) F.drop(r, a.dataset.dir) } }
 folPaint(id); folLoad(id, "") }
/* Reads a folder and every open one inside it. fresh: read again what is already known */
async function folLoad(id, dir, fresh){ const F = FOL[id]; if(!F.at[dir] || fresh){ try { F.at[dir] = await API("/api/v2/place/level", {dir, files: F.files}) } catch(e){ if(!dir) F.err = e.message; delete F.open[dir]; return folPaint(id) } F.err = ""; folPaint(id) }
 await Promise.all(F.at[dir].dirs.filter(d => F.open[d.rel]).map(d => folLoad(id, d.rel, fresh))) }
const folFresh = id => FOL[id] && document.getElementById(id) ? folLoad(id, "", true) : null;
function folRows(id, dir, t){ const F = FOL[id], L = F.at[dir]; if(!L) return `<div class="mute small folw" style="padding-left:${10 + t * 10}px">Lade Ordner …</div>`;
 return L.dirs.map(d => { const o = !!F.open[d.rel], more = d.more || F.files, on = F.sel === d.rel, no = F.pick && d.no;
  return `<div class="folr${on ? " on" : ""}${d.no ? " no" : ""}" role="button" tabindex="0" data-dir="${esc(d.rel)}" data-act="${F.pick && !d.no ? "folPick" : "folTog"}" data-arg="${esc(id + "|" + d.rel)}" ${on ? 'aria-current="true"' : ""} title="${no ? "Hier legt work/place selbst ab, der Ordner lässt sich nicht wählen" : esc(d.rel)}" style="padding-left:${4 + t * 10}px">${more ? `<i class="folc${o ? " o" : ""}" role="button" aria-label="${o ? "Zuklappen" : "Aufklappen"}" data-act="folTog" data-arg="${esc(id + "|" + d.rel)}">›</i>` : '<i class="folc"></i>'}${ic("folder")}<span data-noi18n>${esc(d.name)}</span>${on ? ic("check") : ""}</div>${o ? folRows(id, d.rel, t + 1) : ""}` }).join("")
  + (F.files ? L.files.map(f => `<div class="folf" draggable="${!!F.drop}" data-rel="${esc(f.rel)}" style="padding-left:${t * 10}px">${F.row(f)}</div>`).join("") : "") || (dir ? `<div class="mute small folw" style="padding-left:${10 + t * 10}px">Leer</div>` : "") }
function folPaint(id){ const F = FOL[id], el = document.getElementById(id); if(!el) return; const f = document.activeElement, k = el.contains(f) && f.dataset.dir; el.innerHTML = F.err ? `<p class="err">${esc(F.err)}</p>` : folRows(id, "", 0); el.scrollTop = F.top;
 if(k){ const a = [...el.querySelectorAll(".folr")].find(x => x.dataset.dir === k); if(a) a.focus({preventScroll: true}) }
 if(F.show){ const a = el.querySelector(".folr.on") || F.cur && [...el.querySelectorAll(".folf")].find(x => x.dataset.rel === F.cur); if(a){ F.show = false; el.scrollTop = Math.max(0, a.getBoundingClientRect().top - el.getBoundingClientRect().top + el.scrollTop - 60); F.top = el.scrollTop } } }
const FOLACT = {
 folTog: a => { const i = a.indexOf("|"), id = a.slice(0, i), d = a.slice(i + 1), F = FOL[id]; F.open[d] = !F.open[d]; folPaint(id); if(F.open[d]) return folLoad(id, d) },
 folPick: a => { const i = a.indexOf("|"), F = FOL[a.slice(0, i)]; F.sel = a.slice(i + 1); return F.pick(F.sel) }
};
