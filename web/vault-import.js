/* Import-Assistent: vorhandene Notizen einmal lesen, Vorschläge ansehen, bestätigte in die Datenbank übernehmen (vault_import.py).
   Gemeinsam genutzt vom Einrichtungsassistenten (Schritt „Vorhandene Notizen“) und von Einstellungen › Datenbank › Übernahme.
   Wird erst bei Bedarf geladen. Der Server merkt sich nur, was abgelehnt wurde, alles andere steht hier bis zur Übernahme. */
"use strict";
const VI = {st: "intro", d: null, take: new Set(), out: new Set(), ans: {}, open: {}, res: null, err: "", redraw: () => {}, wizard: false};
const VI_KIND = [["organisation", "Organisationen"], ["projekt", "Projekte"], ["person", "Personen"]];
const VI_ASK = [["client", "Projekte ohne eindeutigen Kunden", "Wähle, für wen das Projekt läuft. Arbeit ohne Auftraggeber kommt zu deiner eigenen Organisation."],
 ["status", "Projekte ohne lesbaren Status", "Der Status steuert, wo ein Projekt erscheint. Du kannst ihn später jederzeit ändern."],
 ["same", "Vielleicht zweimal derselbe Eintrag", "Ist es derselbe, wird der Name als weitere Schreibweise ergänzt."],
 ["name", "Name fehlt oder ist schon vergeben", "Sprich oder tippe den vollständigen Namen. Ohne Namen bleibt der Eintrag offen."]];
const VI_FIELD = {organisation: "Organisation", funktion: "Funktion", email: "E-Mail", telefon: "Telefon", kunde: "Kunde", phase: "Status", art: "Beziehung", kurz: "Kürzel", region: "Region", ort: "Ort", adresse: "Adresse", website: "Website"};
const VI_ART = {kunde: "Kunde", interessent: "Interessent", partner: "Partner", netzwerk: "Netzwerk", kontakt: "Kontakt", intern: "Eigene Organisation"};
const VI_MAX = 60;
function viUse(wizard, redraw){ VI.wizard = wizard; VI.redraw = redraw }
function viReset(){ Object.assign(VI, {st: "intro", d: null, res: null, err: "", ans: {}, open: {}}); VI.take = new Set(); VI.out = new Set() }
const viItem = key => VI.d.items.find(i => i.key === key);
const viOpenAsk = i => i.ask.filter(a => !String((VI.ans[i.key] || {})[a.what] || "").trim());
const viState = i => VI.out.has(i.key) ? "out" : i.no && !VI.take.has(i.key) ? "no" : i.ask.length ? (viOpenAsk(i).length ? "ask" : "take") : VI.take.has(i.key) ? "take" : i.sure ? "out" : "check";
const viTaken = () => VI.d.items.filter(i => viState(i) === "take");
const viName = s => `<span data-noi18n>${esc(s)}</span>`;
const viSrc = i => `<small><span>Quelle:</span> ${viName(i.sources.slice(0, 2).join(" · "))}${i.sources.length > 2 ? ` <span>und ${i.sources.length - 2} weitere</span>` : ""}</small>`;
const viFacts = i => Object.entries(i.fields).filter(([f, v]) => v && VI_FIELD[f]).map(([f, v]) => `<span class="vif"><i>${VI_FIELD[f]}:</i> ${f === "art" ? `<span>${VI_ART[v] || esc(v)}</span>` : f === "phase" ? `<span>${esc(v)}</span>` : viName(v)}</span>`).join("");
/* Zeile mit Haken: Haken weg heißt „nicht übernehmen“, und dieselbe Frage kommt nicht wieder */
function viRow(i){ const on = viState(i) === "take" || VI.take.has(i.key); return `<label class="tpq vir"><input type="checkbox" data-act="viTake" data-arg="${esc(i.key)}" ${on ? "checked" : ""}><span><b data-noi18n>${esc(i.name)}</b>${i.why ? ` <em>${esc(i.why)}</em>` : ""}<span class="vifs">${viFacts(i)}</span>${viSrc(i)}</span></label>` }
function viAskRow(i, a, n){ const v = (VI.ans[i.key] || {})[a.what] || "", key = esc(i.key + "|" + a.what); let q = "";
 if(a.what === "client"){ const L = [...new Set([...a.options, ...VI.d.orgs])]; q = `<select class="win" data-act="viAns" data-arg="${key}" aria-label="Kunde"><option value="">Bitte wählen …</option><option value="@own" ${v === "@own" ? "selected" : ""}>Eigene Arbeit, kein Kunde</option>${L.map(o => `<option data-noi18n value="${esc(o)}" ${v === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>` }
 if(a.what === "status") q = `<select class="win" data-act="viAns" data-arg="${key}" aria-label="Status"><option value="">Bitte wählen …</option>${a.options.map(o => `<option value="${esc(o)}" ${v === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
 if(a.what === "same") q = [[a.options[0], "Ja, derselbe"], ["new", "Nein, eigener Eintrag"]].map(([o, t]) => `<button type="button" class="tpc${v === o ? " on" : ""}" aria-pressed="${v === o}" data-act="viPick" data-arg="${key}" data-v="${esc(o)}">${t}</button>`).join("");
 if(a.what === "name") q = `${micBtn("vi_n" + n)}<input id="vi_n${n}" class="win" data-vikey="${key}" value="${esc(v)}" placeholder="Vorname Nachname oder Firma" aria-label="Vollständiger Name" autocomplete="off">`;
 return `<div class="viq"><div><b data-noi18n>${esc(i.name)}</b><span class="mute">${esc(a.text)}</span>${viSrc(i)}</div><div class="via">${q}<button type="button" class="hbtn" data-act="viOut" data-arg="${esc(i.key)}">Weglassen</button></div></div>` }
function viAsks(){ const L = VI.d.items.filter(i => viState(i) !== "out" && viState(i) !== "no"); let n = 0;
 const parts = VI_ASK.map(([what, title, text]) => { const G = L.filter(i => i.ask.some(a => a.what === what)); if(!G.length) return ""; const all = VI.open["ask-" + what], left = G.filter(i => viOpenAsk(i).some(a => a.what === what)).length;
  const bulk = G.length > 1 && left && (what === "client" || what === "status") ? `<div class="via"><label class="small" for="vi_b_${what}">Für alle offenen</label><select id="vi_b_${what}" class="win" data-act="viBulk" data-arg="${what}"><option value="">Bitte wählen …</option>${what === "client" ? `<option value="@own">Eigene Arbeit, kein Kunde</option>${VI.d.orgs.map(o => `<option data-noi18n value="${esc(o)}">${esc(o)}</option>`).join("")}` : VI.d.states.map(o => `<option value="${esc(o)}">${esc(o)}</option>`).join("")}</select></div>` : "";
  return `<section class="vis" data-vis="${what}"><h3>${title} <small>${G.length}</small></h3><p class="mute small">${text}</p>${bulk}${(all ? G : G.slice(0, VI_MAX)).map(i => viAskRow(i, i.ask.find(a => a.what === what), n++)).join("")}${G.length > VI_MAX && !all ? `<button type="button" class="hbtn" data-act="viMore" data-arg="ask-${what}">Alle ${G.length} zeigen</button>` : ""}</section>` }).join("");
 const C = L.filter(i => !i.ask.length && !i.sure && !i.no);
 return parts + (C.length ? `<section class="vis" data-vis="check"><h3>Bitte prüfen <small>${C.length}</small></h3><p class="mute small">Hier ist nicht sicher, dass die Notiz eine Person oder Organisation beschreibt. Setze den Haken, wenn es stimmt.</p>${C.slice(0, VI.open.check ? 1e6 : VI_MAX).map(viRow).join("")}${C.length > VI_MAX && !VI.open.check ? `<button type="button" class="hbtn" data-act="viMore" data-arg="check">Alle ${C.length} zeigen</button>` : ""}</section>` : "") }
function viGroup(id, title, L, text){ if(!L.length) return ""; const on = L.filter(i => viState(i) === "take").length, op = !!VI.open[id];
 return `<section class="vis" data-vis="${id}"><button type="button" class="vih" data-act="viFold" data-arg="${id}" aria-expanded="${op}"><b>${title}</b><span>${on} von ${L.length} ausgewählt</span><i>${op ? "Einklappen" : "Ansehen"}</i></button>${op ? `${text ? `<p class="mute small">${text}</p>` : ""}<div class="via"><button type="button" class="hbtn" data-act="viAll" data-arg="${id}|1">Alle auswählen</button><button type="button" class="hbtn" data-act="viAll" data-arg="${id}|">Keine auswählen</button></div>${L.slice(0, VI.open[id + "+"] ? 1e6 : VI_MAX).map(viRow).join("")}${L.length > VI_MAX && !VI.open[id + "+"] ? `<button type="button" class="hbtn" data-act="viMore" data-arg="${id}+">Alle ${L.length} zeigen</button>` : ""}` : ""}</section>` }
const viGroups = () => { const L = VI.d.items.filter(i => !i.ask.length && !i.no && i.sure); return Object.assign(Object.fromEntries(VI_KIND.map(([k]) => [k, L.filter(i => i.kind === k && !i.more)])), {more: L.filter(i => i.more), no: VI.d.items.filter(i => i.no)}) };
const VI_REST = {tasks: ["1 offene Aufgabe", n => n + " offene Aufgaben"], promises: ["1 Zusage", n => n + " Zusagen"], events: ["1 Veranstaltung", n => n + " Veranstaltungen"]};
const viCount = (n, k) => `<span>${TYPN(n, k)}</span>`;
function viReview(){ const D = VI.d, G = viGroups(), T = viTaken(), open = D.items.filter(i => viState(i) === "ask").length, rest = Object.entries(D.rest || {}), same = VI_KIND.filter(([k]) => D.same[k]);
 if(!D.items.length && D.exists) return `<div class="wok">${ic("check")} <span>Alles, was in deinen Notizen eindeutig steht, kennt work/place schon.</span></div>${viNotes(D.notes)}<div class="via"><button type="button" class="hbtn" data-act="viLook">Noch einmal lesen</button></div>`;
 return `${D.items.length ? `<p>Das hat work/place in deinen Notizen gefunden. Übernommen wird nur, was ausgewählt ist.</p>` : `<p>In deinen Notizen stehen noch keine Kunden, Projekte oder Personen, die work/place erkennt. Du kannst die Datenbank trotzdem anlegen und alles später eintragen.</p>`}
 ${same.length ? `<p class="mute small"><span>Schon vorhanden und unverändert:</span> ${same.map(([k]) => viCount(D.same[k], k)).join(", ")}</p>` : ""}
 ${VI_KIND.map(([k, t]) => viGroup(k, t, G[k], "")).join("")}${viGroup("more", "Ergänzungen zu vorhandenen Einträgen", G.more, "Nur leere Felder werden ergänzt. Was schon eingetragen ist, bleibt.")}
 ${viAsks()}
 ${viGroup("no", "Früher abgelehnt", G.no, "Diese Einträge wolltest du nicht. Setze den Haken, wenn du deine Meinung geändert hast.")}
 ${rest.length ? `<div class="tpn"><b>Kommt danach von selbst dazu:</b> ${rest.map(([k, n]) => `<span>${n === 1 ? VI_REST[k][0] : VI_REST[k][1](n)}</span>`).join(", ")}. <span>Aufgaben bleiben in ihrer Notiz stehen und bekommen eine feste Nummer.</span></div>` : ""}
 ${viNotes(D.notes)}
 <div class="vigo"><p><b>Was beim Übernehmen passiert</b></p><ol><li><span>Zuerst eine Sicherung aller Notizen und der Datenbank in:</span> ${viName(D.backup)}</li><li>Danach trägt work/place die ausgewählten Einträge in die Datenbank ein.</li><li>Projektnotizen bekommen im Kopf eine feste Kennung. Von jeder geänderten Notiz liegt die vorige Version im Papierkorb. Gelöscht wird nichts.</li></ol>
 ${open ? `<p class="mute small">${open === 1 ? "1 Rückfrage ist noch offen. Dieser Eintrag" : open + " Rückfragen sind noch offen. Diese Einträge"} ${open === 1 ? "bleibt" : "bleiben"} liegen und erscheinen beim nächsten Lesen wieder.</p>` : ""}
 <div class="via"><button type="button" class="bigbtn" data-act="viGo" ${T.length || !D.exists || VI.out.size ? "" : "disabled"}>${T.length ? (T.length === 1 ? "Sichern und 1 Eintrag übernehmen" : `Sichern und ${T.length} Einträge übernehmen`) : D.exists ? "Auswahl merken" : "Sichern und Datenbank anlegen"}</button><button type="button" class="hbtn" data-act="viLook">Noch einmal lesen</button></div></div>` }
const viNotes = L => L && L.length ? `<details class="vin"><summary>${L.length === 1 ? "1 Hinweis" : L.length + " Hinweise"}</summary>${L.slice(0, 100).map(x => `<p class="small"><span>${esc(x.text)}</span> ${viName(x.path)}</p>`).join("")}</details>` : "";
function viDone(){ const r = VI.res, L = VI_KIND.filter(([k]) => r.n[k]);
 return `<div class="wok" role="status">${ic("check")} <span>Übernommen:</span> ${L.length ? L.map(([k]) => viCount(r.n[k], k)).join(", ") : "<span>keine neuen Einträge</span>"}${r.more.length ? `, <span>${r.more.length} ergänzt</span>` : ""}.</div>
 <p class="small"><span>Sicherung:</span> ${viName(r.backup)}<br><span>Bericht mit allen Quellen:</span> ${viName(r.report)}</p>
 ${r.left.length ? `<details class="vin" open><summary>${r.left.length === 1 ? "1 Eintrag ist noch offen" : r.left.length + " Einträge sind noch offen"}</summary>${r.left.slice(0, 60).map(x => `<p class="small"><b data-noi18n>${esc(x.name)}</b> <span>${esc(x.text)}</span></p>`).join("")}</details>` : ""}
 ${r.fill && !r.filled ? `<div class="vigo"><p><b>Nächster Schritt: Projekte füllen</b></p><p>${r.fill === 1 ? "1 laufendes Projekt hat" : r.fill + " laufende Projekte haben"} noch keinen Plan. Die KI kann die Notizen dazu lesen und Ziele, Pakete, Beteiligte und Entscheidungen vorschlagen. Auch das übernimmst du erst nach dem Ansehen.</p><div class="via"><button type="button" class="bigbtn" data-act="viFill">${r.fill === 1 ? "Projekt vorbereiten" : `Alle ${r.fill} vorbereiten`}</button></div></div>` : ""}
 ${r.filled ? `<div class="wok" role="status">Die KI liest jetzt ein Projekt nach dem anderen. Die Vorschläge findest du unter „Alle Projekte“.</div>` : ""}
 <div class="via"><button type="button" class="hbtn" data-act="viLook">Noch einmal lesen</button></div>` }
function viHTML(){ const err = VI.err ? `<div class="werr" role="alert">${esc(VI.err)}</div>` : "";
 if(VI.st === "busy") return `<div class="wok" role="status">${VI.d ? "work/place sichert deine Notizen und übernimmt dann die Einträge. Das kann bei vielen Notizen einige Minuten dauern." : "work/place liest deine Notizen. Das kann bei vielen Notizen einige Minuten dauern."}</div>`;
 if(VI.st === "review") return `<div class="vi">${err}${viReview()}</div>`;
 if(VI.st === "done") return `<div class="vi">${err}${viDone()}</div>`;
 return `<div class="vi">${err}<p>work/place kann deine vorhandenen Notizen einmal lesen und Kunden, Projekte und Personen in die Datenbank übernehmen. Danach steht jede Angabe an einem festen Ort.</p><ul class="small"><li>Beim Lesen wird nichts geändert.</li><li>Zu jedem Vorschlag siehst du die Quelle, Unklares wird gefragt.</li><li>Vor der Übernahme legt work/place eine Sicherung an.</li><li>Du kannst das jederzeit wiederholen. Vorhandene Einträge werden erkannt und entstehen kein zweites Mal.</li></ul><div class="via"><button type="button" class="bigbtn" data-act="viLook">Notizen lesen</button></div></div>` }
/* ---------- Bedienung ---------- */
const viSet = (key, what, v) => { (VI.ans[key] = VI.ans[key] || {})[what] = v; const i = viItem(key); if(i && !viOpenAsk(i).length) VI.out.delete(key) };
Object.assign(ACT, {
 viLook: async () => { Object.assign(VI, {st: "busy", d: null, err: "", res: null, ans: {}, open: {}}); VI.redraw(); try { VI.d = await API("/api/v3/import/look", {}); VI.take = new Set(VI.d.items.filter(i => i.take).map(i => i.key)); VI.out = new Set(); VI.st = "review" } catch(e){ VI.st = "intro"; VI.err = e.message } VI.redraw() },
 viTake: (k, el) => { if(el.checked){ VI.take.add(k); VI.out.delete(k) } else { VI.take.delete(k); if(viItem(k).sure && !viItem(k).no) VI.out.add(k) } VI.redraw() },
 viAll: a => { const [id, on] = a.split("|"); viGroups()[id].forEach(i => { if(on){ VI.take.add(i.key); VI.out.delete(i.key) } else { VI.take.delete(i.key); if(!i.no) VI.out.add(i.key) } }); VI.redraw() },
 viFold: id => { VI.open[id] = !VI.open[id]; VI.redraw() },
 viMore: id => { VI.open[id] = true; VI.redraw() },
 viOut: k => { VI.out.add(k); VI.take.delete(k); VI.redraw(); undoToast("Der Eintrag wird weggelassen.", async () => { VI.out.delete(k); VI.redraw() }) },
 viAns: (a, el) => { const at = a.lastIndexOf("|"); viSet(a.slice(0, at), a.slice(at + 1), el.value); VI.redraw() },
 viPick: (a, el) => { const at = a.lastIndexOf("|"); viSet(a.slice(0, at), a.slice(at + 1), el.dataset.v); VI.redraw() },
 viBulk: (what, el) => { if(!el.value) return; VI.d.items.filter(i => !VI.out.has(i.key) && viOpenAsk(i).some(a => a.what === what)).forEach(i => viSet(i.key, what, el.value)); VI.redraw() },
 viGo: async () => { const T = viTaken().map(i => i.key); VI.st = "busy"; VI.err = ""; VI.redraw(); try { VI.res = await API("/api/v3/import/apply", {take: T, no: [...VI.out], answers: VI.ans}); VI.st = "done"; DB.st = null; W.sum = null; if(!VI.wizard){ DB.view = "import"; store.set("db.view", "import") } KT.d = null; await load(true) } catch(e){ VI.st = "review"; VI.err = e.message } VI.redraw() },
 viFill: async () => { try { await API("/api/v2/wp/act", {op: "fill_all"}); VI.res.filled = true; VI.err = "" } catch(e){ VI.err = e.message } VI.redraw() }
});
document.addEventListener("input", e => { const t = e.target; if(!t.dataset || !t.dataset.vikey) return; const at = t.dataset.vikey.lastIndexOf("|"); viSet(t.dataset.vikey.slice(0, at), t.dataset.vikey.slice(at + 1), t.value) });
document.addEventListener("change", e => { if(e.target.dataset && e.target.dataset.vikey) setTimeout(() => VI.redraw(), 150) });      /* erst nach dem Klick, der das Feld verlassen hat */
window.VI = VI;
