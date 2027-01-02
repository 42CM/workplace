/* „Einsatz und Ergebnis“: every project in one field, effort to the right, results upwards, with a trail from the period before.
   Effort are the entries of the work review (bilStat in cockpit.html). Results are decisions, reached milestones and documents of one's own (bilanz.py).
   Everything here is calculated from AN.bilanz, nothing is stored. */
"use strict";
const RESULT_KINDS = {b: ["Entscheidung", "Entscheidungen"], m: ["Meilenstein", "Meilensteine"], d: ["eigenes Dokument", "eigene Dokumente"]}, FIELD_MAX = 12, FIELD = {sel: null};
/* The results of a period, the only place that decides what a result is: [{p project number, k kind, d day, t title, r file}] */
function projectResults(B, from, to){ const inside = d => d >= from && d <= to;
 return B.items.filter(x => x[2] === "b" && x[1] >= 0 && inside(x[0])).map(x => ({p: x[1], k: "b", d: x[0], t: x[3], r: x[4]}))
  .concat((B.marks || []).filter(m => m[2] === "milestone" && m[13] && m[13].state === "done" && m[1] >= 0 && inside(m[0])).map(m => ({p: m[1], k: "m", d: m[0], t: m[3], r: ""})))
  .concat(B.docs.filter(d => d.p >= 0 && inside(d.d)).map(d => ({p: d.p, k: "d", d: d.d, t: d.n || d.t, r: d.r}))).sort((a, b) => b.d < a.d ? -1 : 1) }
/* One row per project with effort n and results r, the period before as n0 and r0 (null without a comparison) */
function effortRows(s){ const before = s.V ? [bilTag(s.ab, -7 * s.r), bilTag(s.ab, -7 * s.r + s.tage - 1)] : null, now = projectResults(s.B, s.ab, TODAY), old = before ? projectResults(s.B, ...before) : [];
 const n = new Map(s.rk), rows = s.B.proj.map((p, i) => ({i, p, n: n.get(i) || 0, L: now.filter(x => x.p === i), n0: before ? s.vk.get(i) || 0 : null, r0: before ? old.filter(x => x.p === i).length : null})).filter(x => x.n || x.L.length);
 rows.forEach(x => { x.r = x.L.length }); return rows.sort((a, b) => b.n + b.r * 3 - a.n - a.r * 3) }
const fieldOk = () => store.get("field.ok", {});
/* What stands out. Too few entries say nothing, shared projects and private ones are never rated. */
function effortFindings(rows){ const T = rows.reduce((a, x) => a + x.n, 0), R = rows.reduce((a, x) => a + x.r, 0), avg = T ? R / T : 0, ok = fieldOk();
 const fair = rows.filter(x => !["mitarbeit", "experte"].includes(x.p.r) && !x.p.z);
 const low = R >= 3 ? fair.filter(x => x.n >= 8 && x.n >= T * .12 && x.r / x.n <= avg / 2 && !((ok[x.p.n] || 0) > Date.now())).sort((a, b) => b.n - a.n)[0] : null;
 const high = R >= 3 ? fair.filter(x => x.n >= 3 && x.r >= 2 && x.r / x.n >= avg * 1.5).sort((a, b) => b.r / b.n - a.r / a.n)[0] : null;
 /* documents only know their last saving, so an earlier period shows too few of them: growth has to show in decisions and milestones */
 const firm = x => x.L.filter(y => y.k !== "d").length, grow = fair.filter(x => x !== low && x !== high && x.n0 >= 3 && x.n >= x.n0 * 1.2 && firm(x) > x.r0).sort((a, b) => b.n - a.n)[0];
 return {T, R, avg, low, high, grow} }
const resultsN = n => bilN(n, ["Ergebnis", "Ergebnisse"]), entriesN = n => bilN(n, ["Eintrag", "Einträge"]);
const perTen = x => dz(x.n ? Math.round(x.r / x.n * 100) / 10 : 0);
function fieldSide(s, rows, F){ const sel = rows.find(x => x.i === FIELD.sel), art = (h, t, x = "") => `<article><h3>${h}</h3><p>${t}</p>${x}</article>`;
 if(!sel){ const L = [];
  if(F.low) L.push(art("Viel Einsatz, wenig Ergebnis", `${esc(F.low.p.n)}: ${entriesN(F.low.n)}, ${resultsN(F.low.r)}.${F.low.n0 != null ? ` ${bilVor().replace(/^i/, "I")}: ${entriesN(F.low.n0)}, ${resultsN(F.low.r0)}.` : ""}`, `<div class="effb">${F.low.p.b ? "" : `<button class="hbtn p" data-act="fieldTask" data-arg="${esc(F.low.p.n)}">Aufgabe daraus</button>`}<button class="hbtn" data-act="fieldOk" data-arg="${esc(F.low.p.n)}" title="Vier Wochen lang nicht mehr darauf hinweisen">Passt so</button></div>`));
  if(F.high) L.push(art("Wenig Einsatz, viel Ergebnis", `${esc(F.high.p.n)}: ${perTen(F.high)} Ergebnisse je zehn Einträge. Dein Durchschnitt liegt bei ${dz(Math.round(F.avg * 100) / 10)}.`));
  if(F.grow) L.push(art("Auf gutem Weg", `${esc(F.grow.p.n)}: Einsatz und Ergebnisse sind gewachsen, von ${F.grow.n0} auf ${F.grow.n} Einträge und von ${F.grow.r0} auf ${resultsN(F.grow.r)}.`));
  if(!L.length) L.push(art(F.R < 3 ? "Noch zu wenige Ergebnisse" : "Nichts fällt aus dem Rahmen", F.R < 3 ? "Ab drei Ergebnissen vergleicht work/place deine Projekte. Trage erreichte Meilensteine im Projekt ein und halte Entscheidungen in deinen Notizen fest." : "Kein Projekt weicht deutlich von deinem Durchschnitt ab."));
  return L.join("") + `<p class="mute small">Ein Klick auf ein Projekt zeigt, was dahintersteht.</p>` }
 const plan = (s.B.plans || {})[sel.i], tags = bilZaehl((AN.notes || []).filter(n => n.fd && n.d >= s.ab && (n.pj || []).includes(sel.p.n)).flatMap(n => n.tags || []).filter(t => !(AN.name_tags || []).includes(t)), x => x).slice(0, 5);
 const all = FIELD.all ? sel.L : sel.L.slice(0, 6);
 return `<article><h3 class="effn">${esc(sel.p.n)}<button class="ibtn" data-act="fieldPick" data-arg="${sel.i}" title="Zurück zur Übersicht" aria-label="Zurück zur Übersicht">×</button></h3>${sel.p.k ? `<p>${esc(sel.p.k)}</p>` : ""}
  <dl><dt>Einträge</dt><dd>${sel.n}</dd><dt>Ergebnisse</dt><dd>${sel.r}</dd>${sel.n ? `<dt>Ergebnisse je zehn Einträge</dt><dd>${perTen(sel)}</dd>` : ""}${sel.n0 != null ? `<dt>Einträge ${bilVor()}</dt><dd>${sel.n0}</dd><dt>Ergebnisse ${bilVor()}</dt><dd>${sel.r0}</dd>` : ""}</dl>
  ${sel.r ? `<div class="bild">${all.map(x => x.r ? `<button class="bile" data-act="bilOpen" data-arg="${esc(x.r)}"><small>${dm(x.d)}</small><span>${esc(x.t)}<small>${RESULT_KINDS[x.k][0]}</small></span></button>` : `<div class="bile" style="cursor:default"><small>${dm(x.d)}</small><span>${esc(x.t)}<small>${RESULT_KINDS[x.k][0]}</small></span></div>`).join("")}</div>${sel.r > 6 ? `<button class="hbtn" data-act="fieldAll">${FIELD.all ? "Weniger zeigen" : "Alle zeigen"}</button>` : ""}`
   : `<p>Noch kein Ergebnis in diesem Zeitraum.${!sel.p.b && !(plan && plan.milestones && plan.milestones.length) ? " Im Projektplan steht kein offener Meilenstein." : ""}</p>`}
  ${tags.length ? `<p class="small mute">Themen in den Notizen dazu</p><div class="efft">${tags.map(([t]) => `<button class="hbtn" data-act="radPick" data-arg="thema|${esc(t)}">${esc(t)}</button>`).join("")}</div>` : ""}
  ${sel.p.b ? "" : `<div class="effb"><button class="hbtn p" data-act="wpGo" data-arg="${esc(sel.p.n)}">Projekt öffnen</button></div>`}</article>` }
/* Steps of an axis: 1, 2, 5, 10 … with at most five labels */
const axisStep = mx => [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000].find(v => mx / v <= 5) || Math.ceil(mx / 5);
function fieldSvg(s, rows, F, W){ const sm = W < 560, H = sm ? 400 : 470, x0 = 30, y1 = H - 46, mx = Math.max(5, ...rows.flatMap(x => [x.n, x.n0 || 0])) * 1.12, my = Math.max(3, ...rows.flatMap(x => [x.r, x.r0 || 0])) * 1.16;
 const X = v => x0 + v / mx * (W - x0 - 10), Y = v => y1 - v / my * (y1 - 14), f = v => v.toFixed(1), a = F.avg;
 const N = rows.map(x => ({x: X(x.n), y: Y(x.r), r: 9 + Math.min(11, x.r * .8), row: x, c: s.farbe(x.i), label: rxShort(x.p.n, sm ? 16 : 30), order: x.n > mx * .6 ? ["left", "above", "below", "right"] : ["right", "above", "below", "left"]}));
 /* equal numbers would lie on top of each other: push them apart a little, the number in the circle and the hint stay exact */
 for(let k = 0; k < 60; k++) N.forEach((p, i) => N.slice(i + 1).forEach(q => { const dx = q.x - p.x || .5 + i * .1, dy = q.y - p.y, d = Math.hypot(dx, dy) || 1, over = p.r + q.r + 3 - d; if(over > 0){ const m = over / 2 / d; p.x -= dx * m; q.x += dx * m; p.y -= dy * m * .5; q.y += dy * m * .5 } }));
 N.forEach(p => { p.x = Math.max(x0 + p.r, Math.min(W - p.r - 2, p.x)); p.y = Math.max(p.r, Math.min(y1 - 2, p.y)) });
 placeNames(N, [x0 + 2, 0, W, y1 + 8]);
 let g = `<defs><linearGradient id="effhi" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#1f4fd0" stop-opacity=".13"/><stop offset="1" stop-color="#1f4fd0" stop-opacity="0"/></linearGradient><linearGradient id="efflo" x1="1" x2="0" y1="1" y2="0"><stop offset="0" stop-color="#e08a3c" stop-opacity=".2"/><stop offset=".8" stop-color="#e08a3c" stop-opacity="0"/></linearGradient>`
  + N.filter(p => p.row.n0).map(p => `<linearGradient id="efft${p.row.i}" gradientUnits="userSpaceOnUse" x1="${f(X(p.row.n0))}" y1="${f(Y(p.row.r0))}" x2="${f(p.x)}" y2="${f(p.y + .1)}"><stop offset="0" stop-color="${p.c}" stop-opacity="0"/><stop offset="1" stop-color="${p.c}" stop-opacity=".6"/></linearGradient>`).join("") + "</defs>";
 if(a){ const xe = Math.min(mx, my / a), E = `${f(X(xe))} ${f(Y(xe * a))}`, O = `${x0} ${y1}`, corner = `${f(X(mx))} ${f(Y(my))}`;
  g += `<path d="M${O}L${E}${xe < mx ? "" : `L${corner}`}L${x0} ${f(Y(my))}Z" fill="url(#effhi)"/><path d="M${O}L${E}${xe < mx ? `L${corner}` : ""}L${f(X(mx))} ${y1}Z" fill="url(#efflo)"/><path d="M${O}L${E}" class="effd"/>` }
 g += `<path d="M${x0} 8V${y1}H${W}" class="effa"/>`; const sy = axisStep(my), sx = axisStep(mx);
 for(let v = sy; v <= my; v += sy) g += `<text class="bilt" x="${x0 - 8}" y="${f(Y(v) + 4)}" text-anchor="end">${v}</text>`; for(let v = sx; v <= mx * .97; v += sx) g += `<text class="bilt" x="${f(X(v))}" y="${y1 + 18}" text-anchor="middle">${v}</text>`;
 g += `<text class="bilt" x="${W - 2}" y="${y1 + 38}" text-anchor="end">Einsatz in Einträgen</text>${a ? `<text class="bilt" x="${x0 + 10}" y="20">bringt viel hervor</text><text class="bilt" x="${W - 8}" y="${y1 - 10}" text-anchor="end">kostet viel</text>` : ""}`;
 return `<svg id="efffield" class="${FIELD.sel != null ? "dim" : ""}" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="group" aria-label="Einsatz und Ergebnis je Projekt">${g}${N.map(p => { const x = p.row, ax = X(x.n0 || 0), ay = Y(x.r0 || 0), dx = p.x - ax, dy = p.y - ay, l = Math.hypot(dx, dy) || 1, nx = -dy / l * p.r * .75, ny = dx / l * p.r * .75;
  const say = `${esc(x.p.n)}: ${entriesN(x.n)}, ${resultsN(x.r)}`, was = x.n0 ? `. ${bilVor().replace(/^i/, "I")}: ${entriesN(x.n0)}, ${resultsN(x.r0)}` : "";
  return `<g class="effp${FIELD.sel === x.i ? " on" : ""}" data-act="fieldPick" data-arg="${x.i}" tabindex="0" role="button" aria-label="${say}${was}"><title>${say}${was}</title>${x.n0 ? `<path d="M${f(ax)} ${f(ay)}L${f(p.x + nx)} ${f(p.y + ny)}L${f(p.x - nx)} ${f(p.y - ny)}Z" fill="url(#efft${x.i})"/><circle cx="${f(ax)}" cy="${f(ay)}" r="2.6" fill="${p.c}" opacity=".7"/>` : ""}<circle cx="${f(p.x)}" cy="${f(p.y)}" r="${f(p.r)}" fill="${p.c}" stroke="#fff" stroke-width="2"/><text x="${f(p.x)}" y="${f(p.y + 4.5)}" text-anchor="middle" class="effz" style="fill:${["#e0a92e", "#e08a3c", "#98a2b3"].includes(p.c) ? "#10141c" : "#fff"}">${x.r}</text>${nameText(p, "")}</g>` }).join("")}</svg>` }
/* The topics of the latest month with notes as one strip, the whole picture is in the tab „Themen“ */
function topicStrip(){ const M = topicShares(); if(!M.rows.length) return ""; let i = M.months.length - 1; while(i > 0 && !M.tot[i]) i--; if(!M.tot[i]) return "";
 const L = M.rows.filter(r => r.m[i]).sort((a, b) => (a.k === 6) - (b.k === 6) || b.m[i] - a.m[i]), pc = (r, j) => Math.round(r.m[j] / M.tot[j] * 100);
 return `<section class="bilc"><h2>Worüber du im ${ML[+M.months[i].slice(5) - 1]} geschrieben hast<button class="hbtn" style="margin-left:auto" data-act="page" data-arg="themen">Themen ansehen</button></h2><div class="effs">${L.map(r => `<i style="flex:${r.m[i]};background:${r.c}" title="${esc(r.name)} ${pc(r, i)} %"></i>`).join("")}</div><div class="effl">${L.map(r => `<span><i style="background:${r.c}"></i>${esc(r.name)} ${pc(r, i)} %</span>`).join("")}</div></section>` }
function effortField(s, W){ const every = effortRows(s), F = effortFindings(every), rows = every.slice(0, FIELD_MAX); if(FIELD.sel != null && !rows.some(x => x.i === FIELD.sel)) FIELD.sel = null;
 if(!rows.length) return `<div class="empty">In diesem Zeitraum gehört kein Eintrag zu einem Projekt.</div>` + topicStrip();
 const head = !F.R ? "In diesem Zeitraum gibt es noch keine Ergebnisse" : F.R < 3 ? "Bisher gibt es erst wenige Ergebnisse" : F.low ? `${esc(F.low.p.n)} braucht viel Einsatz und bringt bisher wenig hervor` : F.high ? `${esc(F.high.p.n)} bringt am meisten aus deinem Einsatz hervor` : "Einsatz und Ergebnis passen bei deinen Projekten zusammen", wide = W >= 900;
 return `<div class="eff${wide ? " two" : ""}"><section class="bilc"><h2>${head}</h2><p>Nach rechts: dein Einsatz in Einträgen. Nach oben: die Ergebnisse.${s.V ? ` Die Spur beginnt ${bilVor()}.` : ""}</p>${fieldSvg(s, rows, F, wide ? Math.floor((W - 16) * .68) - 38 : W - 38)}
  <p class="mute small">Ergebnisse sind Entscheidungen aus deinen Notizen, erreichte Meilensteine und eigene Dokumente. Ein Dokument zählt an dem Tag, an dem du es zuletzt gespeichert hast, frühere Zeiträume zeigen deshalb eher zu wenige.${every.length > rows.length ? ` Gezeigt sind ${rows.length} von ${every.length} Projekten, alle stehen in der Bilanz.` : ""}</p></section><section class="bilc effi" id="effside">${fieldSide(s, rows, F)}</section></div>${topicStrip()}` }
