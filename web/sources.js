/* Einstellungen › Quellen und KI: alle Quellen nach Herkunft, mit fünf Symbolen wofür sie genutzt werden (News, Events, Foresight, Kunden, Überblick).
   Geladen beim ersten Öffnen, nach web/topics.js. Die Daten stehen in der Tabelle source, geschrieben wird über /api/v2/quellen/…. */
"use strict";
const SRC_USE = [
 ["for_news", "News", "Meldungen unter News", '<path d="M4 5h12v14H6a2 2 0 0 1-2-2zM16 9h4v8a2 2 0 0 1-2 2h-2M7 9h6M7 12.5h6M7 16h4"/>'],
 ["for_events", "Events", "Termine unter Events", '<rect x="4" y="6" width="16" height="14" rx="2"/><path d="M4 10.5h16M8.5 3.5v4M15.5 3.5v4"/>'],
 ["for_foresight", "Foresight", "Belege für Markt und Forschung", '<path d="M4 4v16h16M7.5 15.5l4-4.5 3 2.5L20 7M16 7h4v4"/>'],
 ["for_clients", "Kunden", "Studien über deine Kunden", '<circle cx="9" cy="8.5" r="3.2"/><path d="M3 19.5c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5M15.5 5.6a3.2 3.2 0 0 1 0 5.8M17.5 14.4c2.1.7 3.5 2.6 3.5 5.1"/>'],
 ["for_overview", "Überblick", "Nachrichten für Morgenbriefing und Lage-Briefing", '<rect x="5" y="3.5" width="14" height="17" rx="2"/><path d="M8.5 8h7M8.5 12h7M8.5 16h4"/>']];
const SRC_FROM = [["news", "Nachrichten"], ["events", "Termine"], ["statistics", "Statistik"], ["research", "Hochschulen und Forschung"], ["association", "Verbände"], ["consulting", "Beratungshäuser"], ["clients", "Studien über Kunden"]];
const SRC_ORIGIN = {Verband: "association", Institut: "research"};      /* Arten aus dem Themenkatalog */
const SRC = {closed: new Set(), pick: {}, busy: {}, form: null};
const srcShort = u => String(u || "").replace(/^https?:\/\/(www\.)?/, "").slice(0, 46);
const srcById = id => QD.sources.find(s => s.id === id);
const srcIco = d => `<svg class="srci" viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
const srcSame = (a, b) => !!a && !!b && a.replace(/\/$/, "").toLowerCase() === b.replace(/\/$/, "").toLowerCase();
const srcHas = (D, url) => ((D || {}).sources || []).some(s => [s.news_url, s.calendar_url].some(u => srcSame(u, url)));
const srcUses = v => SRC.pick[v.id] || (SRC.pick[v.id] = new Set(v.uses));
/* die fünf Symbole: act bekommt „<id>|<Nutzung>“ */
const srcFive = (act, id, name, on) => `<div class="src5" role="group" aria-label="${esc(name)}">${SRC_USE.map(([f, l, tip, d]) => `<button type="button" class="srcb" data-act="${act}" data-arg="${esc(id + "|" + f)}" aria-pressed="${!!on(f)}" aria-label="${l}" title="${l}: ${tip}">${srcIco(d)}</button>`).join("")}</div>`;
const srcLegend = () => `<div class="srclg"><span class="mute">Nutzen für</span>${SRC_USE.map(([, l, tip, d]) => `<span class="srclk" title="${tip}">${srcIco(d)}<span>${l}</span></span>`).join("")}</div>`;
/* Was eingeschaltet ist, aber noch nichts liefern kann */
function srcMissing(s){ const out = [];
 if(SRC.busy[s.id]) return `<small class="srcm wait" role="status">${SRC.busy[s.id] === "for_events" ? "Sucht nach einem Kalender auf der Website …" : "Sucht nach Meldungen auf der Website …"}</small>`;
 if(s.for_events && !s.calendar_url) out.push("Für Events noch keine passende Seite gefunden");
 if((s.for_news || s.for_overview) && !s.news_url) out.push("Für News noch keine passende Seite gefunden");
 if((s.for_foresight || s.for_clients) && !s.studies) out.push("Noch keine Studie eingetragen");
 return out.map(t => `<small class="srcm">${t}</small>`).join("") }
function srcRow(s){ const a = s.news_url || s.calendar_url || s.website, st = [s.news_url && (s.for_news || s.for_overview) ? qStat(s.news_url) : "", s.calendar_url && s.for_events ? qStat(s.calendar_url, "feed") : "", s.studies ? `<span class="qst ok">${s.studies === 1 ? "1 Studie" : s.studies + " Studien"}</span>` : ""].join("");
 return `<div class="srcr" data-src="${esc(s.id)}"><div class="srcn"><button type="button" class="srct" data-act="srcEdit" data-arg="${esc(s.id)}" title="Quelle ändern" data-noi18n>${esc(s.name)}</button><small>${s.about ? `<span data-noi18n>${esc(s.about)}</span>` : ""}${a ? `${s.about ? " · " : ""}<a class="lnk" data-act="url" data-arg="${esc(a)}" data-noi18n>${esc(srcShort(a))}</a>` : ""}${s.relation ? ` · <span data-noi18n>${esc(s.relation)}</span>` : ""}${s.sells ? ` · <span>verkauft Leistungen dazu</span>` : ""}</small>${st ? `<div class="srcs">${st}</div>` : ""}${srcMissing(s)}</div>${srcFive("srcUse", s.id, s.name, f => s[f])}</div>` }
function srcSug(v){ const theme = v.typ === "thema";
 return `<div class="srcr sug" data-sug="${esc(v.id)}"><div class="srcn"><span class="srcnew">Vorschlag</span> <b data-noi18n>${esc(v.name)}</b><small data-noi18n>${esc(theme ? v.words.join(", ") : v.why)}</small><small>${v.url ? `<a class="lnk" data-act="url" data-arg="${esc(v.url)}" data-noi18n>${esc(srcShort(v.url))}</a>` : ""}${v.test ? ` · <span>${esc(v.test)}</span>` : ""}</small></div>
  <div class="srcy">${theme ? "" : srcFive("srcPick", v.id, v.name, f => srcUses(v).has(f))}<div class="srcyn"><button type="button" class="hbtn p" data-act="srcYes" data-arg="${esc(v.id)}">Aufnehmen</button><button type="button" class="hbtn" data-act="srcNo" data-arg="${esc(v.id)}">Nein</button></div></div></div>` }
function srcListHTML(){ const V = QD.suggestions, themes = V.filter(v => v.typ === "thema"), known = new Set(SRC_FROM.map(g => g[0]));
 const more = tpSources().map(x => ({f: x.f, L: x.L.filter(s => !srcHas(QD, s.url))})).filter(x => x.L.length), n = more.reduce((a, x) => a + x.L.length, 0);
 const group = (k, title, S, N) => `<details class="srcg" data-srcg="${k}"${SRC.closed.has(k) ? "" : " open"}><summary><span>${title}</span><small>${S.length || ""}${N.length ? `${S.length ? " · " : ""}<span>${N.length === 1 ? "1 Vorschlag" : N.length + " Vorschläge"}</span>` : ""}</small></summary>${N.map(srcSug).join("")}${S.map(srcRow).join("")}</details>`;
 const G = SRC_FROM.map(([k, title]) => [k, title, QD.sources.filter(s => (known.has(s.origin) ? s.origin : "news") === k), V.filter(v => v.typ !== "thema" && v.origin === k)]).filter(g => g[2].length || g[3].length);
 return (themes.length ? group("themes", "Themen", [], themes) : "") + (G.map(g => group(...g)).join("") || (themes.length ? "" : `<div class="empty">Noch keine Quellen. Sag oben, was du beobachten möchtest, oder wähle aus dem Katalog.</div>`))
  + (QD.waiting ? `<p class="mute small">${QD.waiting === 1 ? "1 weitere Quelle wartet" : QD.waiting + " weitere Quellen warten"} unter Foresight auf deine Prüfung.</p>` : "")
  + (n ? `<details class="srcg" data-srcg="fields"${SRC.closed.has("-fields") ? " open" : ""}><summary><span>Passend zu deinen Arbeitsfeldern</span><small>${n}</small></summary>${more.map(({f, L}) => `<h4>${esc(f.name)}</h4><div class="qcat">${L.map(s => `<div><b data-noi18n>${esc(s.name)}</b><small>${esc(s.kind)}${s.type === "web" ? " · Webseite ohne Feed: Die KI prüft sie im Lage-Briefing." : ""}</small><button class="hbtn p" data-act="qSrcAdd" data-arg="${esc(s.url)}">Hinzufügen</button></div>`).join("")}</div>`).join("")}<div class="qbar"><button class="hbtn" data-act="qSrcAll">Alle hinzufügen</button></div></details>` : "") }
function srcSayHTML(){ const K = QD.ki, L = K.letzte || {}, many = QD.suggestions.length > 1;
 return `<div id="qki"><div class="srcsay">${micBtn("qki_w")}<input type="text" id="qki_w" aria-label="Was möchtest du beobachten?" value="${esc(QKI.w)}" autocomplete="off" placeholder="z. B. Studien über Pflegeheime oder News zu Datenschutz"><button class="bigbtn" data-act="qkiGo"${K.lauf ? " disabled" : ""}>Vorschlagen</button></div>
  ${K.lauf ? `<p class="qkil" role="status"><span class="aspin"></span><span>Die KI sucht passende Quellen, danach testet work/place jede einzeln. Das dauert einige Minuten. Du kannst weiterarbeiten.</span></p>` : `<p class="mute small">Die KI sucht, die App prüft jede Adresse, du entscheidest.</p>`}
  ${!K.lauf && L.fehler ? `<p><span class="qst bad">${esc(L.fehler)}</span></p>` : ""}${many && !K.lauf ? `<p class="small"><span>${QD.suggestions.length} Vorschläge warten auf dich.</span> <a class="lnk" data-act="vsOpen" data-arg="quelle">Gesammelt prüfen, auch per Sprache</a></p>` : ""}</div>` }
function srcHTML(){ return srcSayHTML() + `<div class="qbar"><button class="hbtn" data-act="srcEdit" data-arg="">+ Eigene Quelle</button><button class="hbtn" data-act="qDlgGn">+ Google-News-Suche</button><button class="hbtn" data-act="qDlgCat">Aus Katalog wählen</button></div>` + srcLegend() + `<div id="srcL">${srcListHTML()}</div>
  <p class="mute small" style="margin-top:12px">Ausgeschaltete Quellen bleiben in der Liste. Zum Nachlesen schreibt work/place die Quellen in <b data-noi18n>${esc(QD.path)}</b>.</p>` }
function srcKiHTML(){ const K = QD.ki, L = K.letzte || {}, at = L.fertig || L.at;
 return `<p class="mute small">Nutzt dein KI-Konto. Aus heißt, dass dafür nichts verschickt wird.</p>${fr("Neue Quellen suchen", "Einmal im Monat. Du bestätigst jeden Vorschlag.", `<label class="tg"><input type="checkbox" id="qki_auto" aria-label="Neue Quellen suchen" ${K.auto ? "checked" : ""}><i></i></label>`)}
  <p class="mute small">${at ? `<span>Zuletzt gesucht: ${dm(at)} ${hm(at)}</span>${L.grundlage ? ` · <span>Grundlage: ${esc(L.grundlage)}</span>` : ""}${L.n === 0 ? " · <span>nichts Neues gefunden</span>" : ""}${L.raus ? ` · <span>${L.raus} weggelassen, weil nicht erreichbar oder veraltet</span>` : ""}` : "Noch nicht gesucht."}</p>` }
/* nur die Liste neu zeichnen, damit Scrollstand, Eingabe und Fokus bleiben */
function srcPaint(){ const el = $("#srcL"); if(!el) return; const f = document.activeElement, k = f && f.dataset && f.dataset.act && el.contains(f) ? [f.dataset.act, f.dataset.arg] : null; el.innerHTML = srcListHTML();
 if(k){ const b = [...el.querySelectorAll(`[data-act="${k[0]}"]`)].find(x => x.dataset.arg === k[1]); if(b) b.focus({preventScroll: true}) } }
const srcSoon = () => { clearTimeout(SRC.t); SRC.t = setTimeout(() => load(true), 1500) };
async function srcFind(id, use){ SRC.busy[id] = use; srcPaint(); let r = null; try { r = await API("/api/v2/quellen/find", {id, use}) } catch(e){ fail(e) } delete SRC.busy[id]; if(r && r.changed){ await qLoad(); toast(use === "for_events" ? "Kalender gefunden und eingetragen." : "Meldungen gefunden und eingetragen."); srcSoon() } else srcPaint() }
function srcForm(){ const F = SRC.form, W = ' style="grid-column:span 2"';
 dlg(`<h3>${F.id ? "Quelle ändern" : "Eigene Quelle eintragen"}</h3><p class="mute small">Name und Website genügen. Meldungen und Kalender sucht work/place auf der Website selbst.</p><div class="qform">
  <label>Name *<input id="sr_name" value="${esc(F.name || "")}" placeholder="z. B. Fachzeitschrift"></label><label>Herkunft<select id="sr_origin">${SRC_FROM.map(([k, t]) => `<option value="${k}"${k === (F.origin || "news") ? " selected" : ""}>${t}</option>`).join("")}</select></label>
  <label${W}>Website<input id="sr_website" value="${esc(F.website || "")}" placeholder="https://…"></label>
  <label>Adresse der Meldungen<input id="sr_news_url" value="${esc(F.news_url || "")}" placeholder="https://… Feed oder Seite"></label><label>Art<select id="sr_news_kind">${[["web", "Webseite"], ["rss", "Feed (RSS)"], ["podcast", "Podcast"], ["paywall", "Nur Überschriften (Bezahlschranke)"]].map(([k, t]) => `<option value="${k}"${k === (F.news_kind || "web") ? " selected" : ""}>${t}</option>`).join("")}</select></label>
  <label>Kalender-Link<input id="sr_calendar_url" value="${esc(F.calendar_url || "")}" placeholder="https://… .ics"></label><label>Bezug<input id="sr_relation" value="${esc(F.relation || "")}" placeholder="Thema oder Kürzel, optional"></label>
  <label${W}>Beschreibung<input id="sr_about" value="${esc(F.about || "")}" placeholder="z. B. Amtliche Statistik"></label>
  <label class="wckl"${W}><input type="checkbox" id="sr_sells" ${F.sells ? "checked" : ""}> Verkauft selbst Leistungen zu den Themen</label></div>
  ${F.id ? "" : `<div class="srcfu"><span>Nutzen für</span>${srcFive("srcFormUse", "", "Nutzen für", f => F.uses.has(f))}</div>`}<div id="sr_res" class="small" style="min-height:20px"></div>
  <div class="bb">${F.id ? `<button class="hbtn dan" data-act="srcDel" data-arg="${esc(F.id)}">Löschen</button>` : ""}<button class="hbtn" data-act="srcTest">Testen</button><span style="flex:1"></span><button class="hbtn" data-act="dlgClose">Abbrechen</button><button class="bigbtn" data-act="srcSave">Speichern</button></div>`) }
function srcRead(){ const d = {}; for(const f of ["name", "origin", "website", "news_url", "news_kind", "calendar_url", "relation", "about"]) d[f] = $("#sr_" + f).value.trim(); d.sells = $("#sr_sells").checked; if(!d.news_url) d.news_kind = ""; return d }
async function srcAnswer(id, mode){ const v = QD.suggestions.find(x => x.id === id); if(!v) return;
 try { const r = await API("/api/v2/vorschlag/set", {ids: [id], mode, daten: mode === "ok" && v.typ !== "thema" ? {[id]: {uses: [...srcUses(v)]}} : {}}); if(r.errors && r.errors.length) toast(r.errors[0], "err"); else toast(mode === "ok" ? "Aufgenommen." : "Wird nicht mehr vorgeschlagen."); delete SRC.pick[id]; await qLoad(); aktLoad(); if(mode === "ok") srcSoon() } catch(e){ fail(e) } }
Object.assign(ACT, {
 srcUse: async a => { const [id, use] = a.split("|"), s = srcById(id); if(!s) return; const on = !s[use]; s[use] = on ? 1 : 0; srcPaint();
  try { await API("/api/v2/quellen/use", {id, use, on}) } catch(e){ s[use] = on ? 0 : 1; srcPaint(); return fail(e) }
  srcSoon(); const need = use === "for_events" ? !s.calendar_url : ["for_news", "for_overview"].includes(use) && !s.news_url; if(on && need && (s.website || s.news_url || s.calendar_url)) await srcFind(id, use) },
 srcPick: a => { const [id, use] = a.split("|"), v = QD.suggestions.find(x => x.id === id), U = srcUses(v); U.has(use) ? U.delete(use) : U.add(use); srcPaint() },
 srcYes: id => srcAnswer(id, "ok"), srcNo: id => srcAnswer(id, "no"),
 srcEdit: id => { const s = id ? srcById(id) : null; SRC.form = s ? Object.assign({}, s) : {uses: new Set(["for_news", "for_overview"])}; srcForm() },
 srcFormUse: a => { const use = a.split("|")[1], U = SRC.form.uses; Object.assign(SRC.form, srcRead()); U.has(use) ? U.delete(use) : U.add(use); srcForm(); const b = [...document.querySelectorAll('[data-act="srcFormUse"]')].find(x => x.dataset.arg === a); if(b) b.focus() },
 srcSave: async () => { const F = SRC.form, d = srcRead(); if(d.name.length < 2) return toast("Bitte einen Namen eintragen.", "err"); if(!F.id){ if(!(d.website || d.news_url || d.calendar_url)) return toast("Bitte eine Adresse eintragen.", "err"); SRC_USE.forEach(([f]) => { d[f] = F.uses.has(f) }) }
  const r = await dlgSave(() => API("/api/v2/quellen/save", {id: F.id || "", data: d}).catch(fail)); if(!r) return; toast(F.id ? "Quelle geändert." : "Quelle eingetragen."); await qLoad(); srcSoon();
  const s = srcById(r.id); if(!s) return; if(s.for_events && !s.calendar_url) await srcFind(s.id, "for_events"); const t = srcById(r.id); if(t && (t.for_news || t.for_overview) && !t.news_url) await srcFind(t.id, "for_news") },
 srcDel: async id => { try { const r = await API("/api/v2/quellen/remove", {id}); dlgClose(); await qLoad(); undoable(r, "Quelle gelöscht.", async () => { await qLoad(); load(true) }); srcSoon() } catch(e){ fail(e) } },
 srcTest: async () => { const d = srcRead(), el = $("#sr_res"), out = []; if(!(d.website || d.news_url || d.calendar_url)) return toast("Bitte eine Adresse eintragen.", "err"); el.innerHTML = `<span class="qst">teste …</span>`;
  try { if(d.news_url || d.website) out.push(await API("/api/v2/quellen/test", {url: d.news_url || d.website, art: d.news_kind})); if(d.calendar_url) out.push(await API("/api/v2/quellen/feedtest", {url: d.calendar_url})) } catch(e){ el.innerHTML = ""; return fail(e) }
  if(el.isConnected) el.innerHTML = out.map(r => `<div><span class="qst ${r.ok && r.count ? "ok" : r.ok ? "" : "bad"}">${esc(r.msg)}</span>${(r.titles || []).length ? ` <span class="mute small" data-noi18n>${r.titles.map(esc).join(" · ")}</span>` : ""}</div>`).join("") }
});
document.addEventListener("toggle", e => { const g = e.target.dataset && e.target.dataset.srcg; if(!g) return; const k = g === "fields" ? "-fields" : g, shut = g === "fields" ? e.target.open : !e.target.open; shut ? SRC.closed.add(k) : SRC.closed.delete(k) }, true);
window.SRC = SRC;
