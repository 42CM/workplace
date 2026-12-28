/* Zahlentest: Jede Zahl, die work/place in einem Hinweis, an einem Menüpunkt oder in einer Überschrift nennt, wird mit der Seite verglichen,
   zu der sie führt. Der Test füllt den Teststand vorher so, dass alle Hinweise mit Zahlen auch erscheinen (volle Inbox, viele Aufgaben ohne Datum).

   node werkzeuge/tests/zahlentest.js <adresse> <arbeitsordner des Teststands> <ergebnisordner>
*/
const {chromium} = require("playwright"), fs = require("fs"), path = require("path"), {execFileSync} = require("child_process");
const [URL_, STAND, OUT] = process.argv.slice(2); if(!OUT){ console.error("Aufruf: node zahlentest.js <adresse> <arbeitsordner> <ergebnisordner>"); process.exit(2) }
const V = path.join(STAND, "vault"), IB = path.join(V, "Inbox"), UP = path.join(IB, "Inbox Upload"); fs.mkdirSync(OUT, {recursive: true});
let page, gut = 0; const funde = [], schlaf = ms => new Promise(r => setTimeout(r, ms));
const gleich = async (was, a, b) => { if(a === b && a != null && !Number.isNaN(a)){ gut++; console.log(`✓ ${was}: ${a}`) } else { funde.push({was, a, b}); console.log(`✗ ${was}: ${a} gegen ${b}`); await page.screenshot({path: path.join(OUT, `zahl-${funde.length}.png`)}).catch(() => {}) } };
const zahl = s => { const m = String(s || "").match(/\d+/); return m ? +m[0] : /\b(eine|ein|1)\b/i.test(s || "") ? 1 : null };
const summe = L => L.reduce((a, b) => a + b, 0);
/* ---------- Teststand füllen ---------- */
function fuellen(){
 fs.mkdirSync(path.join(UP, "Ordner mit Dateien", "Unterordner"), {recursive: true}); fs.mkdirSync(path.join(UP, "Leerer Ordner"), {recursive: true});
 for(const n of ["a.txt", "b.txt", "Unterordner/c.txt", "Unterordner/d.txt"]) fs.writeFileSync(path.join(UP, "Ordner mit Dateien", n), "Beispiel");
 for(let i = 1; i <= 3; i++) fs.writeFileSync(path.join(UP, `Beispiel ${i}.txt`), "Beispiel");
 fs.appendFileSync(path.join(IB, "Brain Dump.md"), "\n" + Array.from({length: 9}, (_, i) => `- Beispielgedanke ${i + 1}`).join("\n") + "\n");
 fs.writeFileSync(path.join(IB, "Sprachnotizen.md"), "# Sprachnotizen\n\n## 📥 Neu\n\nBeispiel für eine Sprachnotiz.\n\n---\n\n## ✅ Einsortiert\n");
 const P = []; (function geh(d){ for(const e of fs.readdirSync(d, {withFileTypes: true})) e.isDirectory() ? geh(path.join(d, e.name)) : /\.md$/.test(e.name) && [path.basename(d), "! " + path.basename(d)].includes(e.name.slice(0, -3)) && P.push(path.join(d, e.name)) })(path.join(V, "Projekte"));
 P.sort(); P.slice(0, 3).forEach((p, k) => fs.appendFileSync(p, "\n## Zahlentest\n\n" + Array.from({length: 15}, (_, i) => `- [ ] Zählaufgabe ${k + 1}-${i + 1}\n`).join("") + `- [ ] Zusage ohne Datum ${k + 1} #zusage an [[Anna Weber]]\n`)) }
/* ---------- App ---------- */
const T = async (sel, wo) => { const h = await (wo || page).$(sel); return h ? (await h.innerText()).trim() : null };
const TT = sel => page.$$eval(sel, E => E.map(e => e.innerText.trim()));
const gehe = async p => { await page.evaluate(p => { dlgCloseNow(); go(p) }, p); await schlaf(500) };
const frisch = async () => { await page.evaluate(() => API("/api/v2/stand", {}).catch(() => 0)); await page.evaluate(() => load(true)); await schlaf(2500) };
const hinweise = () => page.evaluate(async () => (await fetch("/api/ui")).json()).then(S => { const f = path.join(OUT, "ui.json"); fs.writeFileSync(f, JSON.stringify(S));
 return JSON.parse(execFileSync(process.env.PYTHON || "python3", ["-B", "-c", "import sys,json,datetime as d;sys.path.insert(0,sys.argv[1]);import hinweis as h;print(json.dumps(h.kandidaten(json.load(open(sys.argv[2],encoding='utf-8')),d.date.today(),{'count':3,'size_mb':12000,'dir':'x'})))", path.resolve(__dirname, "../.."), f], {encoding: "utf8"})) });
const inbox = async () => ({titel: /leer/.test(await T("#v-eingang .bigbar b")) ? 0 : zahl(await T("#v-eingang .bigbar b")), karten: summe((await TT("#v-eingang .pnl .ph .cnt")).map(Number))});
const spalte = async n => { const L = await page.$$eval("#v-board .bfold", E => E.map(e => [e.querySelector("b").textContent.trim(), +e.querySelector(".cnt").textContent])); return (L.find(x => x[0] === n) || [n, 0])[1] };

const F = {
 async "Inbox: Menü, Überschrift, Karten"(){ await gehe("eingang"); const I = await inbox(); await gleich("Inbox Überschrift und Karten", I.titel, I.karten); await gleich("Inbox Menüpunkt", zahl(await T('#rail [data-arg="eingang"] .bd')), I.titel); await gleich("Inbox ist gefüllt", I.titel > 15, true) },
 async "Hinweise auf Heute"(){ const K = await hinweise(), arten = K.map(k => k.k.split(":")[0]); for(const a of ["inbox", "datum", "sicherung"]) await gleich(`Hinweis „${a}“ kommt vor`, arten.includes(a), true);
  for(const k of K.filter(k => k.act && k.act[0] !== "stTabGo")){ await gehe("heute"); await page.evaluate(k => { HINT = Object.assign({date: TODAY}, k); R.heute() }, k); const t = zahl(await T("#hintc .ht")), _ = await page.click('#v-heute [data-act="sel"][data-arg="hint|"]'), b = summe(((await T("#v-heute .hero .sl")).match(/: \d+/g) || []).map(zahl)); await gleich(`Hinweis „${k.t}“: Beleg`, t, b);
   await page.click('#v-heute .hero [data-act="hintGo"]'); await schlaf(600);
   if(k.act[0] === "datum") await gleich("Hinweis Aufgaben ohne Datum", t, (await spalte("Ohne Datum")) + (await spalte("Datum im Text vorbei"))); else if(k.act[1] === "eingang") await gleich("Hinweis Inbox", t, (await inbox()).titel); else await gleich("Hinweis ohne Vergleich, Test ergänzen: " + k.k, 0, 1) }
  await page.evaluate(() => { HINT = null }) },
 async "Hinweis folgt dem Stand"(){ /* der Hinweis des Tages steht fest, seine Zahl nicht */
  const h = () => page.evaluate(async () => (await API("/api/v2/hinweis", {})).hint); const vor = await h(); await gleich("Hinweis des Tages vorhanden", !vor.none, true);
  const K = (await hinweise()).find(k => k.k === vor.k); if(K) await gleich("Hinweis des Tages hat die Zahl von jetzt", vor.t, K.t) },
 async "Heute: Verweise auf das Board"(){ for(const [arg, name, rx] of [["week", "Diese Woche", /(\d+) weitere diese Woche/], ["hold", "Wartet", /(\d+) von anderen erwartet/]]){ await gehe("heute"); const s = await T("#v-heute .tlater").catch(() => ""), n = +(s.match(rx) || [0, 0])[1]; if(!n) continue; await page.click(`#v-heute [data-act="datumGo"][data-arg="${arg}"]`); await schlaf(600); const da = await page.evaluate(() => { const L = new Set(todayItems().map(x => x.id)); return [...document.querySelectorAll('#v-board .bgrp:has([aria-expanded="true"]) [data-tid]')].filter(e => !L.has(e.dataset.arg)).length }); await gleich("Heute „" + name + "“", n, da) } },
 async "Aufgaben: Überschrift und Abschnitte"(){ await gehe("board"); await page.evaluate(() => ACT.bView("datum")); await schlaf(300); const L = await page.$$eval("#v-board .bfold .cnt", E => E.map(e => +e.textContent)); const h = (await T("#head")).match(/(\d+) offen, (\d+) von anderen/) || [0, 0, 0]; await gleich("Aufgaben Überschrift", +h[1] + +h[2], summe(L)) },
 async "Heute: Karten"(){ await gehe("heute"); const n = +(await T("#v-heute .todo .cnt")); await gleich("Aufgabenliste", n, (await page.$$("#v-heute .todo .trow .tt")).length); await gleich("Zu tun im Kopf", +(await TT("#head .hst b"))[1], n); await gleich("Termine im Kopf", +(await TT("#head .hst b"))[0], +(await T("#v-heute .hgl .cnt"))) },
 async "Statuskarte oben rechts"(){ await gehe("heute"); for(let i = 0; i < 30; i++){ await page.evaluate(() => aktLoad()); await schlaf(500); if(!(await page.evaluate(() => AKT.d.run.length))) break; await schlaf(1000) }   /* solange etwas läuft, nennt der Knopf die laufende Arbeit und keine Zahl */ const pille = zahl(await T("#stat .stx")), tip = zahl((await page.getAttribute("#stat", "title")).replace(/^.*?:/, "")); await page.evaluate(() => { if(!AKT.open) ACT.status() }); await schlaf(800);
  const zeilen = () => page.$$eval("#aktp .asec", E => E.filter(e => /Braucht dich|Wartet auf dein Ja/.test(e.querySelector("h4").textContent)).flatMap(e => [...e.querySelectorAll(".arow")].map(r => ({t: r.innerText.replace(/\s+/g, " "), a: (r.querySelector("[data-act]") || {dataset: {}}).dataset.act, arg: (r.querySelector("[data-act]") || {dataset: {}}).dataset.arg}))));
  const Z = await zeilen(); await gleich("Statuskarte Zeilen", pille, Z.length); await gleich("Statuskarte Tooltip", tip, Z.length);
  for(const z of Z){ const n = zahl(z.t); await page.evaluate(() => { dlgCloseNow(); if(!AKT.open) ACT.status() }); await schlaf(300);
   if(/^Inbox/.test(z.t)){ await page.click('#aktp [data-act="nav"][data-arg="eingang"], #aktp [data-act="ibWalk"]'); await schlaf(500); await gleich("Status Inbox", n, z.a === "nav" ? (await inbox()).titel : +(await T("#dlg .vscount")).split("/")[1]) }
   else if(z.a === "zusWalk"){ await page.click('#aktp [data-act="zusWalk"]'); await schlaf(500); await gleich("Status Zusagen", n, +(await T("#dlg .vscount")).split("/")[1]) }
   else if(z.a === "vsOpen"){ await page.click('#aktp [data-act="vsOpen"]'); await schlaf(900); const L = await page.evaluate(async () => (await API("/api/v2/vorschlaege", {}).catch(() => ({}))).items || null); if(L) await gleich("Status Vorschläge", n, L.length) }
   else if(z.a === "kAmpGo" && /Kunden auf Rot/.test(z.t)) await gleich("Status Kunden auf Rot", n, z.arg.split("\u0001").length) }
  await page.evaluate(() => { dlgCloseNow(); if(AKT.open) ACT.aktClose() }) },
 async "Papierkorb"(){ await page.evaluate(async () => { const t = allTasks().find(x => x.path); await API("/api/v2/wp/act", {op: "trash", path: t.path, label: "Zahlentest"}) }); await schlaf(500); await frisch(); await gehe("papierkorb"); await schlaf(1200); const b = zahl(await T('#rail [data-arg="papierkorb"] .bd')) || 0; await gleich("Papierkorb Menüpunkt", b, await page.$$eval("#v-papierkorb .pl .r", E => E.filter(e => !/zurückgenommen/i.test(e.innerText)).length)); await gleich("Papierkorb ist gefüllt", b > 0, true) },
 async "Kontakte und Datenbank"(){ for(const p of ["kunden", "kontakte"]){ await gehe(p); await page.waitForSelector(".view.on #klb .klr"); await gleich("Kontakte Liste " + p, zahl(await T(".view.on .klh b")), summe(await page.$$eval(".view.on #klb .klgh small", E => E.map(e => +e.textContent)))) }
  await page.evaluate(() => ACT.bAlt()); await schlaf(1500); for(const t of ["aufgabe", "termin", "projekt", "person", "organisation"]){ const h = await page.$(`#v-einstellungen [data-act="dbTyp"][data-arg="${t}"]`); if(!h) continue; const n = zahl(await h.innerText()), m = await page.evaluate(async t => (await API("/api/v3/kern/rows", {typ: t})).rows.filter(r => !r.archiviert && r.status !== "erledigt" && r.status !== "archiviert").length, t); await gleich("Datenbank Reiter " + t, n, m) } },
 async "Inbox geleert: Hinweis geht weg"(){ fs.rmSync(UP, {recursive: true}); fs.mkdirSync(UP); fs.writeFileSync(path.join(IB, "Brain Dump.md"), "# Brain Dump\n"); fs.writeFileSync(path.join(IB, "Sprachnotizen.md"), "# Sprachnotizen\n"); await frisch();
  await gehe("eingang"); await gleich("Inbox leer", (await inbox()).titel, 0); await gleich("kein Inbox-Hinweis mehr", (await hinweise()).some(k => k.art === "Inbox"), false); await gleich("Hinweis des Tages nicht mehr zur Inbox", (await page.evaluate(async () => (await API("/api/v2/hinweis", {})).hint)).art === "Inbox", false) } };
(async () => { fuellen(); const b = await chromium.launch(), js = []; page = await (await b.newContext({viewport: {width: 1500, height: 950}, locale: "de-DE"})).newPage(); page.on("pageerror", e => js.push(String(e)));
 await page.goto(URL_ + "/"); await page.waitForFunction(() => typeof S !== "undefined" && S && S.eingang); await frisch();
 /* Zeilen von außerhalb sind Vorschläge: erst übernehmen, dann zählen */
 for(let i = 0, n = 0; i < 40 && n < 48; i++){ await schlaf(2000); n = await page.evaluate(async () => { const L = (await API("/api/v3/tasks/match", {op: "view"})).notes.filter(x => /Zählaufgabe|Zusage ohne Datum/.test(x.text)); if(L.length === 48){ await API("/api/v3/tasks/match", {op: "take", keys: L.map(x => x.key)}); softReload() } return L.length }) }
 await page.waitForFunction(() => (S.boardT || []).filter(t => /Zählaufgabe/.test(t.text)).length === 45, null, {timeout: 60000});
 for(const n of Object.keys(F)){ try { await F[n]() } catch(e){ funde.push({was: n, fehler: String(e)}); console.log(`✗ ${n}: ${String(e).slice(0, 300)}`) } }
 for(const e of js) funde.push({was: "JavaScript", fehler: e}); fs.writeFileSync(path.join(OUT, "zahlen.json"), JSON.stringify({gut, funde}, null, 1)); console.log(`Vergleiche gut: ${gut}, Funde: ${funde.length}`); await b.close(); process.exit(funde.length ? 1 : 0) })();
