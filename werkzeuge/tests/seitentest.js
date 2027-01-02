/* Seitentest: Kommt eine Änderung aus der Datenbank auf JEDER Seite und Unterseite an?

   node werkzeuge/tests/seitentest.js <adresse> <teststand> <ergebnisordner>

   Nur gegen einen frischen Teststand (teststand.py). Ablauf:
   1. Jede Seite, jede Unterseite und jeder Umschalter wird geöffnet; gemerkt wird, welche Einträge der Datenbank dort stehen.
   2. Nacheinander bekommen in der Datenbank alle Organisationen, Personen, Projekte, selbst angelegten Termine und offenen Aufgaben
      neue Namen. Danach wird jede Ansicht erneut geöffnet: Wo ein Eintrag stand, muss der neue Name stehen. Der alte darf nur
      noch dort stehen, wo der Wortlaut einer Notiz gezeigt wird.
   3. „Rückgängig“ im Protokoll, danach muss jede Ansicht wieder den alten Stand zeigen.
   Ergebnis: seiten.json (Ansicht, Zahl der Einträge je Art, Befunde). */
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const [URL_, STAND, OUT] = process.argv.slice(2), VAULT = path.join(STAND || "", "vault");
if(!URL_ || !OUT){ console.error("Aufruf: node seitentest.js <adresse> <teststand> <ergebnisordner>"); process.exit(2) }
fs.mkdirSync(OUT, {recursive: true});
const schlaf = ms => new Promise(r => setTimeout(r, ms));
const post = async (p, d) => { const r = await fetch(URL_ + p, {method: "POST", headers: {"X-Cockpit": "1", "Content-Type": "application/json"}, body: JSON.stringify(d || {})}), j = await r.json(); if(!r.ok) throw new Error(p + ": " + (j.error || r.status)); return j };
const rows = async t => (await post("/api/v3/kern/rows", {typ: t})).rows;
const ui = async () => (await fetch(URL_ + "/api/ui?force=1", {headers: {"X-Cockpit": "1"}})).json();
/* Hier steht Text aus Notizen im Wortlaut oder der alte Name mit Absicht (weitere Namen, Protokoll) */
const WORTLAUT = {tage: "Daily Notes zeigen den Wortlaut der Notiz", papierkorb: "Der Papierkorb zeigt den alten Stand", "einstellungen|db:aufgabe › Prüfung": "Die Prüfung nennt den Wortlaut der Notizen", "einstellungen|db:aufgabe › Protokoll": "Das Protokoll nennt alte Namen", handbuch: "Anleitung"};
let page;
async function laden(){ await page.goto(URL_ + "/", {waitUntil: "domcontentloaded"});
 await page.waitForFunction(() => { try { return !!S && document.querySelector("#ldr").classList.contains("off") } catch(e){ return false } }, null, {timeout: 40000}); await page.evaluate(() => { const w = document.querySelector("#wiz"); w && w.classList.remove("on"); dlgClose() }) }
const hin = (p, sub) => page.evaluate(([p, sub]) => { WP.all = false; WP.menu = false; if(p === "einstellungen"){ const [st, typ] = (sub || "allg").split(":"); stTab = st; DB.view = "ein"; if(typ && DB.typ !== typ){ DB.typ = typ; DB.rows = null; DB.st = null } store.set("sttab", stTab); go(p) } else if(p === "kontakte") ACT.subTab("kontakte|" + (sub || "p")); else if(p === "wp" && sub) WPACT.wpGo(sub);
 else { go(p); if(sub && ACT[sub.split(":")[0]]) ACT[sub.split(":")[0]](sub.split(":")[1]) } }, [p, sub]);
async function ruhe(){ let a = -1; for(let i = 0; i < 40; i++){ await schlaf(120); const b = await page.evaluate(() => { const v = document.querySelector(".view.on"), t = (v || {}).innerText || ""; if(typeof AN !== "undefined" && AN && !AN.err && ["radar", "bilanz", "aufm", "pstat", "kmap", "netz", "wp", "themen"].includes(PAGE) && (AN.refreshing || (AN.stand || 0) < (S.ver || 0))) return -2 - Math.random(); return /(^|\s)(Lade|Lese|Baue)[^.]{0,40}…/.test(t) ? -2 - Math.random() : (v || document.body).innerHTML.length }); if(b === a) return; a = b } }
/* Sichtbarer Text, Feldinhalte und Hinweise (title) der offenen Ansicht */
let NAMEN = [];   // „Weber, Anna“ in alphabetischen Listen zählt wie „Anna Weber“
const text = async () => { let s = await sicht(); for(const n of NAMEN){ const i = n.lastIndexOf(" "); s = s.split(n.slice(i + 1) + ", " + n.slice(0, i)).join(n) } return s };
const sicht = () => page.evaluate(() => { const v = document.querySelector(".view.on"); if(!v) return ""; /* Namen von Dateien und Ordnern bleiben nach dem Umbenennen eines Eintrags, damit alte Verweise stimmen. Die Ansicht „Dateien“ zeigt sie, wie sie auf der Platte stehen */ const names = [...v.querySelectorAll(".fpx [data-noi18n]")]; names.forEach(e => e.style.visibility = "hidden"); let all = v.innerText; names.forEach(e => e.style.visibility = ""); v.querySelectorAll(".wplate,ul.td").forEach(e => all = all.replace(e.innerText, "")); /* „Zuletzt geschehen“ nennt alte und neue Namen, Daily Notes, News und Events auf Heute den Wortlaut ihrer Quelle */ const L = [all.replace(/Auch bekannt als[^\n]*(\n[^\n]*)?/gi, "").replace(/(Zum Beispiel|Einsprechen geht so|Name ohne Verweis):[^\n]*/g, ""), (document.querySelector("#head") || {}).innerText || ""]; v.querySelectorAll("svg text,svg title,select option").forEach(e => L.push(e.textContent)); v.querySelectorAll("input:not([type=checkbox]),textarea").forEach(e => L.push(e.value)); if(PAGE === "einstellungen" && stTab === "db" && DB.typ === "projekt") (DB.rows || []).forEach(r => { const w = dbCell(r.erkennung); if(w) L[0] = L[0].split(w).join("") });   /* Stichwörter für Termine legt der Nutzer fest, sie bleiben */ if(PAGE === "netz") (NET.nodes || []).forEach(n => L.push(n.t));   /* das Netz ist gezeichnet, kein Text */
 return L.join("\n").replace(/\s+/g, " ") });
const umschalter = () => page.evaluate(() => [...document.querySelectorAll(".view.on .seg button,.view.on .subtabs button,.view.on .dbtyp button,.view.on [role=tab]")].filter(e => e.offsetParent && !e.disabled && e.dataset.act && !["wk", "page", "dbTyp"].includes(e.dataset.act)).map(e => ({act: e.dataset.act, arg: e.dataset.arg || "", txt: e.innerText.trim().replace(/\s*\d+$/, "").replace(/\s+/g, " ")})));

async function rundgang(){
 const st = await page.evaluate(() => ({set: ST_GROUPS.flatMap(g => g[1]), pages: PAGES.filter(p => p.id !== "wp" && (!p.wp || S.app.workplace)).map(p => p.id), rad: RADV.map(v => v[0])}));
 const Z = []; for(const p of st.pages){ if(p === "kontakte") Z.push([p, "p"], [p, "o"], [p, "l"]); else if(p === "radar") st.rad.forEach(r => Z.push([p, "radView:" + r])); else if(p === "bilanz") ["feld", "kern", "zeit", "bilanz"].forEach(r => Z.push([p, "bilV:" + r])); else if(p === "board") Z.push([p, "bView:kanban"], [p, "bView:datum"], [p, "bView:client"], [p, "bView:project"], [p, "bView:sort"]); else Z.push([p, ""]) }
 const PR = (await rows("projekt")).sort((a, b) => a.id.localeCompare(b.id)); PR.forEach(r => Z.push(["wp", r.name, r.id])); Z.push(["kmap", "kmLand:Niedersachsen"]);
 st.set.forEach(s => s === "db" ? ["aufgabe", "termin", "projekt", "person", "organisation"].forEach(t => Z.push(["einstellungen", "db:" + t])) : Z.push(["einstellungen", s])); Z.push(["papierkorb", ""]);
 const out = {};
 for(const [p, sub, id] of Z){ const n = id ? "wp|" + id : p + (sub ? "|" + sub : ""); await hin(p, sub); await ruhe(); out[n] = await text();
  const gesehen = new Set(); let U = /^db:(?!aufgabe)/.test(sub) ? [] : await umschalter();   // Prüfung und Protokoll genügen einmal
  for(let i = 0; i < U.length && gesehen.size < 24; i++){ const u = U[i], k = u.act + ":" + u.arg; if(gesehen.has(k)) continue; gesehen.add(k);
   const da = await page.evaluate(u => { const e = [...document.querySelectorAll(".view.on [data-act]")].find(x => x.dataset.act === u.act && (x.dataset.arg || "") === u.arg); if(e) e.click(); return !!e }, u); if(!da) continue; await ruhe();
   const nam = n + " › " + u.txt; out[nam] = await text(); (await umschalter()).forEach(x => { if(!gesehen.has(x.act + ":" + x.arg) && !U.some(y => y.act === x.act && y.arg === x.arg)) U.push(x) }) } }
 /* Personen- und Organisationskarten */
 for(const [t, L] of [["person", await rows("person")], ["organisation", await rows("organisation")]]) for(const r of L.slice().sort((a, b) => a.id.localeCompare(b.id)).slice(0, 6)) { await page.evaluate(async ([t, n]) => { const p = t === "person"; KT.tab = p ? "p" : "o"; KT.v = KT.ov = null; if(PAGE !== "kontakte") go("kontakte"); await (p ? ktOpen(n) : ktOrgOpen(n)) }, [t, r.name]); await ruhe(); out["karte|" + r.id] = await text() }
 /* Spickzettel */
 const f = await page.context().newPage(); await f.goto(URL_ + "/float"); await schlaf(900); out.spickzettel = (await f.evaluate(() => document.body.innerText)).replace(/\s+/g, " "); await f.close();
 return out }

(async () => { const b = await chromium.launch(), ctx = await b.newContext({viewport: {width: 1500, height: 920}, locale: "de-DE", timezoneId: "Europe/Berlin"}); page = await ctx.newPage(); const js = []; page.on("pageerror", e => js.push(String(e).slice(0, 300)));
 await ui();
 const morgen = new Date(Date.now() + 864e5).toISOString().slice(0, 10); await post("/api/v3/kern/do", {op: "save", typ: "termin", data: {titel: "Rundgang Eigentermin", beginn: morgen + "T11:00", ende: morgen + "T11:30", projekt: (await rows("projekt"))[0].name, teilnehmende: (await rows("person"))[0].name}}); await ui();
 /* Heißt ein Termin wie ein Projekt oder eine Notiz, ließen sie sich im Text nicht unterscheiden: eigene Namen vergeben */
 { const N = ["Auftakttreffen im Rathaus", "Werkstatt am Nachmittag", "Runde der Fachleute", "Ausklang im Innenhof"]; for(const t of await rows("termin")) if(!t.aus_kalender && N.length) await post("/api/v3/kern/do", {op: "save", typ: "termin", id: t.id, data: {titel: N.shift()}}); await ui() }
 /* Die Landkarte zeigt nur Kunden mit echter Region */
 for(const o of await rows("organisation")) await post("/api/v3/kern/do", {op: "save", typ: "organisation", id: o.id, data: {region: "Niedersachsen"}}); await ui();
 const ICH = (await (await fetch(URL_ + "/api/ui", {headers: {"X-Cockpit": "1"}})).json()).app.user_name;
 const kurz = s => String(s || "").replace(/\[\[(?:[^\]|]*\|)?([^\]]*)\]\]/g, "$1").replace(/[*_`]/g, "").replace(/\s+/g, " ").trim();
 /* Neuer Name: nur der letzte Buchstabe (bei Aufgaben: des ersten Wortes) ändert sich, so bleibt die Reihenfolge der Listen gleich */
 const anders = (t, s) => t === "aufgabe" ? s.replace(/^(\S*?)\S(\s|$)/, "$1x$2") : s.slice(0, -1) + "x";
 const T = await rows("termin"), E = {};
 for(const t of ["organisation", "person", "projekt", "termin", "aufgabe"]) E[t] = (t === "termin" ? T.filter(x => !x.aus_kalender) : await rows(t)).map(r => { const v = t === "aufgabe" ? r.text : r.name || r.titel, w = kurz(v).replace(/#\S+\s?/g, ""); return {typ: t, id: r.id, voll: anders(t, v), alt: t === "aufgabe" ? w.slice(0, 26) : w, neu: t === "aufgabe" ? anders(t, w).slice(0, 26) : anders(t, w)} });
 NAMEN = E.person.flatMap(e => [e.alt, e.neu]); await laden(); await page.evaluate(() => { NET.people = true; NET.built = false }); const vor = await rundgang(), namen = Object.keys(vor), funde = [], zahl = {}, texte = {vor};
 console.log(namen.length + " Ansichten, " + Object.values(E).flat().length + " Einträge");
 /* Wortlaut aus Notizen, Aufgaben und Kalendertiteln: Dort bleibt ein alter Name mit Recht stehen (im Satz steht, was du geschrieben hast) */
 const wortlaut = () => { const L = []; const geh = d => fs.readdirSync(d, {withFileTypes: true}).forEach(x => { const f = path.join(d, x.name); if(x.isDirectory()) geh(f); else if(/\.(md|ics|txt)$/.test(x.name)) L.push(x.name.replace(/\.\w+$/, "") + "\n" + (/^typ: (organisation|person|projekt|termin)$/m.test(fs.readFileSync(f, "utf8")) ? fs.readFileSync(f, "utf8").replace(/^---[\s\S]*?\n---/, "").replace(/^# .*$/m, "") : fs.readFileSync(f, "utf8"))) }); geh(VAULT); const K = kurz(L.join(" ¶ ").replace(/\(\)/g, "")); return K + " ¶ " + K.replace(/#zusage\s/g, "") };   /* das Board zeigt Zusagen ohne das Kennzeichen */
 /* „Anna Weber“ steckt auch in „Anna Webers“: danach darf kein kleiner Buchstabe folgen (Texte nebeneinander stehen ohne Leerzeichen, „09:00Termin12“) */
 const stellen = (s, w) => { const L = []; for(let i = s.indexOf(w); i >= 0; i = s.indexOf(w, i + 1)) if(w.length > 25 || !/[a-zäöüß]/.test(s[i + w.length] || "")) L.push(i); return L };
 const satz = (K, s, i, w) => { const a = s.slice(Math.max(0, i - 7), i + w.length), b = s.slice(i, i + w.length + 7); return (/\S/.test(a.slice(0, 7)) && K.includes(a)) || (b.length > w.length + 3 && K.includes(b)) };
 const wo = k => Object.keys(WORTLAUT).find(w => k.startsWith(w));
 function messen(t, A, B, a, b, was){ const K = wortlaut(); for(const k of namen){ if(!(k in B)){ if(!/wp\|/.test(k)) funde.push({was, ansicht: k, art: "Ansicht fehlt"}); continue } const x = A[k], y = B[k];
  for(const e of E[t]){ if(e.alt === ICH && k.startsWith("einstellungen")) continue;   /* der eigene Name in den Einstellungen ist kein Kontakt */
   const frueher = stellen(x, e[a]).filter(i => !satz(K, x, i, e[a])).length, neu_ = stellen(y, e[b]).length, rest = stellen(y, e[a]).filter(i => !satz(K, y, i, e[a])); if(was === "hinein" && stellen(x, e[a]).length){ const z = zahl[k] = zahl[k] || {}; z[t] = (z[t] || 0) + 1 } if(wo(k)) continue;
   if(rest.length) funde.push({was, ansicht: k, art: "alter Stand", typ: t, alt: e[a], neu: e[b], stelle: y.slice(Math.max(0, rest[0] - 60), rest[0] + 60)});
   else if(frueher && !neu_) funde.push({was, ansicht: k, art: "neuer Stand fehlt", typ: t, alt: e[a], neu: e[b], stelle: x.slice(Math.max(0, x.indexOf(e[a]) - 60), x.indexOf(e[a]) + 60)}) } } }
 let alt = vor;
 for(const t of Object.keys(E)){ const p0 = Math.max(0, ...(await post("/api/v3/kern/status")).protokoll.map(p => p.nr));
  for(const e of E[t]) await post("/api/v3/kern/do", {op: "save", typ: t, id: e.id, data: {[t === "termin" ? "titel" : t === "aufgabe" ? "text" : "name"]: e.voll}});
  await ui(); await laden(); const nach = await rundgang(); texte[t] = nach; messen(t, alt, nach, "alt", "neu", "hinein");
  const P = (await post("/api/v3/kern/status")).protokoll.filter(p => p.nr > p0 && p.geht && !p.zurueck && p.typ === t).sort((a, b) => b.nr - a.nr); for(const p of P) try { await post("/api/v3/kern/do", {op: "undo", nr: p.nr}) } catch(e){ funde.push({was: "zurück", ansicht: "Protokoll", art: "Rückgängig abgelehnt", stelle: p.text + ": " + e.message}) }
  await ui(); await laden(); alt = await rundgang(); messen(t, nach, alt, "neu", "alt", "zurück"); console.log(t + ": " + E[t].length + " Einträge geändert und zurückgenommen, Funde bisher " + funde.length) }
 for(const x of js) funde.push({art: "JavaScript", ansicht: "", stelle: x});
 fs.writeFileSync(path.join(OUT, "seiten.json"), JSON.stringify({ansichten: namen, zahl, funde}, null, 1)); fs.writeFileSync(path.join(OUT, "texte.json"), JSON.stringify(texte));
 for(const f of funde.slice(0, 80)) console.log("✗", [f.was, f.ansicht, f.art, f.typ, f.alt, "→", f.neu, "«" + (f.stelle || "") + "»"].join(" · ")); console.log(namen.length + " Ansichten, Funde: " + funde.length); await b.close(); process.exit(funde.length ? 1 : 0) })();
