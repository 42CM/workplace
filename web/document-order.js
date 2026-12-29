/* „Dokument erstellen“: das eine Fenster für jeden Dokumentauftrag, aus dem Menü, Projekten, dem Board, Aufgaben, dem Editor und Gesprächen.
   Auch Protokoll, Frage zum Projekt und Rückblick auf einen Zeitraum laufen hier, mit eigenen Zeilen (lines) und eigenem Auftragstext (make).
   docOrder(o) öffnet es, docOrderSet(o) ändert Werte, solange es offen ist (Vorlagen und Speicherort werden neu geladen, der Text bleibt).
   o: title       Überschrift des Fensters
      name        worum es geht, steht in der Überschrift und im Dateinamen
      client, project, dir   Kunde, Projekt, Projektordner; jedes darf fehlen
      names       Wörter, die im Text kein Format meinen (Namen von Projekt und Kunde)
      text, fmt, kind        Vorbelegung
      files       Dateien als Grundlage. Dieselbe Liste wird geändert, wenn eine abgewählt wird.
      folder      false: Der Projektordner ist als Wissen zunächst abgewählt
      secs        Abschnitte aus Daily Notes [{path, date, h}]
      from        Datei, aus der das Dokument entsteht. Sie bestimmt den Vorschlag für den Speicherort.
      place       fester Vorschlag für den Speicherort
      none        Text für die Auswahl „kein Dokument“, zum Beispiel „Nur Briefing“. Sie gilt, bis der Text ein Dokument verlangt oder jemand eines wählt.
      hint        eigener Satz unter der Überschrift
      example     eigenes Beispiel im leeren Textfeld
      empty       true: Der Text darf fehlen
      fixed       true: Projekt und Kunde stehen fest, auch wenn keines gewählt ist
      lines       st => HTML, eigene Zeilen über den Angaben zum Dokument (Paare aus <label> und <div>)
      src, tpl    Vorbelegung der Vorlage: „eigene“, „kunde“, „ohne“ und die Datei
      pdf         false: ohne PDF daneben
      need        Hinweis, wenn der Text fehlt
      make        async (body, st) => body, passt den Auftrag an, bevor er startet. null: nicht starten, das Fenster bleibt offen.
      go          async (body, st) => …, statt den Auftrag selbst zu starten. body ist fertig für /api/v2/werk/start.
      done        (out, change) => …, nachdem der Auftrag gestartet ist. change: Der Auftrag ändert die Datei selbst.
      result      {rel, why}: Die Zeile „Ergebnis“ fragt, ob diese Datei geändert wird oder eine neue daraus entsteht. why: warum nur eine neue geht.
      back        Aktion für „Abbrechen“, wenn das Fenster aus einem anderen heraus geöffnet wurde
   Kunde und Projekt stehen zur Wahl, wenn beim Öffnen kein Projekt feststeht. Sonst erkennt work/place sie aus dem Text.
   Gelesen vor dem Programm in cockpit.html. */
"use strict";
const AUF_RE = /\b(erstell|mach(e|t)? mir|bau(e)? mir|entwirf|entwickl|schreib(e)? mir|bereite? .* vor)\w*.*\b(präsentation|powerpoint|folien|word|dokument|papier|konzept|angebot|arbeitsplan|bericht|brief|memo|protokoll|handout|steckbrief)|\b(präsentation|powerpoint|folien|word-dokument|dokument|papier|konzept|angebot|arbeitsplan|bericht|memo|protokoll|handout|steckbrief)\w*\b.{0,60}\b(erstell|vorbereit|vor\b|schreib|entwerf|entwirf|bau|fertig|mach)/i;   /* Verb vorn oder am Satzende */
const AUF = {of: {}};
const AUF_TASK = /\b(präsentation|powerpoint|folien|angebot|konzept|arbeitsplan|bericht|kurzpapier|memo|handout|steckbrief|protokoll)\w*\b[\s\S]*\b(erstell|schreib|entwirf|entwerf|entwickl|bau|mach|vorbereit|ausarbeit)\w*|\b(erstell|schreib|entwirf|entwerf|entwickl|bau|mach|vorbereit|ausarbeit)\w*\b[\s\S]*\b(präsentation|powerpoint|folien|angebot|konzept|arbeitsplan|bericht|kurzpapier|memo|handout|steckbrief)/i;
/* „Ich brauche eine Präsentation“ is an order, „der Kunde zeigt eine Präsentation“ is not */
const AUF_ORDER = /(^|[^a-zäöüß])(brauch|benötig|erstell|entw[eiu]rf|schreib|mach|bau|bereite|ausarbeit|vorbereit|soll|möchte|need|create|write|make|draft|prepare)/i;
/* names: what the project and the client are called. These words do not count as an order („Konzept Musterstadt“ is a name). */
function aufGuess(t, names){ const g = {}, said = String(t || ""); t = said;
 const v = WP.v || {}; (names || [v.name, v.title, v.kunde]).filter(Boolean).forEach(n => { t = t.split(n).join(" ") });
 if(/powerpoint|pptx|folien?\b|slides/i.test(t)) g.fmt = "pptx"; else if(/\bword\b|docx|seiten?\b|\bpages?\b/i.test(t)) g.fmt = "docx";
 else if(/(^|[^a-zäöüß])(präsentation|vortrag)/i.test(t)) g.fmt = "pptx"; else if(/dokument|papier|konzept|angebot|arbeitsplan|bericht|brief|memo|protokoll/i.test(t)) g.fmt = "docx";
 g.kind = /angebot|arbeitsplan|kalkulation/i.test(t) ? "angebot" : /protokoll/i.test(t) ? "protokoll" : /\bbrief(e|s)?\b|anschreiben/i.test(t) ? "brief" : /memo|kurzpapier|zwei seiten|1 seite|eine seite/i.test(t) ? "memo" : g.fmt === "pptx" ? "praesentation" : g.fmt ? "konzept" : "";
 const m = t.match(/(?:max(?:imal)?\.?|höchstens|bis zu|at most|up to|etwa|ca\.?|ungefähr)?\s*(\d{1,3}|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|zwölf|fünfzehn|zwanzig)\s*(folien|seiten|slides|pages)/i), en = m && /slides|pages/i.test(m[2]);
 if(m) g.scope = (/max|höchst|bis|at most|up to/i.test(m[0]) ? en ? "at most " : "höchstens " : "") + m[1] + " " + m[2];
 g.gespraech = /letzte[nm]? (gespräch|termin|treffen|meeting)|gesprächsnotiz|protokoll vom/i.test(t);
 g.vault = /\b(im|aus dem|den|dem) (ganzen |gesamten )?vault|ganze[nm]? vault|gesamte[nm]? vault|ganzen obsidian|ganzen wissen|alles was du (weißt|findest)|auch außerhalb|andere[nr]? projekte|ähnliche[nr]? projekte/i.test(t);
 g.tpl = /kundenvorlage|vorlage des kunden|im design des kunden|corporate design des kunden|client.?s? template/i.test(t) || /(vorlage (von|der|des)|template (of|from)) (?!mir\b|uns\b|me\b|us\b|(unserer? |meiner? |eigenen )?(firma|agentur))/i.test(said) ? "kunde" : /ohne vorlage|without (a )?template|schlicht/i.test(t) ? "ohne" : /meine[rn]? vorlage|\b(my|our) (own )?template|firmenvorlage|eigene[nr]? vorlage|mein design|unser design/i.test(t) ? "eigene" : "";
 return g }
/* „Mach daraus eine Präsentation“ asks for a new file, everything else for a change of this one */
const AUF_NEW = /(^|[^a-zäöüß])(daraus|neue[ns]? (datei|dokument|fassung|präsentation)|eigene[ns]? (datei|dokument)|turn (this|it) into|new (file|document))/i;
/* The scope only counts for the format it is meant for: „acht Folien“ says nothing about a text document */
const aufScope = (g, fmt) => g.scope && /folien|slides/i.test(g.scope) === (fmt === "pptx") ? g.scope : "";
/* Without a project the server may recognise one from the text. Then its client, templates and folder count. */
const aufCtx = () => AUF.of.project || AUF.of.fixed || !AUF.hit ? AUF.of : {...AUF.of, ...AUF.hit};
const aufPick = o => !o.lines && !o.from && !o.result && (!!o.pick || !o.project);
/* A client that the text names, with or without „Stadt“ or „Landkreis“ in front */
function aufClient(t){ const low = String(t || "").toLowerCase(), tok = n => kShort(n).replace(/^(Stadt|Landkreis|Kreis|Region|Gemeinde|LK|Hansestadt)\s+/i, "").toLowerCase();
 const h = (S.kunden || []).map(x => ({x, n: tok(x.name)})).filter(o => o.n.length >= 3 && new RegExp("(^|[^a-zäöüß])" + o.n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "($|[^a-zäöüß])").test(low)).sort((a, b) => b.n.length - a.n.length)[0]; return h ? h.x.name : "" }
const aufProjects = client => (S.kunden || []).filter(k => !client || k.name === client).flatMap(k => (k.proj || []).filter(p => p.path && p.group !== "done").map(p => ({name: p.name, client: k.name, dir: folUp(p.path)})));
function docOrder(o){ clearTimeout(AUF.tm); Object.assign(AUF, {of: {title: "Dokument erstellen", name: "", client: "", project: "", dir: "", files: [], secs: [], ...o}, info: null, key: "", hit: null, text: o.text || "", place: null, pick: false, more: false, vb: null, vbKey: "", set: {src_: {}, vb: {}}});
 ["fmt", "kind", "src", "tpl"].forEach(k => { if(o[k]) AUF.set[k] = o[k] }); if(o.place) AUF.set.place = o.place; const old = $("#aufT"); if(old) old.remove(); aufRender(true); aufLoad(); aufPlace() }
function docOrderSet(o){ if(!$("#aufT")) return; Object.assign(AUF.of, o); AUF.hit = null; delete AUF.set.src; delete AUF.set.tpl; delete AUF.set.base; AUF.set.src_ = {}; AUF.set.vb = {}; AUF.vb = null; AUF.vbKey = ""; if(o.place !== undefined || o.project !== undefined) AUF.set.place = o.place || undefined; aufRender(); aufLoad(); aufPlace() }
/* The menu item, and „für diesen Kunden“ or „aus dieser Vorlage“. An open project is filled in, everything can be changed. */
function docMenu(o){ const v = PAGE === "wp" && !o && WP.v; docOrder({pick: true, ...(v ? {name: v.name, client: v.kunde, project: v.name, dir: v.dir, secs: v.secs || []} : {}), ...o, done: () => { if(PAGE === "dateien") fpLoad() }}) }
/* From a project page: everything about the order comes from the open project */
const wpAuftragDlg = (text, title) => WP.v && wpOrder({title: title || "Dokument erstellen", text, files: WP.ki});
async function aufLoad(){ const x = aufCtx(), key = (x.client || "") + "|" + (x.dir || ""); if(AUF.info && AUF.key === key) return; AUF.key = key; let r;
 try { r = await API("/api/v2/werk/info", {kunde: x.client || "", project_dir: x.dir || ""}) } catch(e){ r = {err: e.message} } if(AUF.key !== key) return; AUF.info = {...r, key}; if($("#aufT")) aufRender() }
/* Where the file goes: the server suggests, the person decides. A chosen folder stays, whatever the text says later. */
async function aufPlace(){ if(AUF.set.place) return; const o = AUF.of, named = !o.project && !o.fixed && !o.client && aufClient(AUF.text) || "", n = AUF.pn = (AUF.pn || 0) + 1; let r;
 try { r = await API("/api/v2/place/guess", {path: o.from || "", text: AUF.text, project: o.from ? "" : o.project || "", kunde: o.client || named}) } catch(e){ r = {dir: "", err: e.message} } if(n !== AUF.pn || o !== AUF.of) return;
 AUF.place = r; AUF.hit = o.project || o.fixed ? null : r.project ? {project: r.project, client: r.client || o.client || named, dir: r.pdir || ""} : named ? {client: named} : null; if($("#aufT")){ aufRender(); aufLoad() } }
function aufState(){ const t = ($("#aufT") || {}).value; if(t !== undefined) AUF.text = t; const x = aufCtx(), S2 = AUF.set, g = aufGuess(AUF.text, x.names || [x.name, x.project, x.client]);
 const none = !!x.none && (S2.fmt ? S2.fmt === "none" : !(g.fmt && AUF_ORDER.test(AUF.text))), fmt = none ? "" : S2.fmt || g.fmt || "docx", kind = fmt === "pptx" ? "praesentation" : (S2.kind && S2.kind !== "praesentation" ? S2.kind : (g.kind && g.kind !== "praesentation" ? g.kind : "konzept"));
 const folder = !!(x.dir || x.client) && (S2.folder !== undefined ? S2.folder : x.folder !== false);
 const change = !!x.result && !x.result.why && (S2.res ? S2.res === "change" : !AUF_NEW.test(AUF.text));
 return {fmt, kind, none, change, ...tplChoice((AUF.info || {}).tpl, fmt, kind, S2, g.tpl), scope: S2.scope !== undefined ? S2.scope : aufScope(g, fmt), folder, gespraech: S2.gespraech !== undefined ? S2.gespraech : folder, pdf: S2.pdf !== undefined ? S2.pdf : x.pdf !== false, vault: S2.vault !== undefined ? S2.vault : !!g.vault, place: S2.place || (AUF.place || {}).dir || "", g} }
function aufLastTalk(){ const I = AUF.info || {}, t = (I.sources || []).find(s => s.typ === "Gespräch"), d = AUF.of.secs[0];
 if(t && d) return (t.rel.match(/\d{4}-\d{2}-\d{2}/) || [""])[0] >= (d.date || "") ? {rel: t.rel, t: t.t} : {rel: d.path, t: "Daily " + dm(d.date)};
 return t ? {rel: t.rel, t: t.t} : d ? {rel: d.path, t: "Daily " + dm(d.date) + (d.h ? " · " + d.h : "")} : null }
/* Which notes the AI reads: the folder and the last talk bring theirs, a tick in the list counts more */
function aufReads(st){ const lt = aufLastTalk(), own = AUF.set.src_; return r => own[r.rel] !== undefined ? own[r.rel] : !!(st.folder && r.on || st.gespraech && lt && lt.rel === r.rel) }
function aufForHTML(x){ const K = S.kunden || [], P = aufProjects(x.client), o = (v, t, on) => `<option value="${esc(v)}"${on ? " selected" : ""}>${esc(t)}</option>`; if(x.project && !P.some(p => p.name === x.project)) P.unshift({name: x.project});
 return `<label>Für</label><div><select id="aufC" aria-label="Kunde">${`<option value="">ohne Kunde</option>`}${(x.client && !K.some(k => k.name === x.client) ? [{name: x.client}] : []).concat(K).map(k => o(k.name, k.name, k.name === x.client)).join("")}</select><select id="aufPj" aria-label="Projekt"><option value="">ohne Projekt</option>${P.map(p => o(p.name, p.name, p.name === x.project)).join("")}</select>${AUF.hit && !AUF.of.fixed ? '<span class="mute small">aus deinem Text erkannt</span>' : ""}</div>` }
/* „Weitere Angaben“: seldom needed, closed at first */
function aufMoreHTML(x, st){ const I = AUF.info || {}, S2 = AUF.set, reads = aufReads(st), f = (id, l, ph) => `<label for="auf_${id}">${l}</label><div><input id="auf_${id}" data-auff="${id}" value="${esc(S2[id] || "")}" placeholder="${ph}"></div>`;
 const box = (k, rel, on, t, sub) => `<label class="aufn"><input type="checkbox" data-aufn="${k}" value="${esc(rel)}"${on ? " checked" : ""}><span data-noi18n>${esc(t)}</span><small>${sub}</small></label>`, docs = I.kdocs && I.kdocs.length ? I.kdocs : I.recent || [];
 return `<details class="ewmore" id="aufMore"${AUF.more ? " open" : ""}><summary>Weitere Angaben</summary><div class="aufg">
  ${f("title", "Titel", "z. B. Zwischenstand Datenplattform")}${f("audience", "Zielgruppe", "z. B. Lenkungskreis")}${f("tone", "Ton", "z. B. sachlich, motivierend")}
  <label>PDF</label><div>${tplChip(st.pdf, "aufSet", "pdf|" + (st.pdf ? "0" : "1"), "Zusätzlich als PDF")}</div>
  ${(I.sources || []).length ? `<label>Notizen</label><div class="aufns">${I.sources.map(s => box("src_", s.rel, reads(s), s.t, esc(s.typ))).join("")}</div>` : ""}
  ${docs.length ? `<label for="aufBase">Aufbauen auf</label><div><select id="aufBase"><option value="">nichts, neu anfangen</option>${docs.slice(0, 20).map(d => `<option value="${esc(d.rel)}"${d.rel === S2.base ? " selected" : ""}>${esc(d.name)} · ${dm(d.mtime)}</option>`).join("")}</select></div>` : ""}
  ${(AUF.vb || []).length ? `<label>Vorbilder</label><div class="aufns"><span class="mute small">Die KI übernimmt Aufbau und Linie, keine Inhalte.</span>${AUF.vb.map(v => box("vb", v.rel, S2.vb[v.rel], v.name.replace(/\.(pptx|docx)$/i, ""), `${esc(v.why)} · ${esc(v.date)}`)).join("")}</div>` : ""}
  ${x.go || x.make ? "" : `<label>Auftrag</label><div><button class="aufc" data-act="aufPrompt">Auftrag ansehen</button>${I.claude ? '<button class="aufc" data-act="aufApp" title="Öffnet die KI-App mit dem fertigen Auftrag. Du siehst, wie die KI arbeitet, und kannst nachsteuern.">In der KI-App ansehen</button>' : ""}<div id="aufPre"></div></div>`}</div></details>` }
/* Good earlier documents of the same kind, asked for only when someone opens „Weitere Angaben“ */
async function aufModels(){ if(!AUF.more) return; const st = aufState(), x = aufCtx(), key = [st.kind, x.client || "", AUF.set.title || AUF.text].join("|"); if(st.none || st.change || key === AUF.vbKey) return; AUF.vbKey = key; let r;
 try { r = await API("/api/v2/werk/vorbilder", {kind: st.kind, title: AUF.set.title || AUF.text, kunde: x.client || ""}) } catch(e){ r = {} } if(key !== AUF.vbKey || !$("#aufT")) return; const now = (r.items || []).filter(v => !x.files.includes(v.rel)); if(JSON.stringify(now) !== JSON.stringify(AUF.vb)){ AUF.vb = now; aufRender() } }
/* The folder as a path to read, with its last part first in view. act: opens and closes the list of folders */
const placeHTML = (dir, open, act) => `<button class="aufc on aufort" data-noi18n data-act="${act}" aria-expanded="${!!open}" title="${esc(dir)}">${ic("folder")}<span>${esc(dir.split("/").join(" › "))}</span></button><button class="aufc" data-act="${act}">${open ? "Fertig" : "Anderer Ort …"}</button>`;
function aufRender(full){ const x = aufCtx(), I = AUF.info, st = aufState(), lt = I && !I.err ? aufLastTalk() : null, chip = tplChip;
 const kinds = [["konzept", "Konzept / Bericht"], ["angebot", "Angebot / Arbeitsplan"], ["memo", "Kurzpapier"], ["protokoll", "Protokoll"], ["brief", "Brief"]];
 const guide = I && !I.err && st.src && st.src !== "ohne" ? ((st.src === "kunde" ? I.tpl.kunde : I.tpl.own) || {}).guide : "";
 const tplRow = !I ? '<span class="mute small">Lade Vorlagen …</span>' : I.err ? `<span class="err">${esc(I.err)}</span>` : tplRowHTML(st, st.fmt, x.client, "aufSet", "aufTpl", true) + (guide ? `<span class="mute small aufwhy">Die KI liest vorher die Anleitung <a class="lnk" data-noi18n data-act="path" data-arg="${esc(guide)}">${esc(guide.split("/").pop())}</a>.</span>` : "") + (!st.k.length && !st.o.length && !DW_SOLO ? '<a class="lnk small" data-act="stFind" data-arg="vorl|Vorlagenordner">In den Einstellungen hinzufügen</a>' : "");
 const P = AUF.place, why = AUF.set.place ? "" : P && (P.err || P.why) || "";
 const RES = !x.result ? "" : `<label>Ergebnis</label><div>${x.result.why ? "" : chip(st.change, "aufSet", "res|change", "Diese Datei ändern")}${chip(!st.change, "aufSet", "res|new", "Neue Datei daraus")}${x.result.why ? `<span class="mute small aufwhy">${esc(x.result.why)}</span>` : ""}</div>`;
 const G = st.change ? `${RES}<label>Speichern in</label><div><span class="mute small" data-noi18n>${esc(folUp(x.result.rel).split("/").join(" › "))}</span><span class="mute small aufwhy">Die Datei bleibt an ihrem Ort. Die Kopie von vorher liegt im Papierkorb.</span></div>` : `${x.lines ? x.lines(st) : ""}${aufPick(x) ? aufForHTML(x) : ""}${RES}<label>Format</label><div>${chip(st.fmt === "pptx", "aufSet", "fmt|pptx", ic("pres") + "Präsentation")}${chip(st.fmt === "docx", "aufSet", "fmt|docx", ic("note") + "Textdokument")}${x.none ? chip(st.none, "aufSet", "fmt|none", esc(x.none)) : ""}${st.fmt === "docx" ? `<select id="aufK" aria-label="Art des Dokuments">${kinds.map(([k, t]) => `<option value="${k}"${k === st.kind ? " selected" : ""}>${t}</option>`).join("")}</select>` : ""}</div>
   ${st.none ? "" : `<label>Umfang</label><div><input id="aufS" aria-label="Umfang" value="${esc(st.scope)}" placeholder="${st.fmt === "pptx" ? "z. B. höchstens 10 Folien" : "z. B. höchstens 3 Seiten"}"></div>
   <label>Vorlage</label><div>${tplRow}</div>`}
   ${st.none ? "" : `<label>Wissen</label><div class="aufw">
    ${x.dir || x.client ? chip(st.folder, "aufSet", "folder|" + (st.folder ? "0" : "1"), ic("folder") + (x.dir ? "Projektordner (Notizen, Gespräche, Dokumente)" : "Notizen zum Kunden"), x.dir || x.client) : ""}
    ${lt ? chip(st.gespraech, "aufSet", "gespraech|" + (st.gespraech ? "0" : "1"), ic("talk") + "Letztes Gespräch: " + esc(lt.t.slice(0, 40)), lt.rel) : ""}
    ${chip(st.vault, "aufSet", "vault|" + (st.vault ? "0" : "1"), ic("search") + "Ganzer Vault", "Die KI darf im ganzen Vault nach Hintergrund suchen: andere Projekte, Ressourcen, Profil. Dauert etwas länger.")}
    ${x.files.map((r, i) => `<span class="aufc on fix" title="${esc(r)}">${ic("doc")}<span data-noi18n>${esc(r.split("/").pop().slice(0, 40))}</span>${r === x.from ? "" : `<a data-act="aufDrop" data-arg="${i}" title="Nicht als Grundlage nehmen">✕</a>`}</span>`).join("")}</div>`}
   ${st.none ? "" : `<label>Speichern in</label><div>${st.place ? placeHTML(st.place, AUF.pick, "aufOrt") : P ? "" : '<span class="mute small">Suche den passenden Ort …</span>'}${why ? `<span class="mute small aufwhy">${esc(why)}</span>` : ""}${AUF.pick ? '<div class="folbox" id="aufFol"></div>' : ""}</div>`}`;
 const M = st.change || st.none ? "" : aufMoreHTML(x, st), app = I && !I.err && !I.claude && !x.go;
 if(full || !$("#aufG")){
  dlg(`<h3>${ic("spark")} <span>${esc(x.title)}</span>${x.name ? ` · <span data-noi18n>${esc(x.name)}</span>` : ""}</h3>
  <p class="mute small" style="margin-top:-4px">${x.hint || (aufPick(x) ? "Sag oder schreib, was entstehen soll. work/place liest Kunde, Projekt, Format, Umfang und Vorlage aus deinem Text, darunter kannst du alles korrigieren. Die KI arbeitet im Hintergrund." : "Sag oder schreib, was entstehen soll. work/place liest Format, Umfang und Vorlage aus deinem Text, darunter kannst du alles korrigieren. Die KI arbeitet im Hintergrund.")}</p>
  <div class="auft"><textarea id="aufT" rows="5" placeholder="${esc(x.example || "z. B. Erstelle mir eine Präsentation mit höchstens 10 Folien für die Lenkungsgruppe. Nimm meine Vorlage, das letzte Gespräch und den Arbeitsplan. Ziel: Entscheidung über Phase 2.")}">${esc(AUF.text)}</textarea>
   ${micBtn("aufT", {big: true})}</div>
  <div class="aufg" id="aufG">${G}</div><div id="aufM">${M}</div>
  <div class="bb">${x.result ? `<a class="lnk small" data-act="aufEdit" style="margin-right:auto;align-self:center">Im Editor öffnen</a>` : ""}<button class="hbtn" data-act="${x.back || "dlgClose"}">Abbrechen</button><button class="bigbtn" id="aufGoB" data-act="aufGo">${ic("spark")}KI beauftragen</button></div>`);
  const ta = $("#aufT"); ta.oninput = () => { AUF.text = ta.value; clearTimeout(AUF.tm); AUF.tm = setTimeout(() => { if(!$("#aufT")) return; aufRender(); if(!AUF.of.project && !AUF.of.from) aufPlace() }, 400) }; ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length)
 } else { const F = document.activeElement, at = F && F.closest("#aufG,#aufM") ? F.id ? "#" + F.id : F.dataset.aufn ? `[data-aufn][value="${CSS.escape(F.value)}"]` : F.dataset.act ? `[data-act="${F.dataset.act}"][data-arg^="${CSS.escape((F.dataset.arg || "").split("|")[0])}"]` : "" : "", cur = at && F.selectionStart; $("#aufG").innerHTML = G; $("#aufM").innerHTML = M;
  if(at){ const e = dlgEl(at); if(e){ e.focus({preventScroll: true}); if(cur != null) try { e.setSelectionRange(cur, cur) } catch(_){} } } const ta = $("#aufT"); if(ta && ta.value !== AUF.text) ta.value = AUF.text }
 const gb = $("#aufGoB"); if(gb && app && !st.change) gb.innerHTML = ic("spark") + "In der KI-App öffnen"; if(gb) gb.disabled = !st.change && (!I || !!I.err || I.key !== AUF.key || !st.none && !AUF.place && !AUF.set.place);
 const sk = $("#aufK"); if(sk) sk.onchange = () => { AUF.set.kind = sk.value; aufRender() };
 const ss = $("#aufS"); if(ss) ss.oninput = () => { AUF.set.scope = ss.value };
 const stp = $("#aufTpl"); if(stp) stp.onchange = () => { AUF.set.tpl = stp.value };
 const fc = $("#aufC"); if(fc) fc.onchange = () => aufFor(fc.value, ""); const fp = $("#aufPj"); if(fp) fp.onchange = () => aufFor($("#aufC").value, fp.value);
 const ms = $("#aufMore"); if(ms) ms.ontoggle = () => { AUF.more = ms.open; aufModels() }; const bs = $("#aufBase"); if(bs) bs.onchange = () => { AUF.set.base = bs.value };
 $$("[data-auff]").forEach(e => { e.oninput = () => { AUF.set[e.dataset.auff] = e.value } }); $$("[data-aufn]").forEach(e => { e.onchange = () => { AUF.set[e.dataset.aufn][e.value] = e.checked } }); aufModels();
 if($("#aufFol")) folMount("aufFol", {sel: st.place, pick: d => { AUF.set.place = d; AUF.pick = false; aufRender() }}) }
const dlgEl = s => { try { return $("#dlg " + s) } catch(_){ return null } };
/* A choice under „Für“ counts from now on, also „ohne Kunde“. Templates, notes and folder follow, the text stays. */
function aufFor(client, name){ const p = name ? aufProjects(client).find(q => q.name === name) || {name, client, dir: aufCtx().dir} : null, c = p ? p.client || client : client; docOrderSet({project: p ? p.name : "", client: c, dir: p ? p.dir : "", name: p ? p.name : c, names: [p && p.name, c], secs: [], pick: true, fixed: true}) }
/* The finished order, ready for /api/v2/werk/start */
function aufBody(st){ const x = aufCtx(), I = AUF.info || {}, lt = aufLastTalk(), files = x.files, S2 = AUF.set, reads = aufReads(st), vb = Object.keys(S2.vb).filter(k => S2.vb[k]);
 const sources = [...new Set([...files, ...(I.sources || []).filter(reads).map(s => s.rel), ...(st.gespraech && lt && reads(lt) ? [lt.rel] : []), ...(st.folder ? x.secs.slice(0, 3).map(s => s.path) : [])])];
 const pre = /^statusbericht/i.test(AUF.text.trim()) ? "Statusbericht" : {praesentation: "Präsentation", angebot: "Angebot", protokoll: "Protokoll", brief: "Brief"}[st.kind] || "", nm = (x.name || x.project || "").slice(0, 40);
 return {template: st.src === "ohne" ? "" : st.tpl, tpl_source: st.src, kind: st.kind, kunde: st.folder || !x.dir || st.src === "kunde" ? x.client || "" : "", project: st.folder ? x.project || "" : "", project_dir: st.folder ? x.dir : "", title: (S2.title || "").trim() || [pre, nm].filter(Boolean).join(" ") || AUF.text.trim().split(/[.!?\n]/)[0].slice(0, 50), scope: st.scope, brief: AUF.text, mode: "bg", pdf: st.pdf, sources, vault_wide: st.vault, place: st.place, audience: S2.audience || "", tone: S2.tone || "", base: S2.base || "", vorbilder: vb} }
/* Protokoll, question and look back: the same window with an own order text. folder and notes of the project count as always. */
const wpOrder = o => { const v = WP.v; WP.menu = false; return docOrder({name: v.name, client: v.kunde, project: v.name, dir: v.dir, secs: v.secs || [], done: wpJobAdd, ...o}) };
const AUFACT = ({
 docNew: () => docMenu(),
 werkFor: a => docMenu({client: a}),
 wpAuftrag: () => wpAuftragDlg(""),
 wpAuftragFromRec: () => wpAuftragDlg(RC.last || ""),
 wpAuftragTask: a => wpAuftragDlg(a.replace(/\s*\(im Workplace mit Auftrag an (?:Claude|die KI) starten\)\s*/i, "").replace(/\s*(erstellen )?lassen\b/i, " erstellen").trim()),
 aufSet: a => { const [k, val] = a.split("|"); AUF.set[k] = /^(gespraech|vault|folder|pdf)$/.test(k) ? val === "1" : val; if(k === "folder" || k === "gespraech") AUF.set.src_ = {}; if(k === "src" || k === "fmt") delete AUF.set.tpl; aufRender() },
 aufDrop: a => { AUF.of.files.splice(+a, 1); aufRender() },
 aufEdit: () => { const r = AUF.of.result.rel; dlgClose(); return FILEACT.fileOpen(r) },
 aufOrt: () => { AUF.pick = !AUF.pick; aufRender() },
 aufGo: async () => { const st = aufState(), o = AUF.of; if(!AUF.text.trim() && !o.empty) return toast(st.change ? "Sag oder schreib kurz, was sich ändern soll." : o.need || "Sag oder schreib kurz, was die KI erstellen soll.");
  if(st.change){ const rel = o.result.rel; if(await dlgSave(async () => { try { return await API("/api/v2/office/ki", {path: rel, auftrag: AUF.text, modus: "aendern"}) } catch(e){ fail(e) } })){ toast("Die KI ändert die Datei im Hintergrund. Eine Kopie von vorher liegt im Papierkorb."); if(o.done) o.done(rel, true) } return }
  if(!st.none && st.src === "") return toast("Bitte zuerst die Vorlage wählen: Kunde oder eigene.");
  const first = AUF.text.replace(/\s+/g, " ").replace(/^(bitte |kannst du |claude,? )+/i, "").split(/[.!?]/)[0], app = !o.go && AUF.info && !AUF.info.claude; let body = aufBody(st);
  if(o.go) return dlgSave(async () => { try { await o.go(body, st); return true } catch(e){ fail(e) } });
  if(app) return aufApp(body);
  let r; if(!(await dlgSave(async () => { try { if(o.make) body = await o.make(body, st); return body && (r = await API("/api/v2/werk/start", body)) } catch(e){ fail(e) } }))) return;
  o.files.length = 0; toast("Die KI arbeitet im Hintergrund: " + r.out.split("/").pop() + (first ? " (" + first.slice(0, 60) + (first.length > 60 ? "…" : "") + ")" : "")); if(o.done) o.done(r.out) },
 aufApp: () => aufApp(aufBody(aufState())),
 aufPrompt: async () => { const st = aufState(); if(!st.src) return toast("Bitte zuerst die Vorlage wählen: Kunde oder eigene."); let r; try { r = await API("/api/v2/werk/prompt", {...aufBody(st), mode: "app"}) } catch(e){ return fail(e) }
  const p = $("#aufPre"); if(p){ p.innerHTML = `<pre class="aufpre" data-noi18n>${esc(r.prompt)}</pre><button class="hbtn" data-act="aufCopy">Kopieren</button>`; p.scrollIntoView({block: "nearest"}) } },
 aufCopy: () => { const p = $("#aufPre pre"); return navigator.clipboard && navigator.clipboard.writeText(p ? p.textContent : "").then(() => toast("Kopiert.")).catch(() => toast("Kopieren ging nicht.", "err")) }
});
/* The same order in the AI app, to watch and steer */
async function aufApp(body){ const o = AUF.of, st = aufState(); if(!AUF.text.trim() && !o.empty) return toast("Sag oder schreib kurz, was die KI erstellen soll."); if(st.src === "") return toast("Bitte zuerst die Vorlage wählen: Kunde oder eigene."); let r;
 if(await dlgSave(async () => { try { if(o.make) body = await o.make(body, st); return body && (r = await API("/api/v2/werk/start", {...body, mode: "app"})) } catch(e){ fail(e) } })) toast(`Die KI-App wird geöffnet${r.clipboard ? ", der Auftrag liegt auch in der Zwischenablage" : ""}. Ziel: ${r.out}`, "ok") }
