/* Arbeitsfelder, Region und Quellen für alle Berufe. Gemeinsam genutzt vom Assistenten (Schritt „News & Events“) und von
   Einstellungen › Quellen: News & Events. Beide bearbeiten dieselben Listen, die in Quellen.md › Suchbegriffe stehen.
   Wird erst bei Bedarf geladen, zusammen mit dem Themenkatalog (fields.json) und den Orten (places.json). */
"use strict";
const TP = {cat: null, places: null, plz: new Map(), amb: new Set(), ctx: null};
const TP_STEPS = [10, 20, 30, 50, 75, 100, 150, 200, 300, 400, 500];
const TP_EXAMPLE = {name: "Hannover", lat: 52.374, lon: 9.737, km: 50};
async function tpLoad(){ if(TP.cat) return; const get = async f => { const r = await fetch(f); if(!r.ok) throw Error("Der Themenkatalog ließ sich nicht laden."); return r.json() };
 const [cat, places] = await Promise.all([get("/fields.json"), get("/places.json")]);
 TP.places = places; places.plz.forEach(p => TP.plz.set(p[0], p)); TP.amb = new Set(cat.ambiguous); const n = {}; cat.fields.forEach(f => { f.rx = new RegExp(f.jobs, "i"); f.topics.forEach(t => { n[t.name] = (n[t.name] || 0) + 1 }) });
 cat.fields.forEach(f => f.topics.forEach(t => { t.key = n[t.name] > 1 ? `${t.name} (${f.name})` : t.name })); TP.cat = cat }
/* ctx: {t: Begriffslisten, wizard, redraw} */
function tpUse(t, wizard, redraw){ const same = TP.ctx && TP.ctx.t === t; if(!same) TP.ctx = {t, wizard, say: "", hint: "", err: "", unknown: false, step: 0, off: {}, hide: {}, touched: false}; TP.ctx.redraw = redraw; ["themen", "region", "kunden", "politik", "ausblenden", "suche"].forEach(k => { t[k] = t[k] || [] });
 if(!same){ const own = /^(dein |deine )/i; t.themen = t.themen.filter(x => !own.test(x.name)); t.region = t.region.filter(x => !own.test(x.name)); t.kunden = t.kunden.filter(x => x.k !== "BSP") }
 return TP.ctx }
const tpT = () => TP.ctx.t, tpLow = s => String(s || "").trim().toLowerCase();
const tpTheme = key => tpT().themen.find(x => tpLow(x.name) === tpLow(key));
const tpChosen = f => f.topics.filter(t => tpTheme(t.key));
const tpFields = () => TP.cat.fields.filter(f => tpChosen(f).length);
const tpOwn = () => { const k = new Set(TP.cat.fields.flatMap(f => f.topics.map(t => tpLow(t.key)))); return tpT().themen.filter(x => !k.has(tpLow(x.name))) };
function tpAddField(f){ f.topics.slice(0, 3).forEach(t => tpAddTopic(t)) }
function tpAddTopic(t){ if(!tpTheme(t.key)) tpT().themen.push({name: t.key, terms: t.terms.slice()}) }
function tpDropTopic(t){ tpT().themen = tpT().themen.filter(x => tpLow(x.name) !== tpLow(t.key)) }
function tpAfterFields(){ const T = tpT(), on = new Set(tpFields().map(f => f.name)); T.suche = T.suche.filter(s => !TP.cat.fields.some(f => f.name === s.name) || on.has(s.name)); tpHideAuto() }
/* Region: jede Zeile der Notiz ist ein Gebiet */
function tpArea(term){ const t = String(term || "").trim(); let m = t.match(/^(?:PLZ\s*)?(\d{5})\s*\+\s*(\d{1,3})\s*km$/i); if(m) return {kind: "plz", plz: m[1], km: +m[2], p: TP.plz.get(m[1])};
 m = t.match(/^Bundesland\s+(\S.*)$/i); if(m){ const s = TP.places.states.find(x => tpLow(x) === tpLow(m[1])); return s ? {kind: "state", state: s} : null } return /^(deutschlandweit|bundesweit)$/i.test(t) ? {kind: "all"} : null }
const tpAreas = () => tpT().region.flatMap((r, i) => r.terms.map(x => Object.assign({i}, tpArea(x))).filter(a => a.kind));
const tpPlain = () => tpT().region.filter(r => r.terms.some(x => !tpArea(x)));
const tpAll = () => tpAreas().some(a => a.kind === "all");
const tpKm = (a, b, c, d) => { const r = Math.PI / 180; return 6371 * Math.hypot((d - b) * r * Math.cos((a + c) / 2 * r), (c - a) * r) };
function tpInside(){ const A = tpAreas(), all = A.some(a => a.kind === "all"), st = new Set(A.filter(a => a.kind === "state").map(a => TP.places.states.indexOf(a.state))), P = A.filter(a => a.kind === "plz" && a.p); return t => all || st.has(t[1]) || P.some(a => tpKm(a.p[2], a.p[3], t[2], t[3]) <= a.km) }
const tpAreaName = a => a.kind === "plz" ? `${a.p ? a.p[1] : a.plz} + ${a.km} km` : a.kind === "state" ? a.state : "Deutschland";
const tpAreaTerm = a => a.kind === "plz" ? `PLZ ${a.plz} + ${a.km} km` : a.kind === "state" ? "Bundesland " + a.state : "deutschlandweit";
function tpAddArea(a){ const T = tpT(), key = x => x.kind + (x.plz || x.state || ""); if(tpAreas().some(x => key(x) === key(a))) return; T.region.push({name: tpAreaName(a), terms: [tpAreaTerm(a)]}) }
function tpDropArea(a){ const T = tpT(), key = x => x && x.kind + (x.plz || x.state || ""); T.region = T.region.map(r => ({name: r.name, terms: r.terms.filter(x => key(tpArea(x)) !== key(a))})).filter((r, i) => r.terms.length || !T.region[i].terms.length) }
function tpAddPlz(z, km){ const c = TP.ctx; c.err = ""; const p = TP.plz.get(z); if(!p){ c.err = /^\d{5}$/.test(z) ? "Diese Postleitzahl ist nicht bekannt." : "Bitte eine Postleitzahl mit fünf Ziffern eintragen."; return false } tpAddArea({kind: "plz", plz: z, km: km || 50, p}); return true }
const tpRegionName = () => tpAll() ? "ganz Deutschland" : tpT().region.filter(r => r.name && r.terms.some(Boolean)).map(r => r.name).join(", ");
/* Ausblenden: Gruppen aus dem Katalog. Was zum Arbeitsfeld gehört, bleibt sichtbar. */
const tpHideWhy = h => { const on = tpFields().map(f => f.name); return h.fields.find(n => on.includes(n)) };
const tpHideOn = h => tpT().ausblenden.some(x => tpLow(x.name) === tpLow(h.name));
function tpHideSet(h, on){ const T = tpT(); T.ausblenden = T.ausblenden.filter(x => tpLow(x.name) !== tpLow(h.name)); if(on) T.ausblenden.push({name: h.name, terms: h.terms.slice()}) }
const tpHideOwn = () => tpT().ausblenden.filter(x => !TP.cat.hide.some(h => tpLow(h.name) === tpLow(x.name)));
function tpHideAuto(){ const c = TP.ctx, fresh = c.wizard && !tpHideOwn().length; TP.cat.hide.forEach(h => { if(h.name in c.hide) return; if(tpHideWhy(h)) tpHideSet(h, false); else if(fresh && tpFields().length) tpHideSet(h, true) }) }
/* Aus einem Satz Arbeitsfelder und Region lesen */
function tpRead(s){ const c = TP.ctx, L = TP.cat.fields.filter(f => f.rx.test(s)); let place = ""; c.touched = true;
 L.forEach(f => { if(!tpChosen(f).length) tpAddField(f) });
 const km = +((s.match(/(\d{2,3})\s*(?:km|kilometer)/i) || [])[1] || 50), near = Math.min(500, Math.max(10, km)), step = TP_STEPS.reduce((a, b) => Math.abs(b - near) < Math.abs(a - near) ? b : a), z = (s.match(/\b\d{5}\b/) || [])[0];
 if(z && TP.plz.has(z)){ tpAddPlz(z, step); place = z + " " + TP.plz.get(z)[1] }
 else { const w = s.match(/[A-ZÄÖÜ][\wäöüß-]+(?: am Main| an der [A-ZÄÖÜ][\wäöüß]+)?/g) || [], hit = TP.places.towns.find(t => t[4] > 2000 && w.some(x => t[0] === x || (t[0].startsWith(x + " ") && t[4] > 50000)) && (!TP.amb.has(t[0]) || new RegExp("(^|\\s)(in|aus|bei|um|nach) " + t[0].replace(/[()]/g, ".")).test(s)) && !(TP.places.states.includes(t[0]) && new RegExp("(land|ganz) " + t[0], "i").test(s)));
  if(hit){ const q = TP.places.plz.find(p => p[1] === hit[0] && tpKm(p[2], p[3], hit[2], hit[3]) < 20) || TP.places.plz.reduce((a, b) => tpKm(b[2], b[3], hit[2], hit[3]) < tpKm(a[2], a[3], hit[2], hit[3]) ? b : a); tpAddPlz(q[0], step); place = q[0] + " " + q[1] } }
 TP.places.states.forEach(l => { if(new RegExp("(^|[^\\wäöüß-])" + l + "($|[^\\wäöüß-])", "i").test(s) && !(place && ["Berlin", "Hamburg", "Bremen"].includes(l))){ tpAddArea({kind: "state", state: l}); place = place ? place + ", " + l : l } });
 if(/bundesweit|deutschlandweit|ganz deutschland|all over germany|nationwide/i.test(s)){ tpAddArea({kind: "all"}); place = "ganz Deutschland" }
 c.unknown = !L.length; c.found = {fields: L.map(f => f.name), place}; c.hint = "x"; tpAfterFields() }
const tpWizardDefault = role => { const c = TP.ctx; if(c.asked) return; c.asked = true; if(!role || tpT().themen.length) return; c.say = role; c.before = JSON.stringify(tpT()); tpRead(role); c.touched = false; if(c.unknown){ c.hint = ""; c.unknown = false } else c.profile = true };
/* Fachquellen zu den gewählten Feldern, jede Adresse nur einmal. extra: weitere Quellen, nicht vorausgewählt */
function tpSources(){ const seen = new Set(); return tpFields().map(f => ({f, L: f.sources.filter(s => !seen.has(s.url) && seen.add(s.url))})).filter(x => x.L.length) }
const tpSrcOn = s => s.url in TP.ctx.off ? !TP.ctx.off[s.url] : !s.extra;
const tpPicked = have => tpSources().flatMap(({f, L}) => L.filter(s => !have(s.url) && tpSrcOn(s)).map(s => ({name: s.name, art: s.type, url: s.url, bezug: f.name})));
const tpScope = f => { const s = tpT().suche.find(x => x.name === f.name); return !s ? "" : /^region$/i.test(s.terms.join("")) ? "Region" : "überall" };
/* ---------- Ansicht ---------- */
const tpChip = (on, act, arg, label) => `<button type="button" class="tpc${on ? " on" : ""}" aria-pressed="${!!on}" data-act="${act}" data-arg="${esc(arg)}">${esc(label)}</button>`;
function tpHintHTML(){ const c = TP.ctx, F = c.found; if(!c.hint) return `<p class="mute small">Ein Satz genügt. work/place wählt daraus passende Felder und, wenn du einen Ort nennst, auch die Region.</p>`;
 if(c.unknown) return `<div class="tpw" role="status"><span>Dazu gibt es noch kein fertiges Arbeitsfeld${F.place ? ", die Region habe ich übernommen" : ""}. Wähle unten ein ähnliches, trag später eigene Suchbegriffe ein oder lass die KI passende Quellen suchen.</span> <button type="button" class="hbtn" data-act="tpAsk">KI suchen lassen</button></div>`;
 return `<div class="wok" role="status"><span>${c.profile ? "Aus deinem Profil erkannt:" : "Erkannt:"}</span> <span>${F.fields.map(n => `<b>${esc(n)}</b>`).join(", ")}</span>${F.place ? ` · <span>Region:</span> <b data-noi18n>${esc(F.place)}</b>` : ""}. <span>Unten kannst du alles ändern.</span></div>` }
function tpFieldsHTML(){ const c = TP.ctx, L = tpFields();
 return `<div class="tpsay">${micBtn("tp_say")}<input id="tp_say" class="win" data-voice="tpRead" value="${esc(c.say)}" placeholder="z. B. Ich leite eine Kita in Hannover" aria-label="Was machst du beruflich?" autocomplete="off"><button type="button" class="hbtn" data-act="tpRead">Vorschlagen</button></div>${tpHintHTML()}
 ${L.length ? `<h3>Deine Arbeitsfelder</h3><p class="mute small">Je Feld wählst du die Themen. Meldungen aus Fachmedien siehst du immer aus ganz Deutschland.</p>${L.map(f => `<div class="tpf"><div class="tpfh"><b>${esc(f.name)}</b><button type="button" class="ibtn" data-act="tpField" data-arg="${esc(f.name)}" title="Arbeitsfeld entfernen" aria-label="Arbeitsfeld entfernen">✕</button></div><div class="tpcs">${f.topics.map(t => tpChip(tpTheme(t.key), "tpTopic", t.key, t.name)).join("")}</div><div class="tpk"><span>Suchbegriffe:</span> <span data-noi18n>${esc([...new Set(tpChosen(f).flatMap(t => tpTheme(t.key).terms))].join(", "))}</span></div></div>`).join("")}` : ""}
 <h3>${L.length ? "Weitere Felder dazunehmen" : "Oder direkt auswählen"}</h3><p class="mute small">Mehrere sind möglich.</p>
 ${TP.cat.groups.map((g, i) => `<div class="tpg"><b>${esc(g)}</b><div class="tpcs">${TP.cat.fields.filter(f => f.group === i).map(f => tpChip(tpChosen(f).length, "tpField", f.name, f.name)).join("")}</div></div>`).join("")}` }
function tpRegionHTML(){ const c = TP.ctx, A = tpAreas(), P = A.filter(a => a.kind === "plz"), in_ = tpInside(), some = A.length > 0, plain = tpPlain(), n = tpAll() || !some ? [] : [...new Set(TP.places.towns.filter(t => TP.amb.has(t[0]) && in_(t)).map(t => t[0]))].slice(0, 4);
 return `<div class="tpgeo"><div><label class="wckl"><input type="checkbox" id="tp_all" ${tpAll() ? "checked" : ""}><span><b>Deutschlandweit</b><br><span class="mute">Keine Einschränkung auf Orte</span></span></label>
 <h3>Postleitzahl und Umkreis</h3><div class="tpsay"><input id="tp_plz" class="win" inputmode="numeric" maxlength="5" placeholder="z. B. 30159" aria-label="Postleitzahl" style="flex:0 1 130px" autocomplete="off"><button type="button" class="hbtn" data-act="tpPlz">Hinzufügen</button></div>
 ${c.err ? `<div class="werr" role="alert">${esc(c.err)}</div>` : ""}
 ${P.map((a, i) => `<div class="tpr"><b data-noi18n>${esc(a.plz)} ${esc(a.p ? a.p[1] : "")}</b><button type="button" class="ibtn" data-act="tpDrop" data-arg="${esc(tpAreaTerm(a))}" title="Ort entfernen" aria-label="Ort entfernen">✕</button><input type="range" id="tp_r${i}" min="0" max="${TP_STEPS.length - 1}" value="${TP_STEPS.reduce((b, k, j) => Math.abs(k - a.km) < Math.abs(TP_STEPS[b] - a.km) ? j : b, 0)}" data-tpr="${esc(a.plz)}" aria-label="Umkreis in Kilometern"><output id="tp_o${i}" data-noi18n>${a.km} km</output></div>`).join("")}
 ${!some && !plain.length ? `<div class="tpr tpx" aria-hidden="true"><b>Beispiel: 30159 Hannover</b><span></span><input type="range" min="0" max="10" value="3" disabled tabindex="-1"><output data-noi18n>50 km</output></div>` : ""}<p class="mute small">Mehrere Orte sind möglich, jeder mit eigenem Umkreis von 10 bis 500 km.</p>
 <h3>Bundesländer</h3><p class="mute small">Zusätzlich oder statt Umkreis, zum Beispiel für ein Vertriebsgebiet.</p><div class="tpcs">${TP.places.states.map(l => tpChip(A.some(a => a.state === l), "tpState", l, l)).join("")}</div>
 ${n.length ? `<p class="mute small" style="margin-top:12px"><span>Ortsnamen mit Doppelbedeutung zählen nur nach Wörtern wie „in“, „aus“, „Stadt“ oder „Kreis“:</span> <span data-noi18n>${esc(n.join(", "))}</span></p>` : ""}
 ${c.wizard ? (plain.length ? `<p class="mute small"><span>Dazu gelten deine eigenen Begriffe:</span> <span data-noi18n>${esc(plain.map(r => r.name).join(", "))}</span></p>` : "") : `<h3>Eigene Orte und Begriffe</h3><p class="mute small">Zum Beispiel einzelne Landkreise, eine Tourismusregion oder Orte im Ausland. Begriffe mit Komma trennen.</p>${plain.map((r, i) => `<div class="qtrow"><input data-tpw="${i}|name" value="${esc(r.name)}" placeholder="Name der Region" aria-label="Name der Region"><textarea rows="2" data-tpw="${i}|terms" aria-label="Orte und Begriffe">${esc(r.terms.join(", "))}</textarea><button type="button" class="hbtn" data-act="tpWordsDel" data-arg="${i}" title="Entfernen" aria-label="Entfernen">×</button></div>`).join("")}<button type="button" class="hbtn" data-act="tpWords">+ Eigene Region</button>`}</div>
 <div class="tpmap"><canvas id="tp_map" role="img" aria-label="Deutschlandkarte aus Ortspunkten, gewählte Orte hervorgehoben"></canvas><p id="tp_mt"></p><small>Ortsdaten: GeoNames, CC BY 4.0</small></div></div>` }
function tpMap(){ const c = $("#tp_map"); if(!c || !TP.ctx) return; const w = c.clientWidth, h = c.clientHeight, d = Math.min(2, devicePixelRatio || 1); if(!w) return; c.width = w * d; c.height = h * d; const g = c.getContext("2d"); g.scale(d, d);
 const kx = Math.cos(51.2 * Math.PI / 180), s = Math.min((w - 12) / ((15.1 - 5.8) * kx), (h - 12) / (55.1 - 47.2)), ox = (w - (15.1 - 5.8) * kx * s) / 2, X = o => ox + (o - 5.8) * kx * s, Y = a => 6 + (55.1 - a) * s, on = tpInside(), A = tpAreas(), P = A.filter(a => a.kind === "plz" && a.p), hit = [];
 for(const t of TP.places.towns){ const i = on(t); if(i) hit.push(t[0]); g.fillStyle = i ? "#ffd166" : "#4d6d97"; g.beginPath(); g.arc(X(t[3]), Y(t[2]), (i ? .9 : .6) + Math.min(3.2, Math.sqrt(t[4]) / 420), 0, 7); g.fill() }
 g.font = `600 13px "Segoe UI",system-ui,sans-serif`; const ring = (lat, lon, km, name, ex) => { const r = km / 111.2 * s, x = X(lon), y = Y(lat); g.setLineDash(ex ? [4, 4] : []); g.strokeStyle = g.fillStyle = ex ? "#a9bddb" : "#fff"; g.lineWidth = 1.6; g.beginPath(); g.arc(x, y, r, 0, 7); g.stroke(); g.setLineDash([]); g.beginPath(); g.arc(x, y, 3, 0, 7); g.fill();
  const le = x > w * .6; g.textAlign = le ? "right" : "left"; g.strokeStyle = "#0f2747"; g.lineWidth = 4; const tx = ex ? x : x + (le ? -7 : 7), ty = ex ? y + r + 17 : y - 6; if(ex) g.textAlign = "center"; g.strokeText(name, tx, ty); g.fillStyle = ex ? "#c5d4ea" : "#fff"; g.fillText(name, tx, ty) };
 if(!tpAll()) P.forEach(a => ring(a.p[2], a.p[3], a.km, a.p[1])); if(!A.length) ring(TP_EXAMPLE.lat, TP_EXAMPLE.lon, TP_EXAMPLE.km, TP_EXAMPLE.name, true);
 const m = $("#tp_mt"); if(m) m.innerHTML = tpAll() ? "<span>Es gilt ganz Deutschland.</span>" : hit.length ? `<span>${hit.length} Orte in deiner Region, die größten:</span> <span data-noi18n>${esc(hit.slice(0, 4).join(", "))}</span>` : tpPlain().length ? "<span>Es gelten deine eigenen Orte und Begriffe.</span>" : "<span>Noch keine Region gewählt. Ohne Auswahl gilt ganz Deutschland.</span>" }
function tpSearchHTML(){ const L = tpFields(); if(!L.length) return ""; const near = tpAreas().length + tpPlain().length && !tpAll();
 return `<h3>Google News durchsuchen</h3><p class="mute small">Findet auch Meldungen aus Lokalzeitungen. Ab Werk aus: Eingeschaltet gehen die Suchbegriffe und bei „in meiner Region“ die größten Orte an Google, aber nichts aus deinen Notizen.</p>
 ${L.length > 1 ? `<div class="qbar"><button type="button" class="hbtn" data-act="tpScopeAll" data-arg="${near ? "Region" : "überall"}">Für alle Felder einschalten</button><button type="button" class="hbtn" data-act="tpScopeAll" data-arg="">Alle aus</button></div>` : ""}
 ${L.map(f => { const v = tpScope(f); return `<div class="tps"><span>${esc(f.name)}</span><div class="seg" role="group" aria-label="Google News">${[["", "aus"], ...(near ? [["Region", "in meiner Region"]] : []), ["überall", near ? "überall" : "ganz Deutschland"]].map(([k, t]) => `<button type="button" class="${v === k || (!near && v && k) ? "on" : ""}" aria-pressed="${v === k}" data-act="tpScope" data-arg="${esc(k + "|" + f.name)}">${t}</button>`).join("")}</div></div>` }).join("")}` }
const tpTag = s => s.type === "web" ? `<small>Webseite ohne Feed: Die KI prüft sie im Lage-Briefing.</small>` : "";
function tpPickHTML(have){ const L = tpSources(); if(!L.length) return "";
 return `<h3>Fachquellen</h3><p class="mute small">Haken weg, was du nicht brauchst. work/place liest diese Seiten direkt.</p>${L.map(({f, L}) => `<h4>${esc(f.name)}</h4>${L.map(s => `<label class="tpq"><input type="checkbox" data-tpsrc="${esc(s.url)}" ${have(s.url) ? "checked disabled" : tpSrcOn(s) ? "checked" : ""}><span><span data-noi18n>${esc(s.name)}</span>${have(s.url) ? `<small>schon drin</small>` : tpTag(s)}</span><i>${esc(s.kind)}</i></label>`).join("")}`).join("")}` }
function tpHideHTML(){ const own = tpHideOwn(); return `<h3>Ausblenden</h3><p class="mute small">Steht einer dieser Begriffe in der Überschrift, erscheint die Meldung nicht. Meldungen zu deinen Themen bleiben immer sichtbar.</p>${TP.cat.hide.map(h => { const why = tpHideWhy(h), on = tpHideOn(h); return `<label class="wckl"><input type="checkbox" data-tphide="${esc(h.name)}" ${on ? "checked" : ""}><span><span>${esc(h.name)}</span><br><span class="mute" data-noi18n>${esc(h.terms.join(", "))}</span>${why && !on ? `<br><span class="mute"><span>bleibt sichtbar wegen</span> <span>${esc(why)}</span></span>` : ""}</span></label>` }).join("")}${TP.ctx.wizard && own.length ? `<p class="mute small"><span>Dazu gelten deine eigenen Begriffe:</span> <span data-noi18n>${esc(own.flatMap(x => x.terms).slice(0, 8).join(", "))}</span></p>` : ""}` }
function tpSumHTML(){ const F = tpFields(), own = tpOwn().length; return `<div class="tpsum"><div><b>Themen:</b> ${F.length ? F.map(f => `<span>${esc(f.name)}</span>`).join(", ") : own ? "" : "<span>noch keine Auswahl</span>"}${own ? `${F.length ? " · " : ""}<span>${own === 1 ? "1 eigenes Thema" : own + " eigene Themen"}</span>` : ""}</div><div><b>Region:</b> <span>${esc(tpRegionName() || "noch keine, es gilt ganz Deutschland")}</span></div></div>` }
const tpNote = () => `<div class="tpn"><b>Das ist nur eine erste, grobe Auswahl.</b> <span>Unter Einstellungen › Quellen: News & Events ergänzt du später eigene Suchbegriffe, Quellen, Orte und Ausblendungen.</span></div>`;
function tpWizardHTML(have, auto){ const c = TP.ctx, H = [["Arbeitsfeld", "Was machst du beruflich?", "Danach richten sich Nachrichten, Veranstaltungen und Themen. Du kannst mehrere Felder wählen."], ["Region", "Welche Region ist für dich wichtig?", "Per Umkreis, Bundesland oder deutschlandweit. Du kannst alles kombinieren."], ["Vorschlag", "Das schlägt work/place vor", "Haken weg, was du nicht brauchst. Alles lässt sich später ändern."]];
 return `<div class="seg tpt" role="group" aria-label="News & Events">${H.map((x, i) => `<button type="button" class="${c.step === i ? "on" : ""}" aria-pressed="${c.step === i}" data-act="tpStep" data-arg="${i}">${x[0]}</button>`).join("")}</div><h2>${H[c.step][1]}</h2><p>${H[c.step][2]}</p>
 ${c.step === 0 ? tpFieldsHTML() : c.step === 1 ? tpRegionHTML() : tpSumHTML() + (tpFields().length ? "" : `<div class="tpw">Wähle zuerst mindestens ein Arbeitsfeld. Danach stehen hier passende Quellen.</div>`) + tpPickHTML(have) + tpSearchHTML() + (tpFields().length ? tpHideHTML() : "") + auto}${tpNote()}` }
/* ---------- Bedienung ---------- */
const tpGo = () => { TP.ctx.touched = true; TP.ctx.redraw() };
const tpField = n => TP.cat.fields.find(f => f.name === n);
Object.assign(ACT, {
 tpRead: () => { const c = TP.ctx, e = $("#tp_say"); c.say = e ? e.value.trim() : ""; if(c.profile && !c.touched && c.before) Object.assign(tpT(), JSON.parse(c.before)); c.before = ""; c.profile = false; if(!c.say){ c.hint = ""; return c.redraw() } tpRead(c.say); tpGo() },
 tpAsk: async () => { try { await API("/api/v2/quellen/vorschlagen", {wunsch: TP.ctx.say}); TP.ctx.hint = ""; TP.ctx.redraw(); toast("Die KI sucht jetzt passende Themen und Quellen. Die Vorschläge findest du danach unter Einstellungen › Quellen: News & Events."); if(!TP.ctx.wizard) qLoad() } catch(e){ fail(e) } },
 tpField: n => { const f = tpField(n), L = tpChosen(f); if(L.length) L.forEach(tpDropTopic); else tpAddField(f); tpAfterFields(); tpGo() },
 tpTopic: k => { const t = TP.cat.fields.flatMap(f => f.topics).find(x => x.key === k); if(tpTheme(k)) tpDropTopic(t); else tpAddTopic(t); tpAfterFields(); tpGo() },
 tpPlz: () => { const z = $("#tp_plz").value.trim(); if(tpAddPlz(z)) tpGo(); else TP.ctx.redraw(); const e = $("#tp_plz"); if(e){ if(TP.ctx.err) e.value = z; e.focus({preventScroll: true}) } },
 tpDrop: t => { tpDropArea(tpArea(t)); tpGo() },
 tpState: l => { const a = {kind: "state", state: l}; if(tpAreas().some(x => x.state === l)) tpDropArea(a); else tpAddArea(a); tpGo() },
 tpWords: () => { tpT().region.push({name: "", terms: [""]}); tpGo(); const e = [...document.querySelectorAll("[data-tpw$='|name']")].pop(); if(e) e.focus() },
 tpWordsDel: i => { const r = tpPlain()[+i]; tpT().region = tpT().region.filter(x => x !== r); tpGo() },
 tpScope: a => { const i = a.indexOf("|"), v = a.slice(0, i), n = a.slice(i + 1), T = tpT(); T.suche = T.suche.filter(s => s.name !== n); if(v) T.suche.push({name: n, terms: [v]}); tpGo() },
 tpScopeAll: v => { const T = tpT(), F = tpFields().map(f => f.name); T.suche = T.suche.filter(s => !F.includes(s.name)).concat(v ? F.map(n => ({name: n, terms: [v]})) : []); tpGo() },
 tpStep: i => { TP.ctx.step = +i; TP.ctx.redraw(); const b = $("#wiz .wbody"); if(b) b.scrollTop = 0 }
});
document.addEventListener("keydown", e => { if(e.key !== "Enter") return; if(e.target.id === "tp_say"){ e.preventDefault(); ACT.tpRead() } if(e.target.id === "tp_plz"){ e.preventDefault(); ACT.tpPlz() } });
document.addEventListener("input", e => { const t = e.target; if(!TP.ctx) return;
 if(t.id === "tp_say") TP.ctx.say = t.value;
 if(t.dataset.tpr){ const a = tpAreas().find(x => x.plz === t.dataset.tpr); if(!a) return; const r = tpT().region[a.i], was = tpAreaTerm(a), auto = r.name === tpAreaName(a); a.km = TP_STEPS[+t.value]; r.terms = r.terms.map(x => { const y = tpArea(x); return y && tpAreaTerm(y) === was ? tpAreaTerm(a) : x }); if(auto) r.name = tpAreaName(a); TP.ctx.touched = true; const o = $("#tp_o" + t.id.slice(4)); if(o) o.textContent = a.km + " km"; tpMap() }
 if(t.dataset.tpw){ const [i, k] = t.dataset.tpw.split("|"), r = tpPlain()[+i]; if(!r) return; if(k === "name") r.name = t.value.trim(); else { const L = t.value.split(",").map(x => x.trim()).filter(Boolean); r.terms = L.length && L.some(x => !tpArea(x)) ? L : [...L, ""] } TP.ctx.touched = true } });
document.addEventListener("change", e => { const t = e.target; if(!TP.ctx) return;
 if(t.id === "tp_all"){ if(t.checked) tpAddArea({kind: "all"}); else tpDropArea({kind: "all"}); tpGo() }
 if(t.dataset.tpr) tpGo();
 if(t.dataset.tpsrc){ TP.ctx.off[t.dataset.tpsrc] = !t.checked; TP.ctx.touched = true }
 if(t.dataset.tphide){ TP.ctx.hide[t.dataset.tphide] = 1; tpHideSet(TP.cat.hide.find(h => h.name === t.dataset.tphide), t.checked); tpGo() } });
addEventListener("resize", () => { if($("#tp_map")) tpMap() });
window.TP = TP;
