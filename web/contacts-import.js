/* Kontakte aus dem Adressbuch: Datei auswählen, Vorschläge ansehen, Ausgewähltes speichern (contacts_import.py).
   Wird beim ersten Öffnen der Seite „Kontakte importieren“ geladen. Der Server merkt sich nur, was abgelehnt wurde, alles andere steht hier bis zum Speichern. */
"use strict";
const CIM = {st: "intro", d: null, a: {}, out: new Set(), open: {}, q: "", res: null, err: "", how: "", cs: null, addr: "", note: ""};
const CIM_MAX = 60;
const CIM_KIND = {work: "geschäftlich", mobile: "mobil", home: "privat", other: "weitere"};
const CIM_FIELD = {organisation: "Organisation", funktion: "Funktion", email: "E-Mail", telefon: "Telefon", website: "Website", adresse: "Adresse"};
/* Gruppe, Überschrift, Erklärung. Die ersten beiden sind vorausgewählt. */
const CIM_GROUP = [["new", "Neue Personen bei bekannten Organisationen", "Die Organisation steht schon in deinen Kontakten."],
 ["more", "Ergänzungen zu vorhandenen Kontakten", "Hier werden nur leere Felder gefüllt. Was schon eingetragen ist, bleibt."],
 ["change", "Abweichende Angaben", "Im Adressbuch steht etwas anderes als in work/place. Ohne deine Wahl bleibt alles, wie es ist."],
 ["ask", "Vielleicht schon vorhanden", "Ist es derselbe Eintrag, kommt nichts doppelt dazu."],
 ["name", "Name unvollständig oder schon vergeben", "Setze den Haken und sprich oder tippe den vollständigen Namen."],
 ["new_org", "Neue Personen mit neuer Organisation", "Die Organisation wird mit angelegt. Du kannst auch eine vorhandene wählen."],
 ["company", "Neue Organisationen", "Einträge, die im Adressbuch eine Firma sind."],
 ["private", "Personen ohne Organisation", "Hier stehen oft private Kontakte. Deshalb ist nichts ausgewählt. Was du übernimmst, gehört zu deinen Kontakten und wird später auch im Internet geprüft, wenn die tägliche Prüfung eingeschaltet ist."],
 ["no", "Wird nicht mehr vorgeschlagen", "Diese Einträge wolltest du nicht. Setze den Haken, wenn du deine Meinung geändert hast."]];
const cimText = s => `<span data-noi18n>${esc(s)}</span>`;
const cimItem = key => CIM.d.items.find(i => i.key === key);
const cimAns = i => CIM.a[i.key] = CIM.a[i.key] || {on: false, same: "", f: {}, keep: new Set(), org: null, name: null};
const cimGroupOf = i => CIM.out.has(i.key) || i.no && !cimAns(i).back ? "no" : i.group;
const cimDiffs = i => i.diff.filter(d => i.no || !d.no);
/* Ein vorhandener Kontakt wird ergänzt, sonst entsteht ein neuer */
const cimIsOld = i => i.same && (i.group !== "ask" || cimAns(i).same === "yes");
const cimPicked = i => cimDiffs(i).filter(d => cimAns(i).f[d.field]);
const cimNeedsName = i => i.group === "name" || i.group === "ask" && i.free !== i.name;
const cimNameOf = i => { const a = cimAns(i); return a.name === null ? i.free || i.name : a.name };
const cimNameOk = i => { const n = cimNameOf(i).trim(); return !cimNeedsName(i) || !!n && (i.kind !== "person" || n.split(/\s+/).length > 1) };
/* „take“ wird gespeichert, „open“ braucht noch eine Angabe, „“ bleibt liegen */
function cimState(i){ const a = cimAns(i); if(CIM.out.has(i.key)) return "";
 if(cimIsOld(i)) return cimPicked(i).length && (i.group !== "more" || a.on) || i.group === "ask" && i.name !== i.same.name ? "take" : "";
 if(i.group === "ask") return a.same === "no" ? (cimNameOk(i) ? "take" : "open") : "";
 return a.on ? (cimNameOk(i) ? "take" : "open") : "" }
const cimOrg = i => { const a = cimAns(i); return a.org !== null ? a.org : i.org_known || i.org_like[0] || i.org };
const cimList = (i, f) => f === "email" ? i.emails : i.phones;
const cimVal = (i, f) => { const a = cimAns(i), L = cimList(i, f); return a.f[f] !== undefined ? a.f[f] : (L[0] || {}).value || "" };
/* ---------- Zeilen ---------- */
const cimFact = (l, h) => h ? `<span class="vif"><i>${l}:</i> ${h}</span>` : "";
const cimFacts = i => `<span class="vifs">${i.kind === "person" ? cimFact("Organisation", i.org && cimText(i.org)) : ""}${cimFact("Funktion", i.funktion && cimText(i.funktion))}${cimFact("E-Mail", i.emails.map(x => cimText(x.value)).join(", "))}${cimFact("Telefon", i.phones.map(x => `${cimText(x.value)} <span>(${CIM_KIND[x.kind]})</span>`).join(", "))}${i.kind === "organisation" ? cimFact("Website", i.website && cimText(i.website)) + cimFact("Adresse", i.adresse && cimText(i.adresse)) : ""}</span>`;
const cimOpt = (v, h, cur, own) => `<option${own ? " data-noi18n" : ""} value="${esc(v)}" ${v === cur ? "selected" : ""}>${h}</option>`;
/* Auswahl beim Anlegen: welche Organisation, welche Nummer, welche Adresse */
function cimMake(i, n){ const k = esc(i.key), org = cimOrg(i); let h = "";
 if(cimNeedsName(i)) h += `<div class="via">${micBtn("cim_n" + n)}<input id="cim_n${n}" class="win" data-cimname="${k}" value="${esc(cimNameOf(i))}" placeholder="${i.kind === "person" ? "Vorname Nachname" : "Name der Organisation"}" aria-label="Vollständiger Name" autocomplete="off">${cimNameOk(i) ? "" : `<small>Bitte Vor- und Nachnamen angeben.</small>`}</div>`;
 if(i.kind === "person" && !i.org_known){ const rest = CIM.d.orgs.filter(o => !i.org_like.includes(o));
  h += `<div class="via"><label class="small" for="cim_o${n}">Organisation</label><select id="cim_o${n}" class="win" data-act="cimOrg" data-arg="${k}">${cimOpt("", "Ohne Organisation", org)}${i.org ? `<option value="${esc(i.org)}" ${org === i.org ? "selected" : ""}>${cimNew(i.org)}</option>` : ""}${i.org_like.map(o => `<option value="${esc(o)}" ${org === o ? "selected" : ""}>${cimLike(o)}</option>`).join("")}${rest.map(o => cimOpt(o, esc(o), org, 1)).join("")}</select></div>` }
 for(const f of ["email", "telefon"]){ const L = cimList(i, f), v = cimVal(i, f); if(L.length > 1) h += `<div class="via"><label class="small" for="cim_${f}${n}">${CIM_FIELD[f]}</label><select id="cim_${f}${n}" class="win" data-act="cimPick" data-arg="${k}|${f}">${L.map(x => `<option value="${esc(x.value)}" ${x.value === v ? "selected" : ""}>${esc(x.value)} (${t2(CIM_KIND[x.kind])})</option>`).join("")}${cimOpt("", "Nicht übernehmen", v)}</select></div>` }
 return h }
const t2 = s => window.LANG && LANG !== "de" ? t(s) : s;
const cimNew = o => `${t2("Neu anlegen:")} ${esc(o)}`, cimLike = o => `${t2("Vorhanden:")} ${esc(o)}`;
/* Was sich an einem vorhandenen Kontakt ändert: bisherige Angabe und alle neuen als Knöpfe */
function cimDiff(i, d){ const a = cimAns(i), v = a.f[d.field] || "", key = esc(i.key + "|" + d.field), b = (x, h, on) => `<button type="button" class="tpc${on ? " on" : ""}" aria-pressed="${on}" data-act="cimDiff" data-arg="${key}" data-v="${esc(x)}">${h}</button>`;
 return `<div class="via" role="group" aria-label="${CIM_FIELD[d.field]}"><span class="small">${CIM_FIELD[d.field]}</span>${b("", d.old ? `<span>Behalten:</span> ${cimText(d.old)}` : "<span>Leer lassen</span>", !v)}${d.options.map((o, j) => b(o, `${d.field === "organisation" && !d.known ? (j ? "<span>Vorhanden:</span> " : "<span>Neu anlegen:</span> ") : ""}${cimText(o)}${d.kinds ? ` <span>(${CIM_KIND[d.kinds[j]]})</span>` : ""}`, v === o)).join("")}</div>` }
const cimSame = i => i.same ? `<small><span>In work/place:</span> ${cimText(i.same.name + (i.same.text ? " · " + i.same.text : ""))}</small>` : "";
const cimNever = i => `<button type="button" class="hbtn" data-act="cimOut" data-arg="${esc(i.key)}">Nicht mehr vorschlagen</button>`;
function cimRow(i, n){ const a = cimAns(i), g = cimGroupOf(i), k = esc(i.key), name = `<b data-noi18n>${esc(i.name)}</b>`;
 if(g === "change" || g === "ask"){ const yes = a.same === "yes";
  const q = g === "ask" ? `<div class="via">${[["yes", i.kind === "person" ? "Ja, dieselbe Person" : "Ja, dieselbe Organisation"], ["no", "Nein, eigener Eintrag"]].map(([v, h]) => `<button type="button" class="tpc${a.same === v ? " on" : ""}" aria-pressed="${a.same === v}" data-act="cimAsk" data-arg="${k}" data-v="${v}">${h}</button>`).join("")}${a.same ? "" : cimNever(i)}</div>` : "";
  return `<div class="viq" data-cim="${k}"><div>${name}${g === "ask" ? cimFacts(i) : ""}${cimSame(i)}</div>${q}${g === "change" || yes ? cimDiffs(i).map(d => cimDiff(i, d)).join("") : ""}${a.same === "no" ? cimMake(i, n) : ""}${g === "change" && !cimPicked(i).length ? `<div class="via">${cimNever(i)}</div>` : ""}</div>` }
 const on = a.on && !CIM.out.has(i.key), old = cimIsOld(i);
 return `<div class="viq" data-cim="${k}"><label class="tpq vir" style="border:0;padding:0"><input type="checkbox" data-act="cimTake" data-arg="${k}" ${on ? "checked" : ""}><span>${name}${old ? "" : cimFacts(i)}${old ? cimSame(i) : ""}${old && !on ? `<span class="vifs">${cimDiffs(i).map(d => cimFact(CIM_FIELD[d.field], cimText(d.options[0]))).join("")}</span>` : ""}</span></label>${on ? (old ? cimDiffs(i).map(d => cimDiff(i, d)).join("") : cimMake(i, n)) : g === "no" ? "" : `<div class="via">${cimNever(i)}</div>`}</div>` }
/* ---------- Gruppen ---------- */
const cimHay = i => klNorm([i.name, i.org, i.funktion, i.same && i.same.name, ...i.emails.map(x => x.value), ...i.phones.map(x => x.value.replace(/\D/g, ""))].filter(Boolean).join(" "));
function cimGroups(){ const w = klNorm(CIM.q).split(/\s+/).filter(Boolean), G = Object.fromEntries(CIM_GROUP.map(([g]) => [g, []])); CIM.d.items.forEach(i => { if(!w.length || (h => w.every(x => h.includes(x)))(cimHay(i))) G[cimGroupOf(i)].push(i) }); return G }
function cimGroupHTML(id, title, text, L, base){ if(!L.length) return ""; const on = L.filter(i => cimState(i) === "take").length, op = CIM.q ? L.length > 0 : !!CIM.open[id], all = CIM.open[id + "+"], tick = !["change", "ask"].includes(id), left = L.filter(i => !cimState(i) && !cimAns(i).same && !cimAns(i).on).length;
 return `<section class="vis" data-cimg="${id}"><button type="button" class="vih" data-act="cimFold" data-arg="${id}" aria-expanded="${op}"${CIM.q ? " disabled" : ""}><b>${title}</b><span>${on} von ${L.length} ausgewählt</span>${CIM.q ? "" : `<i>${op ? "Einklappen" : "Ansehen"}</i>`}</button>${op ? `<p class="mute small">${text}</p>
  ${id === "no" || (!tick || id === "name") && left < 2 ? "" : `<div class="via">${tick && id !== "name" ? `<button type="button" class="hbtn" data-act="cimAll" data-arg="${id}|1">Alle auswählen</button><button type="button" class="hbtn" data-act="cimAll" data-arg="${id}|">Keine auswählen</button>` : ""}${left > 1 ? `<button type="button" class="hbtn" data-act="cimRest" data-arg="${id}" title="Sie erscheinen beim nächsten Import nicht wieder">Nicht ausgewählte nicht mehr vorschlagen</button>` : ""}</div>`}
  ${L.slice(0, all ? 1e6 : CIM_MAX).map((i, n) => cimRow(i, base + n)).join("")}${L.length > CIM_MAX && !all ? `<button type="button" class="hbtn" data-act="cimMore" data-arg="${id}">Alle ${L.length} zeigen</button>` : ""}` : ""}</section>` }
function cimGroupsHTML(){ const G = cimGroups(); let base = 0; const h = CIM_GROUP.map(([id, t, x]) => { const r = cimGroupHTML(id, t, x, G[id], base); base += G[id].length; return r }).join(""); return h || `<div class="empty">Kein Eintrag passt zur Suche.</div>` }
function cimFoot(){ const L = CIM.d.items, n = L.filter(i => cimState(i) === "take").length, open = L.filter(i => cimState(i) === "open").length, no = cimNo().length;
 return `${open ? `<p class="mute small">${open === 1 ? "Bei 1 ausgewählten Eintrag fehlt noch der vollständige Name. Er bleibt liegen." : `Bei ${open} ausgewählten Einträgen fehlt noch der vollständige Name. Sie bleiben liegen.`}</p>` : ""}<div class="via"><button type="button" class="bigbtn" data-act="cimGo" ${n || no ? "" : "disabled"}>${n ? (n === 1 ? "1 Kontakt übernehmen" : `${n} Kontakte übernehmen`) : no ? "Auswahl merken" : "Noch nichts ausgewählt"}</button><button type="button" class="hbtn" data-act="cimNew">${CIM.cloud ? "Zurück" : "Andere Datei"}</button></div>` }
/* ---------- Seiten ---------- */
const CIM_HOW = [["icloud", "iPhone mit iCloud", ["Öffne iCloud.com im Browser, melde dich an und gehe zu „Kontakte“.", "Wähle im Menü „Alle Kontakte auswählen“ und danach „vCard exportieren“.", "Die Datei mit der Endung .vcf liegt danach im Ordner „Downloads“."], "Stehen deine iPhone-Kontakte bei einem anderen Anbieter oder auf einem eigenen Server, exportierst du sie dort als vCard (.vcf)."],
 ["outlook", "Neues Outlook", ["Öffne in Outlook links „Personen“.", "Klicke auf „Kontakte exportieren“ und dann auf „Exportieren“.", "Die Datei mit der Endung .csv liegt danach im Ordner „Downloads“."], ""],
 ["classic", "Klassisches Outlook", ["Gehe zu Datei › Öffnen und Exportieren › Importieren/Exportieren.", "Wähle „In Datei exportieren“ und dann „Durch Trennzeichen getrennte Werte“.", "Wähle den Ordner „Kontakte“ und speichere die Datei."], ""]];
const cimBack = `<div class="via" style="margin-top:0"><button type="button" class="hbtn" data-act="subTab" data-arg="kontakte|p">${ic("undo")}Zurück zu den Personen</button></div>`;
/* Adressbuch einer Nextcloud: einmal im Browser anmelden, danach liest work/place von selbst. Auch hier entstehen nur Vorschläge. */
const CIM_CLOUD = ["Öffne auf dem iPhone in den Einstellungen die App „Kontakte“ und füge einen Account hinzu: Andere › CardDAV-Account. Die Menüs heißen je nach iOS-Version etwas anders.", "Trage als Server deine Nextcloud ein, dazu deinen Benutzernamen und ein App-Passwort. Das App-Passwort erstellst du in der Nextcloud unter Einstellungen › Sicherheit.", "Wähle an derselben Stelle die Nextcloud als Standardaccount. Neue Kontakte landen dann dort.", "Kontakte, die schon in iCloud stehen, ziehen nicht von selbst um. Exportiere sie dort einmal als vCard und lies die Datei in der Nextcloud unter „Kontakte“ ein."];
const cimWhen = s => s ? (s.slice(0, 10) === TODAY ? `heute um ${s.slice(11, 16)}` : `am ${s.slice(8, 10)}.${s.slice(5, 7)}. um ${s.slice(11, 16)}`) : "";
function cimCloud(){ const C = CIM.cs, a = (h, act, big) => `<button type="button" class="${big ? "bigbtn" : "hbtn"}" data-act="${act}">${h}</button>`; if(!C) return `<div id="cimc"></div>`;
 const err = C.login_error || C.error, n = C.n + C.private;
 const body = C.login ? `<p role="status">Bestätige die Anmeldung im Browser. work/place wartet darauf und liest danach dein Adressbuch.</p><div class="via"><button type="button" class="bigbtn" data-act="ext" data-arg="${esc(C.login)}">Anmeldung noch einmal öffnen</button>${a("Abbrechen", "cimCancel")}</div>`
 : C.on ? `<p><span>Verbunden mit</span> ${cimText(C.server.replace(/^https?:\/\//, "") + " · " + C.user)}. ${C.at ? `<span>Zuletzt gelesen ${cimWhen(C.at)}.</span>` : C.error ? "" : `<span role="status">work/place liest gerade dein Adressbuch.</span>`}</p>
  ${C.at ? `<p>${n ? `<b>${C.n === 1 ? "1 Vorschlag" : `${C.n} Vorschläge`}</b>${C.private ? ` <span>und ${C.private === 1 ? "1 Person" : `${C.private} Personen`} ohne Organisation</span>` : ""}` : "<span>Zurzeit gibt es nichts Neues.</span>"}</p>` : ""}
  <div class="via">${C.denied ? a("Neu verbinden", "cimAgain", 1) : n ? a("Vorschläge ansehen", "cimLook", 1) : ""}${C.denied ? "" : a("Jetzt abgleichen", "cimNow")}${a("Trennen", "cimCut")}</div>`
 : `<p>work/place liest dein Adressbuch dort stündlich und schlägt vor, was neu ist oder sich geändert hat. Gespeichert wird nur, was du auswählst.</p><div class="tpsay"><input id="cimaddr" class="win" value="${esc(CIM.addr)}" placeholder="cloud.example.org" aria-label="Adresse deiner Nextcloud" autocomplete="off" spellcheck="false" inputmode="url">${a("Verbinden", "cimLink", 1)}</div><p class="mute small">Dein Browser öffnet sich, dort meldest du dich an und bestätigst den Zugriff. Dein Passwort gibst du nie in work/place ein.</p>`;
 return `<section id="cimc" class="vis" style="padding:12px 14px"><h3 style="margin-top:0">Automatisch aus deiner Nextcloud</h3>${err ? `<div class="werr" role="alert">${esc(err)}</div>` : ""}${CIM.note ? `<div class="wok" role="status">${esc(CIM.note)}</div>` : ""}${body}
 <details class="vin"><summary>iPhone mit der Nextcloud verbinden</summary><ol>${CIM_CLOUD.map(s => `<li>${s}</li>`).join("")}</ol></details></section>` }
let cimTimer = 0;
async function cimSync(body, quiet){ try { CIM.cs = await API("/api/v3/contacts/sync", body); if(!quiet) CIM.err = "" } catch(e){ if(quiet) return; CIM.err = e.message }
 if(CIM.st === "intro" && PAGE === "kimport") cimCloudPaint(!quiet); cimWait() }
/* Solange die Anmeldung oder das erste Lesen läuft, alle zwei Sekunden nachsehen */
function cimWait(){ clearTimeout(cimTimer); const C = CIM.cs; if(C && PAGE === "kimport" && CIM.st === "intro" && (C.login || C.on && !C.at && !C.error)) cimTimer = setTimeout(() => cimSync({op: "status"}, 1), 2000) }
function cimCloudPaint(all){ const b = $("#cimc"), h = cimCloud(); if(all || !b) return cimPaint(); if(b.dataset.h !== h){ const open = !!b.querySelector("details[open]"), typing = document.activeElement && document.activeElement.id === "cimaddr"; if(typing) return; b.outerHTML = h; const x = $("#cimc"); x.dataset.h = h; if(open) x.querySelector("details").open = true } }
const cimIntro = () => `${cimBack}${cimCloud()}<h3>Aus einer Datei</h3><label class="drop" data-cimdrop><div>${ic("upload")}<div><b>Datei auswählen oder hierher ziehen</b><span>vCard (.vcf) vom iPhone oder CSV aus Outlook</span></div></div><span class="bigbtn" aria-hidden="true">Datei auswählen</span><input id="cimfile" type="file" multiple accept=".vcf,.vcard,.csv,.txt,text/vcard,text/x-vcard,text/csv" style="position:absolute;width:1px;height:1px;opacity:0" aria-label="Datei mit Kontakten auswählen"></label>
 <h3>So bekommst du die Datei</h3><div class="tpcs">${CIM_HOW.map(([id, t]) => `<button type="button" class="tpc${CIM.how === id ? " on" : ""}" aria-pressed="${CIM.how === id}" data-act="cimHow" data-arg="${id}">${t}</button>`).join("")}</div>
 ${CIM_HOW.filter(x => x[0] === CIM.how).map(([, , L, x]) => `<ol>${L.map(s => `<li>${s}</li>`).join("")}</ol>${x ? `<p class="mute small">${x}</p>` : ""}`).join("")}
 <h3>Was dabei passiert</h3><ul><li>Beim Lesen wird nichts gespeichert. Die Datei bleibt auf deinem Rechner.</li><li>work/place vergleicht jeden Eintrag mit deinen Kontakten und zeigt nur Neues und Abweichendes.</li><li>Personen ohne Organisation sind nie vorausgewählt, weil im Adressbuch auch private Kontakte stehen.</li><li>Je Kontakt speichert work/place eine E-Mail-Adresse und eine Telefonnummer, geschäftliche zuerst. Bei mehreren wählst du aus.</li><li>Privatanschrift, Geburtstag, Notizen und Fotos übernimmt work/place nicht.</li><li>Den ganzen Import kannst du danach mit einem Klick zurücknehmen.</li></ul>`;
const cimReview = () => { const D = CIM.d, N = D.items.length;
 return `${cimBack}<p>${cimText(D.file)}: <span>${D.total === 1 ? "1 Kontakt gelesen." : `${D.total} Kontakte gelesen.`}</span> <span>${!D.same ? "" : D.same === 1 ? "1 ist schon vorhanden und unverändert." : `${D.same} sind schon vorhanden und unverändert.`}</span></p>
 ${N ? `<div class="tpsay">${micBtn("cimq")}<input id="cimq" class="win" value="${esc(CIM.q)}" placeholder="Name, Organisation oder Nummer suchen" aria-label="In den Vorschlägen suchen" autocomplete="off"></div><div id="cimg">${cimGroupsHTML()}</div><div class="vigo tpbar" id="cimf" style="bottom:-28px;margin-bottom:-12px">${cimFoot()}</div>`
 : `<div class="wok">${ic("check")} <span>${CIM.cloud ? "Alles aus deiner Nextcloud steht schon in deinen Kontakten." : "Alles aus dieser Datei steht schon in deinen Kontakten."}</span></div><div class="via"><button type="button" class="hbtn" data-act="cimNew">${CIM.cloud ? "Zurück" : "Andere Datei"}</button></div>` }` };
const cimNames = L => L.slice(0, 200).map(n => `<a class="lnk" data-act="${CIM.res.orgSet.has(n) ? "ktOrg" : "ktPerson"}" data-arg="${esc(n)}" data-noi18n>${esc(n)}</a>`).join(", ");
const cimDone = () => { const r = CIM.res;
 return `${r.back ? `<div class="wok" role="status">${ic("check")} <span>Der Import ist zurückgenommen.</span></div>${r.stay ? `<p class="small">${r.stay === 1 ? "1 Eintrag wurde seitdem geändert und bleibt deshalb stehen." : `${r.stay} Einträge wurden seitdem geändert und bleiben deshalb stehen.`}</p>` : ""}`
 : `<div class="wok" role="status">${ic("check")} <span>${r.new.length === 1 ? "1 Kontakt neu angelegt" : `${r.new.length} Kontakte neu angelegt`}</span>, <span>${r.more.length} ergänzt</span>.</div>
  ${[["Neu", r.new], ["Ergänzt", r.more], ["Neue Organisationen dazu", r.orgs]].filter(x => x[1].length).map(([t, L]) => `<p class="small"><b>${t}</b><br>${cimNames(L)}</p>`).join("")}
  ${r.left.length ? `<details class="vin" open><summary>${r.left.length === 1 ? "1 Eintrag wurde nicht übernommen" : `${r.left.length} Einträge wurden nicht übernommen`}</summary>${r.left.slice(0, 100).map(x => `<p class="small"><b data-noi18n>${esc(x.name)}</b> <span>${esc(x.text)}</span></p>`).join("")}</details>` : ""}`}
 <div class="via"><button type="button" class="bigbtn" data-act="subTab" data-arg="kontakte|p">Zu den Personen</button><button type="button" class="hbtn" data-act="cimNew">${CIM.cloud ? "Zurück zum Abgleich" : "Weitere Datei"}</button>${r.back || !r.log.length ? "" : `<button type="button" class="hbtn" data-act="cimUndo">${ic("undo")}Import zurücknehmen</button>`}</div>` };
/* Neu zeichnen, ohne Schreibmarke und Tastaturfokus zu verlieren */
function cimPaint(part){ const V = $("#v-kimport"); if(!V) return; const a = document.activeElement, had = a && V.contains(a), at = had && (a.id ? "#" + CSS.escape(a.id) : a.dataset.act ? `[data-act="${a.dataset.act}"][data-arg="${CSS.escape(a.dataset.arg || "")}"]${a.dataset.v !== undefined ? `[data-v="${CSS.escape(a.dataset.v)}"]` : ""}` : ""), cur = had && a.type === "text" ? [a.selectionStart, a.selectionEnd] : null;
 if(part && $("#cimg")){ $("#cimg").innerHTML = cimGroupsHTML(); $("#cimf").innerHTML = cimFoot() }
 else V.innerHTML = `<div class="vi">${CIM.err ? `<div class="werr" role="alert">${esc(CIM.err)}</div>` : ""}${CIM.st === "busy" ? `<div class="wok" role="status">${CIM.d ? "work/place speichert die ausgewählten Kontakte." : CIM.cloud ? "work/place vergleicht dein Adressbuch mit deinen Kontakten." : "work/place liest die Datei und vergleicht sie mit deinen Kontakten."}</div>` : CIM.st === "review" ? cimReview() : CIM.st === "done" ? cimDone() : cimIntro()}</div>`;
 const e = at && V.querySelector(at); if(e && e !== document.activeElement){ e.focus({preventScroll: true}); if(cur) try { e.setSelectionRange(cur[0], cur[1]) } catch(_){} } }
/* ---------- Bedienung ---------- */
/* Fotos bleiben hier: Sie machen den größten Teil einer vCard aus und werden nicht gebraucht */
const cimSlim = s => s.replace(/^(?:[\w-]+\.)?(?:PHOTO|LOGO|SOUND|KEY)[;:][^\n]*\n(?:[ \t][^\n]*\n)*/gmi, "");
const cimBin = f => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = () => no(Error("Die Datei lässt sich nicht lesen. Bitte noch einmal auswählen.")); r.readAsBinaryString(f) });
const cimBusy = cloud => { Object.assign(CIM, {st: "busy", cloud, d: null, err: "", note: "", res: null, a: {}, out: new Set(), open: {}, q: ""}); cimPaint() };
const cimShow = d => { CIM.d = d; CIM.st = "review"; d.items.forEach(i => { if(!i.no && i.group === "new") cimAns(i).on = true; if(!i.no && i.group === "more") cimTick(i, true) }) };
async function cimRead(files){ const L = [...files]; if(!L.length || CIM.st === "busy") return; cimBusy(false);
 try { const T = []; for(const f of L) T.push(await cimBin(f)); const card = T.map(s => /^\s*(?:\xef\xbb\xbf)?BEGIN:VCARD/i.test(s)); if(L.length > 1 && !card.every(Boolean)) throw Error("Mehrere Dateien auf einmal gehen nur bei vCard (.vcf). Bitte CSV-Dateien einzeln auswählen.");
  const all = card.every(Boolean) ? T.map(s => cimSlim(s.replace(/^\xef\xbb\xbf/, "").replace(/\r\n?/g, "\n") + "\n")).join("\n") : T[0];
  cimShow(await API("/api/v3/contacts/read", {name: L.length > 1 ? L.length + " " + t2("Dateien") : L[0].name, data: btoa(all)})) }
 catch(e){ CIM.st = "intro"; CIM.err = e.message } cimPaint() }
/* Haken setzen: bei vorhandenen Kontakten werden alle leeren Felder gefüllt */
function cimTick(i, on){ const a = cimAns(i); a.on = on; if(on) CIM.out.delete(i.key); if(cimIsOld(i)) cimDiffs(i).forEach(d => { if(on && !d.old && a.f[d.field] === undefined) a.f[d.field] = d.options[0]; if(!on) delete a.f[d.field] }) }
/* Was beim nächsten Import nicht wieder erscheinen soll */
const cimNo = () => CIM.d.items.flatMap(i => { const a = cimAns(i); if(i.no && !CIM.out.has(i.key)) return []; if(CIM.out.has(i.key)) return i.same && i.group !== "ask" ? cimDiffs(i).map(d => d.key) : [i.key]; if(i.group === "ask" && a.same === "yes" && cimState(i) !== "take") return [i.key]; return cimDiffs(i).filter(d => a.keep.has(d.field)).map(d => d.key) });
function cimTake(){ const T = {}; CIM.d.items.filter(i => cimState(i) === "take").forEach(i => { const a = cimAns(i), f = {};
  if(cimIsOld(i)){ const old = {}; cimPicked(i).forEach(d => { f[d.field] = a.f[d.field]; old[d.field] = d.old }); T[i.key] = {same: "yes", fields: f, old}; return }
  for(const x of ["email", "telefon"]) if(cimVal(i, x)) f[x] = cimVal(i, x); for(const x of i.kind === "person" ? ["funktion"] : ["website", "adresse"]) if(i[x]) f[x] = i[x];
  T[i.key] = {same: "no", fields: f}; if(i.kind === "person") T[i.key].organisation = cimOrg(i); if(cimNeedsName(i)) T[i.key].name = cimNameOf(i).trim() }); return T }
Object.assign(ACT, {
 cimHow: id => { CIM.how = CIM.how === id ? "" : id; cimPaint() },
 cimNew: () => { Object.assign(CIM, {st: "intro", d: null, res: null, err: "", note: ""}); cimPaint(); cimSync({op: "status"}, 1) },
 cimLink: () => { CIM.note = ""; if(!CIM.addr.trim()){ CIM.err = "Bitte die Adresse deiner Nextcloud angeben."; return cimPaint() } return cimSync({op: "connect", address: CIM.addr}) },
 cimAgain: () => { CIM.note = ""; return cimSync({op: "connect", address: CIM.cs.server}) },
 cimCancel: () => cimSync({op: "cancel"}),
 cimNow: async (a, el) => { if(el) el.disabled = true; CIM.note = ""; await cimSync({op: "now"}) },
 cimLook: async () => { if(CIM.st === "busy") return; cimBusy(true); try { cimShow(await API("/api/v3/contacts/sync", {op: "open"})) } catch(e){ CIM.st = "intro"; CIM.err = e.message } cimPaint() },
 cimCut: () => dlg(`<h3>Nextcloud trennen?</h3><p>work/place liest dein Adressbuch dann nicht mehr. Kontakte, die du übernommen hast, bleiben. Das App-Passwort wird in der Nextcloud und auf diesem Rechner gelöscht.</p><div class="bb"><button class="hbtn" data-act="dlgClose">Abbrechen</button><button class="bigbtn" data-act="cimCutGo">Trennen</button></div>`),
 cimCutGo: async () => { dlgClose(); await cimSync({op: "disconnect"}); if(CIM.cs && !CIM.cs.on){ CIM.note = CIM.cs.revoked ? "Die Verbindung ist getrennt." : "Die Verbindung ist getrennt. Lösche das App-Passwort „work/place“ bitte selbst in der Nextcloud unter Einstellungen › Sicherheit."; cimPaint() } },
 cimFold: id => { CIM.open[id] = !CIM.open[id]; cimPaint(1) },
 cimMore: id => { CIM.open[id + "+"] = true; cimPaint(1) },
 cimTake: (k, el) => { const i = cimItem(k); if(["change", "ask"].includes(i.group)){ CIM.out.delete(k); cimAns(i).back = true; CIM.open[i.group] = true } else cimTick(i, el.checked); cimPaint(1) },
 cimAll: a => { const [id, on] = a.split("|"); cimGroups()[id].forEach(i => cimTick(i, !!on)); cimPaint(1) },
 cimOut: k => { CIM.out.add(k); cimPaint(1); undoToast("Der Eintrag wird nicht mehr vorgeschlagen.", async () => { CIM.out.delete(k); cimPaint(1) }) },
 cimRest: id => { const L = cimGroups()[id].filter(i => !cimState(i) && !cimAns(i).same && !cimAns(i).on).map(i => i.key); L.forEach(k => CIM.out.add(k)); cimPaint(1); undoToast(`${L.length} Einträge werden nicht mehr vorgeschlagen.`, async () => { L.forEach(k => CIM.out.delete(k)); cimPaint(1) }) },
 cimAsk: (k, el) => { const a = cimAns(cimItem(k)); a.same = a.same === el.dataset.v ? "" : el.dataset.v; a.f = {}; a.keep = new Set(); if(a.same === "yes") cimDiffs(cimItem(k)).forEach(d => { if(!d.old) a.f[d.field] = d.options[0] }); cimPaint(1) },
 cimDiff: (x, el) => { const [k, f] = x.split("|"), a = cimAns(cimItem(k)); a.f[f] = el.dataset.v; if(el.dataset.v) a.keep.delete(f); else a.keep.add(f); cimPaint(1) },
 cimPick: (x, el) => { const [k, f] = x.split("|"); cimAns(cimItem(k)).f[f] = el.value; cimPaint(1) },
 cimOrg: (k, el) => { cimAns(cimItem(k)).org = el.value; cimPaint(1) },
 cimGo: async () => { const take = cimTake(), no = cimNo(); CIM.st = "busy"; CIM.err = ""; cimPaint();
  try { const r = await API("/api/v3/contacts/apply", {token: CIM.d.token, take, no}), orgs = new Set([...CIM.d.orgs, ...r.orgs, ...CIM.d.items.filter(i => i.kind === "organisation").map(i => i.name)]); CIM.res = Object.assign(r, {orgSet: orgs}); CIM.st = "done"; CIM.d = null; cimFresh() } catch(e){ CIM.st = "review"; CIM.err = e.message } cimPaint() },
 cimUndo: async () => { try { const r = await API("/api/v3/contacts/undo", {log: CIM.res.log}); CIM.res.back = true; CIM.res.stay = r.left; cimFresh() } catch(e){ fail(e) } cimPaint() }
});
function cimFresh(){ KT.d = null; KT.v = null; KT.ov = null; KT.t = 0; SUG.t = 0; DB.st = null; load(true) }
document.addEventListener("keydown", e => { if(e.key === "Enter" && e.target.id === "cimaddr"){ e.preventDefault(); ACT.cimLink() } });
document.addEventListener("input", e => { const x = e.target; if(x.id === "cimaddr") CIM.addr = x.value; else if(x.id === "cimq"){ CIM.q = x.value; cimPaint(1) } else if(x.dataset && x.dataset.cimname) cimAns(cimItem(x.dataset.cimname)).name = x.value });
document.addEventListener("change", e => { const x = e.target; if(x.id === "cimfile"){ cimRead(x.files); return } if(x.dataset && x.dataset.cimname) setTimeout(() => { if(CIM.st === "review") cimPaint(1) }, 150) });      /* erst nach dem Klick, der das Feld verlassen hat */
/* Dateien auf dieser Seite gehören hierher und nicht in die Inbox */
const cimHere = e => PAGE === "kimport" && CIM.st !== "busy" && [...(e.dataTransfer || {}).types || []].includes("Files");
window.addEventListener("dragover", e => { if(cimHere(e)) document.body.classList.add("dragto") });
window.addEventListener("drop", e => { if(!cimHere(e)) return; e.preventDefault(); e.stopImmediatePropagation(); dragN = 0; document.body.classList.remove("dragging", "dragto"); cimRead(e.dataTransfer.files) }, true);
window.CIM = CIM; window.cimSync = cimSync;
