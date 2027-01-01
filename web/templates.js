/* Vorlagen: ein Ordner je Organisation, ein Ordner für die eigenen. Hochladen, Anzeigen und Auswählen gibt es hier genau einmal. Alle Stellen
   (Kunden, Kontakte, Projekte › Dokumente, „Dokument erstellen“, „Termin vorbereiten“) benutzen diese Funktionen und zeigen auf denselben Ordner.
   Wo der Ordner liegt, entscheidet der Server (vorlagen.kunde_dir). Gelesen vor dem Programm in cockpit.html. */
"use strict";
let TPLC = {};      /* organisation -> {at, v}: what the server last said about its template folder */
const TPL_OWN = () => (S.app || {}).company || "Eigene Vorlage";

/* ---------- Auswahl ---------- */
const TPL_FOR = {praesentation: "ppt", konzept: "konzept", angebot: "angebot", memo: "konzept", brief: "brief", protokoll: "protokoll"};
const TPL_ROLES = {"": "–", ppt: "Präsentation", konzept: "Konzept / Bericht", angebot: "Angebot", brief: "Brief", protokoll: "Protokoll"};
/* Beste Vorlage, wenn keine Rolle hinterlegt ist: nach dem Dateinamen (Master/Vorlage vor Bibliothek, Abschlussfolie, Beispiel) */
function tplBest(L, kind){ if(!L || !L.length) return null; const role = TPL_FOR[kind];
 const kw = {praesentation: /master|vorlage|template|design/i, konzept: /konzept|bericht/i, angebot: /angebot|konzept/i, memo: /memo|kurzpapier|konzept/i, brief: /brief/i, protokoll: /protokoll/i}[kind];
 const sc = f => (f.role === role ? 100 : 0) + (f.role === "" ? 0 : -5) + (kw && kw.test(f.name || f.rel) ? 20 : 0) + (/\.(potx|dotx)$/i.test(f.rel) ? 10 : 0) + (/master|vorlage|template/i.test(f.name || f.rel) ? 8 : 0)
  - (/abschluss|bibliothek|guideline|beispiel|muster|folienbib|anhang|qr|vcard/i.test(f.name || f.rel) ? 15 : 0);
 return [...L].sort((a, b) => sc(b) - sc(a))[0] }
/* Files for a format. The own organisation has only the own templates, so they are not offered twice. */
function tplFiles(T, src, fmt){ T = T || {}; if(src === "kunde" && T.kunde && T.own && T.kunde.dir === T.own.dir) return [];
 return ((src === "kunde" ? T.kunde : T.own) || {files: []}).files.filter(f => f.kind === (fmt === "pptx" ? "ppt" : "word")) }
/* set: what the person clicked ({src, tpl}), said: what the text asks for („kunde“, „eigene“, „ohne“). src "" means: both exist, the person has to choose. */
function tplChoice(T, fmt, kind, set, said){ const k = tplFiles(T, "kunde", fmt), o = tplFiles(T, "eigene", fmt);
 let src = set.src || said || (k.length && o.length ? "" : k.length ? "kunde" : o.length ? "eigene" : "ohne");
 if((src === "kunde" && !k.length) || (src === "eigene" && !o.length)) src = k.length ? "kunde" : o.length ? "eigene" : "ohne";
 const L = src === "kunde" ? k : src === "eigene" ? o : [];
 return {src, tpl: L.some(f => f.rel === set.tpl) ? set.tpl : (tplBest(L, kind) || {}).rel || "", k, o, L} }
const tplChip = (on, act, arg, label, tip) => `<button class="aufc${on ? " on" : ""}" aria-pressed="${!!on}" data-act="${act}" data-arg="${esc(arg)}"${tip ? ` title="${esc(tip)}"` : ""}>${label}</button>`;
/* st: result of tplChoice, act: click handler for „src|…“, id: id of the select, add: offer „+ Vorlage“ for the client */
function tplRowHTML(st, fmt, client, act, id, add){ const more = add && client ? tplUpBtn(client) : "";
 if(!st.k.length && !st.o.length) return `<span class="mute small">Keine Vorlagen für ${fmt === "pptx" ? "Präsentationen" : "Textdokumente"} gefunden. Die KI baut ein schlichtes Layout.</span>${more}`;
 return `${st.o.length ? tplChip(st.src === "eigene", act, "src|eigene", esc(TPL_OWN())) : ""}${st.k.length ? tplChip(st.src === "kunde", act, "src|kunde", `<span>Vorlage</span> <span data-noi18n>${esc(kShort(client || "Kunde"))}</span>`) : ""}${tplChip(st.src === "ohne", act, "src|ohne", "Ohne Vorlage")}
  ${st.L.length > 1 ? `<select id="${id}" aria-label="Vorlage">${st.L.map(f => `<option value="${esc(f.rel)}"${f.rel === st.tpl ? " selected" : ""}>${esc(f.name)}</option>`).join("")}</select>` : st.tpl ? `<span class="mute small" data-noi18n>${esc(st.tpl.split("/").pop())}</span>` : ""}
  ${st.src === "" ? '<span class="aufwarn">Bitte wählen: Kundenvorlage oder eigene?</span>' : ""}${more}` }

/* ---------- Ordner einer Organisation zeigen und füllen ---------- */
const tplRedraw = () => { if(PAGE === "kunden") R.kunden(); else if(PAGE === "kontakte") R.kontakte(); else if(PAGE === "wp") R.wp(); };
/* Content of the folder, null while it loads. Files can also be put there outside the app, so an older answer is checked again in the background. */
function tplOf(org){ const c = TPLC[org]; if(!c || (!c.busy && Date.now() - c.at > 60000)){ const n = TPLC[org] = {at: Date.now(), busy: true, v: c ? c.v : null};
  API("/api/v2/tpl/status", {kunde: org}).then(r => r.kunde, e => ({files: [], err: e.message})).then(v => { if(TPLC[org] !== n) return; const same = JSON.stringify(n.v) === JSON.stringify(v); n.v = v; n.busy = false; n.at = Date.now(); if(!same) tplRedraw() }) }
 return TPLC[org].v }
const tplUpBtn = org => `<button class="act lite tplupb" data-act="tplUp" data-arg="${esc(JSON.stringify(["tpl", org, kShort(org)]))}" title="Vorlage für Textdokumente oder Präsentationen hochladen. Sie liegt danach im Vorlagenordner von ${esc(org)}.">+ Vorlage</button>`;
const tplDirBtn = org => `<button class="ibtn" data-act="tplDir" data-arg="${esc(org)}" title="Vorlagenordner im Explorer oder Finder zeigen" aria-label="Vorlagenordner öffnen">${ic("open")}</button>`;
const tplDrop = org => `data-updir="${esc(org)}" data-upkind="tpl" data-upname="${esc(kShort(org))}"`;
/* fold: Schlüssel zum Aufklappen, dann stehen zuerst nur zwei Vorlagen da */
function tplListHTML(org, fold){ const T = tplOf(org); if(!T) return '<div class="empty">Lade Vorlagen …</div>'; if(T.err) return `<div class="empty">${esc(T.err)}</div>`;
 const row = f => fileRow({rel: f.rel, name: f.name}); return (fold ? foldRows(fold, T.files, row) : T.files.map(row).join(""))
  || '<div class="empty">Noch keine Vorlagen. Zieh Dateien hierher oder nimm „+ Vorlage“.</div>' }
const tplCount = org => ((tplOf(org) || {}).files || []).length;
/* Box for a page. cls and tag heading fit it to the page around it. */
const tplBoxHTML = (org, cls, h, fold) => `<section class="${cls}" ${tplDrop(org)}><${h}>${ic("doc")}Vorlagen<small>${tplCount(org)}</small><span class="tplbtns">${tplUpBtn(org)}${tplDirBtn(org)}</span></${h}>${tplListHTML(org, fold)}</section>`;
/* After an upload: every place that shows templates reads them again */
function tplChanged(){ TPLC = {}; if(PAGE === "einstellungen"){ TPLS = null; R.einstellungen() } else tplRedraw(); if($("#aufT")){ AUF.info = null; AUF.key = ""; aufRender(); aufLoad() } }
const TPLACT = {
 tplDir: async a => { try { const r = await API("/api/v2/wp/act", {op: "open_tpl", org: a || ""}); toast(r.opened ? "Vorlagenordner geöffnet." : "Ordner: " + r.abs); if(TPLS && !TPLS.own.exists) tplLoad() } catch(e){ fail(e) } },
 tplUp: a => { const [kind, dir, label] = JSON.parse(a); filePick(L => dropUpload(L, dir, label, kind), ".potx,.pptx,.dotx,.docx,.dotm,.md,.png,.jpg,.svg") }
};
