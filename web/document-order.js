/* „Dokument erstellen“: das eine Fenster für jeden Dokumentauftrag, aus Projekten, dem Board, Aufgaben, dem Editor und Gesprächen.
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
      wide        false: kein Weg zur Seite mit Quellenwahl
      go          async (body, st) => …, statt den Auftrag selbst zu starten. body ist fertig für /api/v2/werk/start.
      done        (out, change) => …, nachdem der Auftrag gestartet ist. change: Der Auftrag ändert die Datei selbst.
      result      {rel, why}: Die Zeile „Ergebnis“ fragt, ob diese Datei geändert wird oder eine neue daraus entsteht. why: warum nur eine neue geht.
      back        Aktion für „Abbrechen“, wenn das Fenster aus einem anderen heraus geöffnet wurde
   Gelesen vor dem Programm in cockpit.html. */
"use strict";
const AUF_RE = /\b(erstell|mach(e|t)? mir|bau(e)? mir|entwirf|entwickl|schreib(e)? mir|bereite? .* vor)\w*.*\b(präsentation|powerpoint|folien|word|dokument|papier|konzept|angebot|arbeitsplan|bericht|brief|memo|protokoll|handout|steckbrief)|\b(präsentation|powerpoint|folien|word-dokument|dokument|papier|konzept|angebot|arbeitsplan|bericht|memo|protokoll|handout|steckbrief)\w*\b.{0,60}\b(erstell|vorbereit|vor\b|schreib|entwerf|entwirf|bau|fertig|mach)/i;   /* Verb vorn oder am Satzende */
const AUF = {of: {}};
const AUF_TASK = /\b(präsentation|powerpoint|folien|angebot|konzept|arbeitsplan|bericht|kurzpapier|memo|handout|steckbrief|protokoll)\w*\b[\s\S]*\b(erstell|schreib|entwirf|entwerf|entwickl|bau|mach|vorbereit|ausarbeit)\w*|\b(erstell|schreib|entwirf|entwerf|entwickl|bau|mach|vorbereit|ausarbeit)\w*\b[\s\S]*\b(präsentation|powerpoint|folien|angebot|konzept|arbeitsplan|bericht|kurzpapier|memo|handout|steckbrief)/i;
/* „Ich brauche eine Präsentation“ is an order, „der Kunde zeigt eine Präsentation“ is not */
const AUF_ORDER = /(^|[^a-zäöüß])(brauch|benötig|erstell|entw[eiu]rf|schreib|mach|bau|bereite|ausarbeit|vorbereit|soll|möchte|need|create|write|make|draft|prepare)/i;
/* names: what the project and the client are called. These words do not count as an order („Konzept Musterstadt“ is a name). */
function aufGuess(t, names){ const g = {}; t = String(t || "");
 const v = WP.v || {}; (names || [v.name, v.title, v.kunde]).filter(Boolean).forEach(n => { t = t.split(n).join(" ") });
 if(/powerpoint|pptx|folien?\b|slides/i.test(t)) g.fmt = "pptx"; else if(/\bword\b|docx|seiten?\b/i.test(t)) g.fmt = "docx";
 else if(/(^|[^a-zäöüß])(präsentation|vortrag)/i.test(t)) g.fmt = "pptx"; else if(/dokument|papier|konzept|angebot|arbeitsplan|bericht|brief|memo|protokoll/i.test(t)) g.fmt = "docx";
 g.kind = /angebot|arbeitsplan|kalkulation/i.test(t) ? "angebot" : /protokoll/i.test(t) ? "protokoll" : /\bbrief(e|s)?\b|anschreiben/i.test(t) ? "brief" : /memo|kurzpapier|zwei seiten|1 seite|eine seite/i.test(t) ? "memo" : g.fmt === "pptx" ? "praesentation" : g.fmt ? "konzept" : "";
 const m = t.match(/(?:max(?:imal)?\.?|höchstens|bis zu|etwa|ca\.?|ungefähr)?\s*(\d{1,3}|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|zwölf|fünfzehn|zwanzig)\s*(folien|seiten|slides)/i);
 if(m) g.scope = (/max|höchst|bis/i.test(m[0]) ? "höchstens " : "") + m[1] + " " + m[2].replace(/slides/i, "Folien");
 g.gespraech = /letzte[nm]? (gespräch|termin|treffen|meeting)|gesprächsnotiz|protokoll vom/i.test(t);
 g.vault = /\b(im|aus dem|den|dem) (ganzen |gesamten )?vault|ganze[nm]? vault|gesamte[nm]? vault|ganzen obsidian|ganzen wissen|alles was du (weißt|findest)|auch außerhalb|andere[nr]? projekte|ähnliche[nr]? projekte/i.test(t);
 g.tpl = /kundenvorlage|vorlage des kunden|im design des kunden|corporate design des kunden/i.test(t) ? "kunde" : /ohne vorlage|schlicht/i.test(t) ? "ohne" : /meine[rn]? vorlage|firmenvorlage|eigene[nr]? vorlage|mein design|unser design/i.test(t) ? "eigene" : "";
 return g }
/* „Mach daraus eine Präsentation“ asks for a new file, everything else for a change of this one */
const AUF_NEW = /(^|[^a-zäöüß])(daraus|neue[ns]? (datei|dokument|fassung|präsentation)|eigene[ns]? (datei|dokument)|turn (this|it) into|new (file|document))/i;
/* The scope only counts for the format it is meant for: „acht Folien“ says nothing about a text document */
const aufScope = (g, fmt) => g.scope && /folien/i.test(g.scope) === (fmt === "pptx") ? g.scope : "";
/* Without a project the server may recognise one from the text. Then its client, templates and folder count. */
const aufCtx = () => AUF.of.project || !AUF.hit ? AUF.of : {...AUF.of, ...AUF.hit};
function docOrder(o){ clearInterval(AUF.poll); clearTimeout(AUF.tm); Object.assign(AUF, {of: {title: "Dokument erstellen", name: "", client: "", project: "", dir: "", files: [], secs: [], ...o}, info: null, key: "", hit: null, text: o.text || "", rec: 0, place: null, pick: false, set: {}});
 ["fmt", "kind"].forEach(k => { if(o[k]) AUF.set[k] = o[k] }); if(o.place) AUF.set.place = o.place; const old = $("#aufT"); if(old) old.remove(); aufRender(true); aufLoad(); aufPlace() }
function docOrderSet(o){ if(!$("#aufT")) return; Object.assign(AUF.of, o); AUF.hit = null; delete AUF.set.src; delete AUF.set.tpl; if(o.place !== undefined || o.project !== undefined) AUF.set.place = o.place || undefined; aufRender(); aufLoad(); aufPlace() }
/* From a project page: everything about the order comes from the open project */
function wpAuftragDlg(text, titel){ const v = WP.v; if(!v) return; WP.menu = false; docOrder({title: titel || "Dokument erstellen", name: v.name, client: v.kunde, project: v.name, dir: v.dir, text, files: WP.ki, secs: v.secs || [], done: wpJobAdd}) }
async function aufLoad(){ const x = aufCtx(), key = (x.client || "") + "|" + (x.dir || ""); if(AUF.info && AUF.key === key) return; AUF.key = key; let r;
 try { r = await API("/api/v2/werk/info", {kunde: x.client || "", project_dir: x.dir || ""}) } catch(e){ r = {err: e.message} } if(AUF.key !== key) return; AUF.info = {...r, key}; if($("#aufT")) aufRender() }
/* Where the file goes: the server suggests, the person decides. A chosen folder stays, whatever the text says later. */
async function aufPlace(){ if(AUF.set.place) return; const o = AUF.of, n = AUF.pn = (AUF.pn || 0) + 1; let r;
 try { r = await API("/api/v2/place/guess", {path: o.from || "", text: AUF.text, project: o.from ? "" : o.project || "", kunde: o.client || ""}) } catch(e){ r = {dir: "", err: e.message} } if(n !== AUF.pn || o !== AUF.of) return;
 AUF.place = r; AUF.hit = !o.project && !o.fixed && r.project ? {project: r.project, client: r.client || o.client, dir: r.pdir || ""} : null; if($("#aufT")){ aufRender(); aufLoad() } }
function aufState(){ const t = ($("#aufT") || {}).value; if(t !== undefined) AUF.text = t; const x = aufCtx(), S2 = AUF.set, g = aufGuess(AUF.text, x.names || [x.name, x.project, x.client]);
 const none = !!x.none && (S2.fmt ? S2.fmt === "none" : !(g.fmt && AUF_ORDER.test(AUF.text))), fmt = none ? "" : S2.fmt || g.fmt || "docx", kind = fmt === "pptx" ? "praesentation" : (S2.kind && S2.kind !== "praesentation" ? S2.kind : (g.kind && g.kind !== "praesentation" ? g.kind : "konzept"));
 const folder = !!x.dir && (S2.folder !== undefined ? S2.folder : x.folder !== false);
 const change = !!x.result && !x.result.why && (S2.res ? S2.res === "change" : !AUF_NEW.test(AUF.text));
 return {fmt, kind, none, change, ...tplChoice((AUF.info || {}).tpl, fmt, kind, S2, g.tpl), scope: S2.scope !== undefined ? S2.scope : aufScope(g, fmt), folder, gespraech: S2.gespraech !== undefined ? S2.gespraech : folder, vault: S2.vault !== undefined ? S2.vault : !!g.vault, place: S2.place || (AUF.place || {}).dir || "", g} }
function aufLastTalk(){ const I = AUF.info || {}, t = (I.sources || []).find(s => s.typ === "Gespräch"), d = AUF.of.secs[0];
 if(t && d) return (t.rel.match(/\d{4}-\d{2}-\d{2}/) || [""])[0] >= (d.date || "") ? {rel: t.rel, t: t.t} : {rel: d.path, t: "Daily " + dm(d.date)};
 return t ? {rel: t.rel, t: t.t} : d ? {rel: d.path, t: "Daily " + dm(d.date) + (d.h ? " · " + d.h : "")} : null }
/* The folder as a path to read, with its last part first in view. act: opens and closes the list of folders */
const placeHTML = (dir, open, act) => `<button class="aufc on aufort" data-noi18n data-act="${act}" aria-expanded="${!!open}" title="${esc(dir)}">${ic("folder")}<span>${esc(dir.split("/").join(" › "))}</span></button><button class="aufc" data-act="${act}">${open ? "Fertig" : "Anderer Ort …"}</button>`;
function aufRender(full){ const x = aufCtx(), I = AUF.info, st = aufState(), lt = I && !I.err ? aufLastTalk() : null, chip = tplChip;
 const kinds = [["konzept", "Konzept / Bericht"], ["angebot", "Angebot / Arbeitsplan"], ["memo", "Kurzpapier"], ["protokoll", "Protokoll"], ["brief", "Brief"]];
 const tplRow = !I ? '<span class="mute small">Lade Vorlagen …</span>' : I.err ? `<span class="err">${esc(I.err)}</span>` : tplRowHTML(st, st.fmt, x.client, "aufSet", "aufTpl", true);
 const P = AUF.place, why = AUF.set.place ? "" : P && (P.err || P.why) || "";
 const RES = !x.result ? "" : `<label>Ergebnis</label><div>${x.result.why ? "" : chip(st.change, "aufSet", "res|change", "Diese Datei ändern")}${chip(!st.change, "aufSet", "res|new", "Neue Datei daraus")}${x.result.why ? `<span class="mute small aufwhy">${esc(x.result.why)}</span>` : ""}</div>`;
 const G = st.change ? `${RES}<label>Speichern in</label><div><span class="mute small" data-noi18n>${esc(folUp(x.result.rel).split("/").join(" › "))}</span><span class="mute small aufwhy">Die Datei bleibt an ihrem Ort. Die Kopie von vorher liegt im Papierkorb.</span></div>` : `${x.lines ? x.lines(st) : ""}${RES}<label>Format</label><div>${chip(st.fmt === "pptx", "aufSet", "fmt|pptx", ic("pres") + "Präsentation")}${chip(st.fmt === "docx", "aufSet", "fmt|docx", ic("note") + "Textdokument")}${x.none ? chip(st.none, "aufSet", "fmt|none", esc(x.none)) : ""}${st.fmt === "docx" ? `<select id="aufK" aria-label="Art des Dokuments">${kinds.map(([k, t]) => `<option value="${k}"${k === st.kind ? " selected" : ""}>${t}</option>`).join("")}</select>` : ""}</div>
   ${st.none ? "" : `<label>Umfang</label><div><input id="aufS" aria-label="Umfang" value="${esc(st.scope)}" placeholder="${st.fmt === "pptx" ? "z. B. höchstens 10 Folien" : "z. B. höchstens 3 Seiten"}"></div>
   <label>Vorlage</label><div>${tplRow}</div>`}
   ${st.none ? "" : `<label>Wissen</label><div class="aufw">
    ${x.dir ? chip(st.folder, "aufSet", "folder|" + (st.folder ? "0" : "1"), ic("folder") + "Projektordner (Notizen, Gespräche, Dokumente)", x.dir) : ""}
    ${lt ? chip(st.gespraech, "aufSet", "gespraech|" + (st.gespraech ? "0" : "1"), ic("talk") + "Letztes Gespräch: " + esc(lt.t.slice(0, 40)), lt.rel) : ""}
    ${chip(st.vault, "aufSet", "vault|" + (st.vault ? "0" : "1"), ic("search") + "Ganzer Vault", "Die KI darf im ganzen Vault nach Hintergrund suchen: andere Projekte, Ressourcen, Profil. Dauert etwas länger.")}
    ${x.files.map((r, i) => `<span class="aufc on fix" title="${esc(r)}">${ic("doc")}<span data-noi18n>${esc(r.split("/").pop().slice(0, 40))}</span>${r === x.from ? "" : `<a data-act="aufDrop" data-arg="${i}" title="Nicht als Grundlage nehmen">✕</a>`}</span>`).join("")}</div>`}
   ${st.none ? "" : `<label>Speichern in</label><div>${st.place ? placeHTML(st.place, AUF.pick, "aufOrt") : P ? "" : '<span class="mute small">Suche den passenden Ort …</span>'}${why ? `<span class="mute small aufwhy">${esc(why)}</span>` : ""}${AUF.pick ? '<div class="folbox" id="aufFol"></div>' : ""}</div>`}`;
 const mic = `${ic("mic")}<span>${AUF.rec === 2 ? "Schreibe mit …" : AUF.rec ? "Fertig" : "Einsprechen"}</span>`;
 if(full || !$("#aufG")){
  dlg(`<h3>${ic("spark")} <span>${esc(x.title)}</span>${x.name ? ` · <span data-noi18n>${esc(x.name)}</span>` : ""}</h3>
  <p class="mute small" style="margin-top:-4px">${x.hint || "Sag oder schreib, was entstehen soll. work/place liest Format, Umfang und Vorlage aus deinem Text, darunter kannst du alles korrigieren. Die KI arbeitet im Hintergrund."}</p>
  <div class="auft"><textarea id="aufT" rows="5" placeholder="${esc(x.example || "z. B. Erstelle mir eine Präsentation mit höchstens 10 Folien für die Lenkungsgruppe. Nimm meine Vorlage, das letzte Gespräch und den Arbeitsplan. Ziel: Entscheidung über Phase 2.")}">${esc(AUF.text)}</textarea>
   <button class="aufmic" id="aufMic" data-act="aufRec">${mic}</button></div>
  <div class="aufg" id="aufG">${G}</div>
  <div class="bb">${x.result ? `<a class="lnk small" data-act="aufEdit" style="margin-right:auto;align-self:center">Im Editor öffnen</a>` : x.wide === false || DW_SOLO ? "" : '<a class="lnk small auflk" data-act="wpDocWerk" style="margin-right:auto;align-self:center">Ausführlich mit Quellenwahl …</a>'}<button class="hbtn" data-act="${x.back || "dlgClose"}">Abbrechen</button><button class="bigbtn" id="aufGoB" data-act="aufGo">${ic("spark")}KI beauftragen</button></div>`);
  const ta = $("#aufT"); ta.oninput = () => { AUF.text = ta.value; clearTimeout(AUF.tm); AUF.tm = setTimeout(() => { if(!$("#aufT")) return; aufRender(); if(!AUF.of.project && !AUF.of.from) aufPlace() }, 400) }; ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length)
 } else { $("#aufG").innerHTML = G; const ta = $("#aufT"); if(ta && ta.value !== AUF.text) ta.value = AUF.text }
 const mb = $("#aufMic"); mb.innerHTML = mic; mb.classList.toggle("live", !!AUF.rec); mb.title = AUF.rec ? "Aufnahme beenden" : "Einsprechen (Whisper auf deinem Rechner)";
 const gb = $("#aufGoB"); if(gb) gb.disabled = !st.change && (!I || !!I.err || I.key !== AUF.key || !st.none && !AUF.place && !AUF.set.place);
 const sk = $("#aufK"); if(sk) sk.onchange = () => { AUF.set.kind = sk.value; aufRender() };
 const ss = $("#aufS"); if(ss) ss.oninput = () => { AUF.set.scope = ss.value };
 const stp = $("#aufTpl"); if(stp) stp.onchange = () => { AUF.set.tpl = stp.value };
 if($("#aufFol")) folMount("aufFol", {sel: st.place, pick: d => { AUF.set.place = d; AUF.pick = false; aufRender() }}) }
/* The finished order, ready for /api/v2/werk/start */
function aufBody(st){ const x = aufCtx(), I = AUF.info || {}, lt = aufLastTalk(), files = x.files;
 const sources = [...new Set([...files, ...(st.folder ? (I.sources || []).filter(s => s.on).map(s => s.rel) : []), ...(st.gespraech && lt ? [lt.rel] : []), ...(st.folder ? x.secs.slice(0, 3).map(s => s.path) : [])])];
 const pre = /^statusbericht/i.test(AUF.text.trim()) ? "Statusbericht" : {praesentation: "Präsentation", angebot: "Angebot", protokoll: "Protokoll", brief: "Brief"}[st.kind] || "", nm = (x.name || x.project || "").slice(0, 40);
 return {template: st.src === "ohne" ? "" : st.tpl, tpl_source: st.src, kind: st.kind, kunde: st.folder || !x.dir || st.src === "kunde" ? x.client || "" : "", project: st.folder ? x.project || "" : "", project_dir: st.folder ? x.dir : "", title: [pre, nm].filter(Boolean).join(" ") || AUF.text.trim().split(/[.!?\n]/)[0].slice(0, 50), scope: st.scope, brief: AUF.text, mode: "bg", pdf: true, sources, vault_wide: st.vault, place: st.place} }
const AUFACT = ({
 wpAuftrag: () => wpAuftragDlg(""),
 wpAuftragFromRec: () => wpAuftragDlg(RC.last || ""),
 wpAuftragTask: a => wpAuftragDlg(a.replace(/\s*\(im Workplace mit Auftrag an (?:Claude|die KI) starten\)\s*/i, "").replace(/\s*(erstellen )?lassen\b/i, " erstellen").trim()),
 aufSet: a => { const [k, val] = a.split("|"); AUF.set[k] = /^(gespraech|vault|folder)$/.test(k) ? val === "1" : val; if(k === "src" || k === "fmt") delete AUF.set.tpl; aufRender() },
 aufDrop: a => { AUF.of.files.splice(+a, 1); aufRender() },
 aufEdit: () => { const r = AUF.of.result.rel; dlgClose(); return DOKX.test(r) || /\.(md|txt)$/i.test(r) ? dokOpen(r) : API("/api/v2/office/oeffnen", {path: r}).catch(fail) },
 aufOrt: () => { AUF.pick = !AUF.pick; aufRender() },
 aufRec: async () => { if(AUF.rec === 2) return;
  if(!AUF.rec){ try { await API("/api/rec/start", {target: "auto", meta: {}}); AUF.rec = 1; aufRender() } catch(e){ fail(e) } return }
  AUF.rec = 2; aufRender(); try { await API("/api/rec/stop", {}) } catch(e){ AUF.rec = 0; return fail(e) }
  const t0 = Date.now(); clearInterval(AUF.poll); AUF.poll = steadyPoll(async () => { let s; try { s = await API("/api/rec") } catch(e){ return }
   if(s.state === "done" || s.state === "error" || Date.now() - t0 > 300000){ clearInterval(AUF.poll); AUF.rec = 0;
    if(s.state === "done" && s.text){ const ta = $("#aufT"); AUF.text = ((ta ? ta.value : AUF.text).trim() + " " + s.text.trim()).trim(); if(ta) ta.value = AUF.text } else if(s.state === "error") toast(s.error || "Aufnahme fehlgeschlagen.");
    API("/api/rec/reset", {}).catch(() => {}); if($("#aufT")){ aufRender(); if(!AUF.of.project && !AUF.of.from) aufPlace() } } }, 400) },
 aufGo: async () => { const st = aufState(), o = AUF.of; if(!AUF.text.trim() && !o.empty) return toast(st.change ? "Sag oder schreib kurz, was sich ändern soll." : "Sag oder schreib kurz, was die KI erstellen soll.");
  if(st.change){ const rel = o.result.rel; if(await dlgSave(async () => { try { return await API("/api/v2/office/ki", {path: rel, auftrag: AUF.text, modus: "aendern"}) } catch(e){ fail(e) } })){ toast("Die KI ändert die Datei im Hintergrund. Eine Kopie von vorher liegt im Papierkorb."); if(o.done) o.done(rel, true) } return }
  if(!st.none && st.src === "") return toast("Bitte zuerst die Vorlage wählen: Kunde oder eigene.");
  const first = AUF.text.replace(/\s+/g, " ").replace(/^(bitte |kannst du |claude,? )+/i, "").split(/[.!?]/)[0], body = aufBody(st);
  if(o.go) return dlgSave(async () => { try { await o.go(body, st); return true } catch(e){ fail(e) } });
  let r; if(!(await dlgSave(async () => { try { return r = await API("/api/v2/werk/start", body) } catch(e){ fail(e) } }))) return;
  o.files.length = 0; toast("Die KI arbeitet im Hintergrund: " + r.out.split("/").pop() + (first ? " (" + first.slice(0, 60) + (first.length > 60 ? "…" : "") + ")" : "")); if(o.done) o.done(r.out) }
});
