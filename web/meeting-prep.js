/* Termin vorbereiten: sagen, worum es geht, dann entsteht ein Briefing, eine Präsentation oder ein Textdokument. Der gesprochene Text steht danach
   genau einmal als Hinweis am Termin, Briefing und Dokument lesen ihn von dort. Gelesen vor dem Programm in cockpit.html. */
"use strict";
const MP = {key: "", info: null, set: {}, tm: 0, seq: 0, busy: false};
const MP_KINDS = [["konzept", "Konzept / Bericht"], ["memo", "Kurzpapier"], ["protokoll", "Protokoll"], ["angebot", "Angebot"], ["brief", "Brief"]];
/* „Ich brauche eine Präsentation“ is an order, „der Kunde zeigt eine Präsentation“ is not */
const MP_ORDER = /\b(brauch|benötig|erstell|entw[eiu]rf|schreib|mach|bau|bereite|ausarbeit|vorbereit|soll|möchte)\w*/i;

async function mpOpen(key){ Object.assign(MP, {key, info: null, set: {}, busy: false}); clearTimeout(MP.tm); if(await mpLoad()) mpDraw() }
/* Reads meeting, projects and templates. After a new choice of the project the templates belong to another client. */
async function mpLoad(){ const my = ++MP.seq, s = MP.set, q = s.place === undefined ? {} : {project: s.place.startsWith("p:") ? s.place.slice(2) : "", kunde: s.place.startsWith("k:") ? s.place.slice(2) : ""};
 try { const r = await API("/api/prep/info", Object.assign({key: MP.key}, q)); if(my !== MP.seq) return false; MP.info = r; if($("#mpG")) mpGrid(); return true } catch(e){ if(my === MP.seq) fail(e); return false } }
/* What will be made: the click counts, before that what the text says */
function mpState(){ const I = MP.info, s = MP.set, t = ($("#mpT") || {}).value || "", all = [t, ...I.hints].join(" "), g = aufGuess(all, [I.event.title, I.event.project, I.kunde]);
 const fmt = s.fmt !== undefined ? s.fmt : MP_ORDER.test(all) && g.fmt || "", kind = fmt === "pptx" ? "praesentation" : s.kind || (g.kind && g.kind !== "praesentation" ? g.kind : "konzept");
 return Object.assign({text: t.trim(), fmt, kind, briefing: s.briefing !== undefined ? s.briefing : true, scope: s.scope !== undefined ? s.scope : aufScope(g, fmt), place: I.project ? "p:" + I.project : I.kunde ? "k:" + I.kunde : ""}, tplChoice(I.tpl, fmt || "docx", kind, s, g.tpl)) }
/* A project or client that is named in the text, as long as nobody chose one and the meeting has none */
function mpSaid(){ const I = MP.info, low = (($("#mpT") || {}).value || "").toLowerCase(); if(MP.set.place !== undefined || I.project || !low) return "";
 const p = I.projects.filter(x => x.name.length >= 4 && low.includes(x.name.toLowerCase())).sort((a, b) => b.name.length - a.name.length)[0]; if(p) return "p:" + p.name;
 const k = clientSaid(low); return k && k !== I.kunde && I.clients.includes(k) ? "k:" + k : "" }
function mpDraw(){ const I = MP.info, e = I.event;
 dlg(`<h3>${ic("spark")} Termin vorbereiten</h3><p class="mpsub"><b data-noi18n>${esc(e.title)}</b> · ${DL[d0(e.start).getDay()]}, ${dm(e.start)}, ${hm(e.start)} Uhr${(e.persons || []).length ? ` · <span data-noi18n>${esc(e.persons.join(", "))}</span>` : ""}</p>
  <div class="mpmic">${micBtn("mpT")}<span class="mute small">Erklär kurz, worum es geht, was du brauchst und was am Ende herauskommen soll. Die KI bereitet den Termin auf dieser Grundlage vor.</span></div>
  <textarea id="mpT" rows="5" maxlength="4000" aria-label="Worum geht es in dem Termin?" placeholder="z. B. „Wir stellen den Zwischenstand vor. Ich brauche eine Präsentation mit höchstens acht Folien, Ziel ist die Entscheidung über Phase 2.“"></textarea>
  ${I.hints.length ? `<div class="mphints"><b>Schon notiert</b><ul>${I.hints.map(h => `<li data-noi18n>${esc(h)}</li>`).join("")}</ul></div>` : ""}
  <div class="aufg" id="mpG"></div>
  <p class="small err" id="mpE" role="alert"></p>
  <div class="bb"><button class="hbtn" data-act="dlgClose">Abbrechen</button><button class="bigbtn" id="mpGoB" data-act="mpGo">${ic("spark")}KI beauftragen</button></div>`);
 $("#mpT").oninput = () => { clearTimeout(MP.tm); MP.tm = setTimeout(() => { if(!$("#mpG")) return; const w = mpSaid(); if(w){ MP.set.place = w; MP.set.said = true; mpLoad() } else mpGrid() }, 400) };
 mpGrid() }
function mpGrid(){ const I = MP.info, st = mpState(), G = $("#mpG"), opt = (v, t) => `<option value="${esc(v)}"${v === st.place ? " selected" : ""}>${esc(t)}</option>`, f = document.activeElement && G.contains(document.activeElement) ? document.activeElement.id : "";
 const by = {}; I.projects.forEach(p => (by[p.kunde || ""] = by[p.kunde || ""] || []).push(p)); if(I.kunde && !I.clients.includes(I.kunde)) by[I.kunde] = by[I.kunde] || []; I.clients.forEach(k => by[k] = by[k] || []);
 const groups = Object.keys(by).sort((a, b) => !a - !b || a.localeCompare(b)).map(k => `<optgroup label="${esc(k || "Ohne Kunde")}">${by[k].map(p => opt("p:" + p.name, p.name)).join("")}${k ? opt("k:" + k, k + ", ohne Projekt") : ""}</optgroup>`).join("");
 G.innerHTML = `<label>Ergebnis</label><div>${tplChip(st.briefing, "mpSet", "briefing", ic("note") + "Briefing", "Ziel, Stand, Beteiligte und Fragen zum Termin")}${tplChip(st.fmt === "pptx", "mpSet", "fmt|pptx", ic("pres") + "Präsentation")}${tplChip(st.fmt === "docx", "mpSet", "fmt|docx", ic("doc") + "Textdokument")}${st.fmt === "docx" ? `<select id="mpK" aria-label="Art des Dokuments">${MP_KINDS.map(([k, t]) => `<option value="${k}"${k === st.kind ? " selected" : ""}>${t}</option>`).join("")}</select>` : ""}</div>
  <label for="mpP">Projekt</label><div><select id="mpP">${opt("", "ohne Projekt")}${groups}</select>${MP.set.said ? '<span class="mute small">aus deinem Text erkannt</span>' : ""}</div>
  ${st.fmt ? `<label>Vorlage</label><div>${tplRowHTML(st, st.fmt, I.kunde, "mpSet", "mpTpl", true)}</div>
  <label for="mpS">Umfang</label><div><input id="mpS" value="${esc(st.scope)}" placeholder="${st.fmt === "pptx" ? "z. B. höchstens 10 Folien" : "z. B. höchstens 3 Seiten"}"></div>
  <label>Ablage</label><div><span class="mute small" data-noi18n>${esc(I.folder)}</span></div>` : ""}
  ${st.briefing && I.prep ? `<label>Hinweis</label><div><span class="mute small">Es gibt schon ein Briefing. Das neue kommt als weitere Fassung dazu.</span></div>` : ""}`;
 $("#mpP").onchange = x => { MP.set.place = x.target.value; delete MP.set.said; delete MP.set.src; delete MP.set.tpl; mpLoad() };
 if($("#mpK")) $("#mpK").onchange = x => { MP.set.kind = x.target.value; mpGrid() };
 if($("#mpS")) $("#mpS").oninput = x => { MP.set.scope = x.target.value };
 if($("#mpTpl")) $("#mpTpl").onchange = x => { MP.set.tpl = x.target.value };
 if(f && $("#" + f)) $("#" + f).focus();
 $("#mpE").textContent = I.claude ? "" : "Das KI-Programm ist nicht installiert. Einrichten unter Einstellungen › KI & Aufnahme.";
 $("#mpGoB").disabled = MP.busy || !I.claude || (!st.briefing && !st.fmt) || (st.fmt && st.src === "") }
async function mpGo(){ if(MP.busy) return; clearTimeout(MP.tm); const st = mpState(), I = MP.info;
 if(st.fmt && !st.text && !I.hints.length){ $("#mpE").textContent = "Bitte kurz einsprechen oder schreiben, worum es in dem Dokument geht."; $("#mpT").focus(); return }
 MP.busy = true;
 const r = await dlgSave(() => API("/api/prep/start", {key: MP.key, text: st.text, briefing: st.briefing, project: I.project, kunde: I.kunde, doc: st.fmt ? {kind: st.kind, scope: st.scope, template: st.src === "ohne" ? "" : st.tpl, tpl_source: st.src} : null}).catch(fail)); MP.busy = false;
 if(!r) return; if(r.out && I.project && WP.v && WP.v.name === I.project) wpJobAdd(r.out);
 toast(st.briefing && r.out ? `Die KI bereitet Briefing und Dokument vor. Ablage: ${r.out}` : r.out ? `Die KI erstellt das Dokument. Ablage: ${r.out}` : "Die KI bereitet das Briefing vor. Es steht danach am Termin."); softReload() }
const MPACT = {
 prep: a => mpOpen(a),
 mpSet: a => { const [k, v] = a.split("|"), st = mpState(), s = MP.set; if(k === "briefing") s.briefing = !st.briefing; else if(k === "fmt"){ s.fmt = st.fmt === v ? "" : v; delete s.tpl } else { s.src = v; delete s.tpl } mpGrid() },
 mpGo
};
