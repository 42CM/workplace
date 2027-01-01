/* Eingabefenster (ab 2.24.0): je eines für Person, Aufgabe, Termin, Organisation und Projekt. Jede Stelle öffnet dasselbe Fenster, je nach Ort sind
   Felder vorbelegt. web/cockpit.html und web/project-window.html laden diese Datei nach people-picker.js.
   werkzeuge/tests/sharedtest.py prüft, dass keine zweite Umsetzung entsteht. Was es zu wählen gibt, liefert /api/v3/entry (entries.py).
   entryWin(typ, o)  Aufgabe, Termin, Organisation, Projekt. o:
      id      Nummer, id oder Name des Eintrags. Ohne id entsteht ein neuer.
      ref     Zeile einer Aufgabe {path, line, raw}, wenn die Nummer nicht bekannt ist
      set     Vorbelegung {Feld: Wert} für einen neuen Eintrag
      title   Überschrift für einen neuen Eintrag
      done    (r, data) => …, statt dessen, was die Seite nach dem Speichern tut
   personWin(o)      Person. o:
      v, name vorhandene Karte oder ihr Name. Ist der Name unbekannt, entsteht eine neue Person. fresh: Der Name ist schon geprüft.
      org     vorbelegte Organisation
      project Projekt, an dem die Person beteiligt wird, mit Zugehörigkeit und Rolle
      team    true: Die Beteiligung am Projekt steht fest
      focus   „org“ öffnet eine leere Zeile für eine weitere Organisation, „funktion“ springt in die Funktion
      values  {funktion, organisation, email} eintragen, zum Beispiel aus Gesprochenem
      client  Kunde des Projekts, wird bei der Zugehörigkeit „Kunde“ als Organisation eingesetzt
      send    async body => Antwort, statt selbst zu speichern
      done    r => …, wie oben. closed läuft, wenn das Fenster zugeht
   Die Seite ergänzt in ENTRY, was nur sie weiß. */
"use strict";
const ENTRY = {plain: () => false, tools: () => "", forget: false, saved: () => {}, savedPerson: () => {}, open: null, undone: () => {}};
let EW = {};         // das offene Fenster: typ, o, D (Antwort von /api/v3/entry), v (Person), before, rows
const fieldText = v => Array.isArray(v) ? v.join("; ") : String(v ?? ""), listOf = s => String(s || "").split(";").map(x => x.trim()).filter(Boolean);
const dayText = v => v ? (v.length > 10 ? `${v.slice(8, 10)}.${v.slice(5, 7)}.${v.slice(0, 4)} ${v.slice(11, 16)}` : `${v.slice(8, 10)}.${v.slice(5, 7)}.${v.slice(0, 4)}`) : "";
/* Fields of a task as the window asks for them, everything else comes from kern.FIELDS */
const TASK_FIELDS = [["text", "text", true, ""], ["projekt", "verweis:projekt", false, "Projekt, zu dem die Aufgabe gehört"], ["macht", "verweisliste:person", false, ""], ["bekommt", "verweisliste:person", false, ""], ["betrifft", "verweisliste:person", false, ""], ["frist", "datumzeit", false, ""], ["geplant", "datumzeit", false, ""],
 ["status", "auswahl:offen|in Arbeit|wartet|erledigt|freigegeben|entfallen", true, ""], ["priority", "pick", false, ""], ["spalte", "pick", false, ""], ["strand", "pick", false, ""]];
const PLAIN_FIELDS = {aufgabe: [TASK_FIELDS[0], TASK_FIELDS[5]], projekt: [["kunde", "verweis:organisation", true, ""], ["name", "text", true, ""]], organisation: [["name", "text", true, "z. B. Landkreis Beispiel"]]};
const NEW_PROJECT = [["kunde", "verweis:organisation", true, "Name des Kunden"], ["name", "text", true, "z. B. Datenstrategie"], ["ziel", "text", false, "Woran merkst du, dass das Projekt gelungen ist?"]];
/* These stand behind „Weitere Angaben“, which is open as soon as one of them is filled. A new entry has more of them. */
const MORE_FIELDS = {aufgabe: ["bekommt", "betrifft", "spalte", "strand"], termin: ["weitere_projekte", "mitbringen", "erwarten", "hinweise"], projekt: ["erkennung", "alias"], organisation: ["alias", "tags", "kundenstatus", "wiedervorlage"]};
const MORE_NEW = {organisation: ["adresse", "telefon", "email", "website"]};
const ENTRY_LABEL = {priority: "Priorität", strand: "Strang", spalte: "Spalte im Board", alias: "Auch bekannt als", region: "Bundesland", ziel: "Ziel (freiwillig)"}, ENTRY_HINT = {"organisation.name": "z. B. Landkreis Beispiel", "organisation.kurz": "z. B. LK Beispiel", "organisation.tags": "mit ; getrennt, z. B. vergaberecht; smart-city", "organisation.region": "z. B. Niedersachsen", "organisation.adresse": "Straße, PLZ Ort", "termin.titel": "z. B. Abstimmung Konzept", "termin.ort": "online, vor Ort …"};
const DAY_HINT = {frist: "Bis dahin muss es fertig sein.", geplant: "An diesem Tag willst du daran arbeiten. Danach ordnen „Heute“ und Board."};
const PRIORITY = [["", "Keine Priorität"], ["high", "Hoch"], ["medium", "Mittel"], ["low", "Gering"]], LONG_FIELDS = ["notiz", "adresse", "text", "mitbringen", "erwarten", "hinweise"], WIDE_FIELDS = ["alias", "tags", "erkennung", "weitere_projekte", "titel", "ort", "ziel"], CALENDAR_FIELDS = ["titel", "beginn", "ende", "ort"];
const ENTRY_NEW = {aufgabe: "Neue Aufgabe", termin: "Neuer Termin", projekt: "Neues Projekt", organisation: "Neue Organisation"};
const ENTRY_FOOT = {
 aufgabe: n => n ? "Ohne Projekt kommt die Aufgabe in die heutige Daily Note." : "Macht: wer die Aufgabe erledigt, leer heißt du selbst. Bekommt: wem du sie zugesagt hast. Wechselst du das Projekt, zieht die Zeile mit ihren Unterpunkten in die andere Projektnotiz um. Vorher legt work/place Kopien in den Papierkorb.",
 termin: (n, r) => r && r.aus_kalender ? "Titel, Zeit und Ort kommen aus deinem Kalender und werden dort geändert." : "Der Termin steht im Projekt, im Kalender von work/place und als Datei unter Termine/. In deinen Outlook-Kalender kommt er nicht.",
 projekt: n => n ? "Legt den Projektordner an, mit Hauptnotiz und den Ordnern Artefakte, Gespräche und Dokumente." : "Bei einem neuen Namen behalten der Ordner und die Überschrift der Projektnotiz den bisherigen Namen, damit alte Verweise weiter stimmen. Listen mit ; trennen.",
 organisation: n => n ? "Legt nur die Organisation an. Ansprechpartner und Projekte kommen danach dazu, wenn es sie gibt." : "Bei einem neuen Namen bleibt der bisherige unter „Auch bekannt als“ stehen, damit alte Verweise weiter stimmen. Zurücknehmen: Einstellungen › Datenbank › Protokoll."};

const entryFields = () => { const {typ, D} = EW, isNew = !D.row; return (D.plain ? PLAIN_FIELDS[typ] : typ === "aufgabe" ? TASK_FIELDS : typ === "projekt" && isNew ? NEW_PROJECT : D.fields).filter(([f]) => !["id", "notiz_pfad", "kalender_id"].includes(f) && !(isNew && typ === "aufgabe" && ["geplant", "status"].includes(f))) };
const entryOld = f => { const {D, o} = EW; return D.row ? fieldText(D.row[f]) : fieldText((o.set || {})[f]) };
const optHTML = (L, v) => L.map(([k, t, own]) => `<option value="${esc(k)}"${own ? " data-noi18n" : ""}${k === v ? " selected" : ""}>${esc(t)}</option>`).join("");
function entryField([f, kind, req, hint]){ const {typ, D} = EW, row = D.row, isNew = !row, v = entryOld(f), id = "db_" + f, name = ENTRY_LABEL[f] || (D.labels || {})[f] || f, lab = req ? `<span><span>${esc(name)}</span> *</span>` : `<span>${esc(name)}</span>`, ph = esc(ENTRY_HINT[typ + "." + f] || hint || "");
 if(row && row.aus_kalender && CALENDAR_FIELDS.includes(f)) return v ? `<div class="dbfest"${/titel|ort/.test(f) ? ' style="grid-column:span 2"' : ""}><small>${esc(name)}</small><span data-noi18n>${/titel|ort/.test(f) ? esc(v) : dayText(v)}</span></div>` : "";
 if(f === "priority") return `<label>${lab}<select id="${id}">${optHTML(PRIORITY, v)}</select></label>`;
 if(f === "spalte") return `<label>${lab}<select id="${id}">${optHTML(D.spalten.map(x => [x.id, x.name]), v || D.spalten[0].id)}</select></label>`;
 if(f === "strand") return row && row.package ? `<div class="dbfest"><small>Arbeitspaket</small><span data-noi18n>${esc(row.package)}</span></div>` : `<label id="db_strand_row" hidden>${lab}<select id="${id}"></select></label>`;
 if(kind.startsWith("auswahl:")) return `<label>${lab}<select id="${id}">${optHTML((req ? [] : [["", ""]]).concat(kind.slice(8).split("|").map(o => [o, (D.art_labels || {})[o] || o])), v)}</select></label>`;
 if(kind === "datumzeit") return `<label>${lab}<input id="${id}" type="${v.length === 10 || typ === "aufgabe" || f === "wiedervorlage" ? "date" : "datetime-local"}" value="${esc(v.slice(0, 16))}">${typ === "aufgabe" && !D.plain && DAY_HINT[f] && row ? `<small class="mute">${DAY_HINT[f]}</small>` : ""}</label>`;
 if(LONG_FIELDS.includes(f)) return `<label style="grid-column:span 2">${f === "adresse" ? lab : `<span class="micl">${lab} ${micBtn(id)}</span>`}<textarea id="${id}" rows="${f === "notiz" ? 4 : 2}" placeholder="${ph}">${esc(v)}</textarea></label>`;
 const ref = kind.startsWith("verweis") ? kind.split(":")[1] : "", guess = !v && row && row.vermutet ? fieldText(row.vermutet[f]) : "";
 if(kind === "verweisliste:person") return `<div class="lblf" style="grid-column:span 2"><label for="${id}-t">${lab}</label>${pwHTML(id, v, guess ? pwTeile(guess).map(n => ({name: n, grund: "vermutet"})) : [])}</div>`;
 const pick = ref === "organisation" && !D.plain ? ' data-sug="organisation" data-all="1" data-art="kunde"' : ref || f === "region" ? ` list="dbl_${f}"` : "", choices = pick.startsWith(" list") ? `<datalist id="dbl_${f}">${(ref ? D.names[ref] || [] : VS_LAND).map(n => `<option value="${esc(n)}">`).join("")}</datalist>` : "";
 const wide = WIDE_FIELDS.includes(f) || typ === "organisation" && f === "name" || f === "projekt", mic = f === "titel" || f === "name" && isNew ? micBtn(id) : "";
 return `<label${wide ? ' style="grid-column:span 2"' : ""}>${mic ? `<span class="micl">${lab} ${mic}</span>` : lab}<input id="${id}" value="${esc(v)}" placeholder="${ph}"${typ === "projekt" && f === "name" && isNew ? ' maxlength="80"' : ""} autocomplete="off"${pick}>${typ === "projekt" && f === "name" && isNew ? '<small class="mute" id="db_name_max" hidden>Mehr als 80 Zeichen sind nicht möglich.</small>' : ""}${choices}${guess ? `<button type="button" class="act lite hbtn" data-act="entryGuess" data-arg="${f}" data-v="${esc(guess)}" title="Vermutung übernehmen">${ic("check")}Vermutet: ${esc(guess)}</button>` : ""}</label>` }

async function entryWin(typ, o = {}){ if(typ === "person") return personWin({...o, name: o.name === undefined ? o.id : o.name}); let D;
 try { D = await API("/api/v3/entry", {typ, id: o.id || "", ...(o.ref ? {raw: o.ref.raw || "", tid: o.ref.tid || ""} : {})}) } catch(e){ return fail(e) }
 if(D.plain && o.ref) D.row = {text: o.ref.text || "", frist: o.ref.due || ""}; EW = {typ, o, D}; const F = entryFields(), row = D.row, isNew = !row;
 if(F.some(f => /person|organisation/.test(f[1]))) await sugLoad().catch(() => {});
 const hidden = [...(MORE_FIELDS[typ] || []), ...(isNew && MORE_NEW[typ] || [])], more = F.filter(f => hidden.includes(f[0])), first = F.filter(f => !more.includes(f)), full = more.some(([f]) => f !== "spalte" && entryOld(f) || !isNew && row.vermutet && fieldText(row.vermutet[f]));
 const head = isNew ? o.title || ENTRY_NEW[typ] : typ === "aufgabe" ? (row.nr ? "Aufgabe " + row.nr : "Aufgabe ändern") : "", where = row && row.pfad, foot = D.plain ? "" : ENTRY_FOOT[typ](isNew, row);
 dlg(`<h3>${head ? esc(head) : `<span data-noi18n>${esc(row.name || row.titel)}</span> <span>bearbeiten</span>`}</h3>${row && !D.plain ? `<p class="small mute">${typ === "aufgabe" ? where ? `<a class="lnk" role="button" tabindex="0" data-act="entryOpen" data-arg="${esc(where)}" data-noi18n>${esc(where)}</a>` : "Steht in keiner Notiz." : `<span data-noi18n>${esc(row.nr || "")}</span>${row.geaendert ? ` · <span>geändert am ${dayText(row.geaendert)}</span>` : ""}`}</p>` : ""}
  <div class="qform">${first.map(entryField).join("")}</div>${more.length ? `<details class="ewmore"${full ? " open" : ""}><summary>Weitere Angaben</summary><div class="qform">${more.map(entryField).join("")}</div></details>` : ""}
  ${foot ? `<p class="small mute">${foot}</p>` : ""}<div class="bb"><button class="hbtn" data-act="dlgClose">Abbrechen</button><button class="bigbtn" data-act="entrySave">${isNew ? "Anlegen" : "Speichern"}</button></div>`);
 if(typ === "aufgabe" && !D.plain){ const p = $("#db_projekt"); entryStrands(); p.addEventListener("input", entryStrands) }
 if($("#db_name_max")) $("#db_name").addEventListener("input", e => { $("#db_name_max").hidden = e.target.value.length < 80 });
 if(typ === "termin" && isNew){ const b = $("#db_beginn"), e = $("#db_ende"); let byHand = false; e.addEventListener("input", () => { byHand = true }); b.addEventListener("input", () => { const x = new Date(b.value); if(!byHand && !isNaN(x)){ x.setHours(x.getHours() + 1); e.value = localTime(x) } }) }
 const at = $("#db_" + (o.focus || (isNew ? {projekt: entryOld("kunde") ? "name" : "kunde"}[typ] : ""))); if(at) at.focus() }
const localTime = x => { const p = n => String(n).padStart(2, "0"); return `${x.getFullYear()}-${p(x.getMonth() + 1)}-${p(x.getDate())}T${p(x.getHours())}:${p(x.getMinutes())}` };
/* Strands belong to a project, so the choice follows it */
function entryStrands(){ const s = $("#db_strand"), {D} = EW; if(!s) return; const L = (D.strands || {})[$("#db_projekt").value.trim()] || [], v = L.some(x => x[0] === s.value) ? s.value : entryOld("strand"); s.innerHTML = optHTML([["", "Kein Strang"], ...L.map(x => [...x, 1])], v); $("#db_strand_row").hidden = !L.length }

async function entrySave(){ const W = EW, {typ, o, D} = W, row = D.row; if(!await pwFertig($("#dlg"))) return; const data = {}, vorher = {}, neu = $$("#dlg .pw").flatMap(b => pwNeue(pwNamen(b)));
 for(const [f] of entryFields()){ const el = $("#db_" + f); if(!el) continue; const was = f === "spalte" && !(row && row.spalte) ? D.spalten[0].id : f === "strand" && el.options.length < 2 ? "" : entryOld(f); if(!row ? f !== "spalte" || el.value !== was : el.value !== was){ data[f] = el.value; if(row && row[f] !== undefined) vorher[f] = fieldText(row[f]) } }
 for(const [f, k, need] of entryFields()) if(need && k === "text" && $("#db_" + f) && $("#db_" + f).value.trim().length < 2){ $("#db_" + f).focus(); return toast(`Bitte „${ENTRY_LABEL[f] || D.labels[f] || f}“ ausfüllen.`, "err") }
 if(row && !Object.keys(data).length) return dlgCloseNow();
 const client = typ === "projekt" && $("#db_kunde"); if(client && !D.plain && "kunde" in data){ const n = client.value.trim(); if(!n || client.dataset.made !== n && !((SUG.d || {}).orgs || []).some(x => [x.name, x.kurz, ...(x.alias || [])].some(y => y && klNorm(y) === klNorm(n)))){ client.focus(); sugAuf(client); return toast(n ? `„${n}“ steht noch nicht in deinen Organisationen. In der Liste darunter legst du sie mit einem Klick an.` : "Bitte einen Kunden wählen oder neu eintragen.", "err") } }
 dlgLock(1); let r; try { r = await entrySend(W, data, vorher, neu) } catch(e){ dlgLock(0); return fail(e) }
 if(neu.length) SUG.t = 0; if(/organisation/.test(typ)) SUG.t = 0; dlgCloseNow(); undoable(r, typ === "projekt" && !row ? "Projekt angelegt." : typ === "organisation" && r.name ? (r.created === false ? `${r.name} gibt es schon. Leere Felder sind ergänzt.` : row && row.name !== r.name ? `${row.name} heißt jetzt ${r.name}.` : row ? "Gespeichert." : `${r.name} angelegt. Ansprechpartner und Projekte kannst du jetzt ergänzen.`) : {aufgabe: ["Aufgabe geändert.", "Aufgabe angelegt."], termin: ["Termin gespeichert.", "Termin angelegt."]}[typ] ? {aufgabe: ["Aufgabe geändert.", "Aufgabe angelegt."], termin: ["Termin gespeichert.", "Termin angelegt."]}[typ][row ? 0 : 1] : "Gespeichert.", ENTRY.undone);
 return o.done ? o.done(r, data) : ENTRY.saved(typ, r, data, row, o) }
async function entrySend({typ, o, D}, data, vorher, neu){ const row = D.row, act = b => API("/api/v2/wp/act", b);
 if(typ === "aufgabe" && D.plain) return act({op: "task_edit", path: o.ref.path, line: o.ref.line, raw: o.ref.raw, text: "text" in data ? data.text : null, due: "frist" in data ? data.frist : o.ref.due || ""});
 if(typ === "projekt" && !row && D.plain && data.kunde && !D.names.organisation.includes(data.kunde)) data.kunde = (await act({op: "kunde_new", name: data.kunde})).kunde || data.kunde;
 if(typ === "projekt" && !row) return act({op: "project_new", kunde: data.kunde, name: data.name, ziel: data.ziel || ""});
 if(typ === "organisation" && D.plain) return act({op: "kunde_new", name: data.name}).then(r => ({...r, name: r.kunde}));
 if(typ !== "organisation") return API("/api/v3/kern/do", {op: "save", typ, id: row ? row.id : null, data, vorher, neu});
 const {name, alias, ...rest} = data, b = {...rest, name: row ? row.name : name, create: !row}; if(alias !== undefined) b.alias = listOf(alias);
 if(row){ if(name !== undefined) Object.assign(b, {neuer_name: name, alias: b.alias || row.alias || []}); delete vorher.name; Object.assign(b, {vorher: {...vorher, ...(alias !== undefined ? {alias: row.alias || []} : {})}, notiz_alt: row.notiz || ""}) }
 const r = await API("/api/v3/org/save", b); return {...r, name: r.name || r.kunde || name} }

/* ---------- Person: Name, Organisationen mit eigener Funktion, Kontaktdaten, Notiz und auf Wunsch der Platz in einem Projekt ---------- */
const SIDES = [["", "folgt aus der Organisation"], ["own", "Eigene"], ["partner", "Partner"], ["client", "Kunde"]];
const FF = (id, t, wert, ph, breit) => `<label${breit ? ' style="grid-column:span 2"' : ""}>${t}<input id="${id}" value="${esc(wert || "")}" placeholder="${esc(ph || "")}" autocomplete="off"></label>`;
const ktZeile = (o, i) => `<div class="ktor"><input class="o" onmouseenter="this.title=this.value"${i ? "" : ' id="kto"'} data-sug="organisation" value="${esc(o.name || "")}" placeholder="Organisation" aria-label="Organisation" autocomplete="off"><input class="f" onmouseenter="this.title=this.value"${i ? "" : ' id="ktf"'} value="${esc(o.funktion || "")}" placeholder="z. B. Leitung Digitalisierung" aria-label="Funktion"><label class="ktoh"><input type="radio" name="ktoh"${o.haupt ? " checked" : ""}>Hauptorganisation</label><button type="button" class="kux" data-act="ktOrRm">✕ Zuordnung entfernen</button></div>`;
const ktZeilen = () => $$("#ktos .ktor").map(z => ({name: z.querySelector(".o").value.trim(), funktion: z.querySelector(".f").value.trim(), haupt: z.querySelector("[type=radio]").checked}));
async function personWin(o = {}){ let v = o.v || null; const plain = ENTRY.plain();
 if(!v && o.name && !plain && !o.fresh) try { v = await API("/api/v3/person", {name: o.name}) } catch(e){ if(!/nicht gefunden/.test(e.message || "")) return fail(e); toast(o.name + " steht noch nicht in deinen Kontakten. Hier kannst du die Person anlegen.") }
 sugLoad().catch(() => {}); const isNew = !v, os = v && (v.orgs || []).length ? v.orgs.map(x => ({...x})) : [{name: o.org || "", funktion: v ? v.funktion : (o.values || {}).funktion || "", haupt: true}]; EW = {typ: "person", o, v};
 if(plain){ dlg(`<h3>${o.name ? `<span data-noi18n>${esc(o.name)}</span>` : "Neue Person"}</h3><div class="qform">${o.name ? "" : FF("ktn", "Name", "", "Vorname Nachname", 1)}${FF("ktf", "Funktion", (o.values || {}).funktion, "z. B. Leitung Digitalisierung", 1)}</div><div class="bb"><button class="hbtn" data-act="dlgClose">Abbrechen</button><button class="bigbtn" data-act="personSave">Speichern</button></div>`); return }
 dlg(`<h3>${isNew ? "Neue Person" : `<span data-noi18n>${esc(v.name)}</span> <span>bearbeiten</span>`}</h3>${isNew ? "" : ENTRY.tools(v)}<div class="qform"><div class="ktsay" style="grid-column:span 2">${micBtn("ktsay")}<input id="ktsay" autocomplete="off" aria-label="Angaben in einem Satz" placeholder="z. B. „Leitung IT bei Stadt Musterstadt“"></div>
  <label style="grid-column:span 2">Name<input id="ktn" value="${esc(v ? v.name : o.name || "")}" placeholder="Vorname Nachname" autocomplete="off"${isNew ? ' data-sug="person"' : ""}></label>${isNew ? '<div id="pnh" class="pnh" style="grid-column:span 2" aria-live="polite" hidden></div>' : ""}
  <div style="grid-column:span 2"><span class="qlab">Gehört zu <small>(eine Person kann bei mehreren Organisationen und Kunden sein)</small></span><div class="ktok"><span>Organisation</span><span>Funktion dort</span></div><div id="ktos">${os.map(ktZeile).join("")}</div><p class="small mute kthh">Die Hauptorganisation steht in Listen und auf der Karte an erster Stelle.</p><button type="button" class="hbtn" data-act="ktOrAdd" style="margin-top:6px">+ weitere Organisation</button></div>
  ${isNew && o.project ? `<div class="ewpj" style="grid-column:span 2">${o.team ? "" : `<label class="wckl"><input type="checkbox" id="ktp" checked> <span>Am Projekt beteiligt:</span> <b data-noi18n>${esc(o.project)}</b></label>`}<div class="qform" id="ktpj"><label>Zugehörigkeit<select id="ktside">${optHTML(SIDES, o.side || "")}</select></label>${FF("ktrole", "Rolle im Projekt", "", "z. B. Projektleitung")}</div></div>` : ""}
  ${FF("kte", "E-Mail", v ? v.email : "", "")}${FF("ktt", "Telefon", v ? v.telefon : "", "")}
  ${isNew ? "" : FF("kta", "Auch bekannt als", (v.alias || []).join("; "), "mehrere mit ; trennen") + `<label>Status<select id="kts">${klOpt("aktiv", "aktiv", v.status)}${klOpt("ehemalig", "ehemalig (nicht mehr tätig)", v.status)}</select></label>`}
  <label style="grid-column:span 2"><span class="micl">Notiz ${micBtn("ktnn")}</span><textarea id="ktnn" rows="${isNew && o.project ? 2 : 4}" placeholder="Was du dir merken willst">${esc(v ? v.notiz : "")}</textarea></label></div>${isNew ? "" : '<p class="small mute">Bei einem neuen Namen bleibt der bisherige unter „Auch bekannt als“ stehen, damit alte Verweise weiter stimmen. Zurücknehmen: Einstellungen › Datenbank › Protokoll.</p>'}${isNew || !v.id || !ENTRY.forget ? "" : `<p class="small mute">Möchte die Person, dass ihre Daten gelöscht werden? <a href="#" class="lnk" style="white-space:nowrap" data-act="ktForget">Daten endgültig löschen …</a></p>`}
  <div class="bb"><button class="hbtn" data-act="dlgClose">Abbrechen</button><button class="bigbtn" data-act="personSave">${isNew ? "Anlegen" : "Speichern"}</button></div>`);
 FRAME.then = o.closed || null; Object.assign(EW, {before: v ? {email: v.email || "", telefon: v.telefon || "", alias: v.alias || [], status: $("#kts").value} : null, rows: JSON.stringify(ktZeilen())});
 let wait = 0; $("#ktsay").addEventListener("input", e => { clearTimeout(wait); wait = setTimeout(() => ktSprich(e.target.value), 700) });
 if(isNew){ const n = $("#ktn"); ["input", "sugpick"].forEach(t => { n.addEventListener(t, personKnown); $("#ktos").addEventListener(t, personKnown) }); sugLoad().then(personKnown).catch(() => {}) }
 if($("#ktside")) $("#ktside").onchange = e => { const k = $("#kto"); if(e.target.value === "client" && k && !k.value) k.value = o.client || "" };
 if($("#ktp")) $("#ktp").onchange = e => { $("#ktpj").hidden = !e.target.checked };
 Object.entries({funktion: "#ktf", organisation: "#kto", email: "#kte"}).forEach(([k, q]) => { const w = (o.values || {})[k]; if(w){ $(q).value = w; $(q).classList.add("ktneu") } });
 $("#ktn").focus(); if(o.focus === "org") ENTRYACT.ktOrAdd(); else if(o.focus === "funktion") $("#ktf").focus() }
/* A name that is in the contacts already: say so, saving then adds to that contact */
function personKnown(){ const h = $("#pnh"); if(!h) return; const q = klNorm($("#ktn").value.trim()), p = q && pwLeute().find(x => [x.name, ...(x.alias || [])].some(y => klNorm(y) === q)); h.hidden = !p; if(!p) return;
 const has = sugOrgs(p), org = $("#kto") ? $("#kto").value.trim() : "", there = (p.orgs || []).some(x => klNorm(x.name) === klNorm(org));
 h.innerHTML = `${ic("check")}<span><b data-noi18n>${esc(p.name)}</b> steht schon in deinen Kontakten${has ? ": " + esc(has) : ""}. ${!org ? "" : there ? "Die Zuordnung zu " + esc(kShort(org)) + " gibt es schon." : has ? esc(kShort(org)) + " kommt als weitere Organisation dazu, die bisherige bleibt." : esc(kShort(org)) + " wird als Organisation eingetragen."}</span>` }
async function personSave(){ const W = EW, {o, v} = W, isNew = !v, n = $("#ktn"), neu = n ? n.value.trim() : o.name; if(!neu){ n.focus(); return toast("Bitte einen Namen eintragen.") }
 if(ENTRY.plain()){ if(await dlgSave(async () => { try { const b = {name: neu, funktion: $("#ktf").value.trim()}; await (o.send ? o.send(b) : API("/api/v2/wp/act", o.name ? {op: "person_edit", name: o.name, funktion: $("#ktf").value, kunde: o.org || ""} : {op: "person_add", name: neu, funktion: $("#ktf").value, kunde: o.org || "", project: o.project || ""})); return true } catch(e){ fail(e) } })){ toast("Gespeichert."); return ENTRY.savedPerson({name: neu}, neu, {}, o) } return }
 const Z = ktZeilen(), L = Z.filter(x => x.name), h = L.find(x => x.haupt) || L[0]; if(Z.length > 1 && Z.some(x => !x.name && x.funktion)) return toast("Zu einer Funktion fehlt die Organisation.", "err");
 const twice = L.find((x, i) => L.findIndex(y => klNorm(y.name) === klNorm(x.name)) !== i); if(twice) return toast(twice.name + " steht zweimal da. Bitte eine Zuordnung entfernen.", "err");
 const b = {name: isNew ? neu : v.name, create: isNew, organisation: h ? h.name : "", funktion: h ? h.funktion : (Z[0] || {}).funktion || "", weitere: L.filter(x => x !== h).map(x => x.name + ": " + x.funktion), email: $("#kte").value, telefon: $("#ktt").value, notiz: $("#ktnn").value};
 if(!isNew) Object.assign(b, {neuer_name: neu, alias: listOf($("#kta").value), status: $("#kts").value, notiz_alt: v.notiz || "", vorher: W.before}); if(!isNew && JSON.stringify(Z) === W.rows) for(const k of ["organisation", "funktion", "weitere"]) delete b[k];
 if(isNew && o.project && (o.team || $("#ktp").checked)) Object.assign(b, {project: o.project, side: $("#ktside").value, role: $("#ktrole").value.trim()});
 dlgLock(1); let r; try { r = await (o.send ? o.send(b) : API("/api/v3/person/save", b)) } catch(e){ dlgLock(0); return fail(e) } if(!r) return dlgLock(0);
 const name = r.name || neu; SUG.t = 0; dlgCloseNow(); if(!o.send && !o.quiet) toast(!isNew ? (v.name !== name ? v.name + " heißt jetzt " + name + "." : "Gespeichert.") : r.created === false ? (b.organisation || b.project ? name + " zugeordnet." : name + " steht schon in deinen Kontakten.") + ((r.kept || []).length ? " Im Kontakt steht schon etwas anderes, das bleibt: " + r.kept.join(", ") + "." : "") : name + " angelegt.");
 return o.done ? o.done(r) : ENTRY.savedPerson(r, isNew ? "" : v.name, b, o) }
/* Eingesprochenes in die Felder des Kontakts eintragen. Gespeichert wird mit „Speichern“. */
const ktSprich = t => String(t).split(/;\s*/).forEach(ktSatz);
function ktSatz(t){ if(!$("#ktsay") || !t.trim()) return; const n = $("#ktn").value.trim(), W = n ? satzWer(t, [{name: n}]) : []; const vor = W.length ? t.slice(0, W[0].von).trim() : "", weg = W.length && vor.split(/\s+/).length < 3 && !/mail|adresse/i.test(vor) && !/\bpunkt\b|\.\S/i.test(t.slice(W[0].von, W[0].bis)); let s = weg ? t.slice(W[0].bis) : t;      /* nur ein Name am Satzanfang ist die Anrede, in „E-Mail karl punkt …“ gehört er zur Adresse */
 if(!n){ const m = t.match(/^\s*((?:[\p{Lu}][\p{L}-]+\s+){1,3}?[\p{Lu}][\p{L}-]+)(?=\s+(?:ist|arbeitet|bei|gehört)\b|\s*[,.])/u); if(m){ $("#ktn").value = m[1]; s = t.slice(m[0].length) } } const d = satzAngaben(s.replace(/^[\s,.]+/, "")), set = (q, w) => { const e = $(q); if(e && w){ e.value = w; e.classList.add("ktneu") } }; set("#ktf", d.funktion); set("#kto", d.organisation); set("#kte", d.email) }
const ENTRYACT = {
 entrySave, personSave,
 entryOpen: a => ENTRY.open(a),
 entryGuess: (a, el) => { const i = $("#db_" + a); if(i) i.value = el.dataset.v; el.remove() },
 ktOrAdd: () => { const b = $("#ktos"); if(!b) return; b.insertAdjacentHTML("beforeend", ktZeile({haupt: !b.children.length}, b.children.length)); b.lastElementChild.querySelector(".o").focus() },
 ktOrRm: (a, el) => { const z = el.closest(".ktor"), war = z.querySelector("[type=radio]").checked, b = z.parentNode; z.remove(); if(!b.children.length) ENTRYACT.ktOrAdd(); if(war) b.querySelector("[type=radio]").checked = true }
};
