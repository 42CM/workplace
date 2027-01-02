/* „Zu ergänzen“: Die KI schlägt aus Notizen Tags und andere offene Felder vor. Vorschläge holen, Tag herausnehmen und hinzufügen, übernehmen, verwerfen, Englisch.

   python werkzeuge/tests/teststand.py <arbeitsordner> --port 8801
   node werkzeuge/tests/gapnotestest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
*/
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const [URL_, DIR, OUT] = process.argv.slice(2);
if(!URL_ || !DIR || !OUT){ console.log("Aufruf: gapnotestest.js <adresse> <arbeitsordner> <ergebnisordner>"); process.exit(2) }
let errors = 0; const ok = (n, x, d) => { console.log((x ? "ok     " : "FEHLER ") + n + (x || d == null ? "" : " · " + JSON.stringify(d))); if(!x) errors++ };
(async () => { fs.mkdirSync(OUT, {recursive: true});
 const b = await chromium.launch(), p = await b.newPage({viewport: {width: 1280, height: 900}, locale: "de-DE"}); p.setDefaultTimeout(20000); p.on("pageerror", e => ok("Keine JS-Fehler", false, e.message));
 const shot = n => p.screenshot({path: path.join(OUT, n + ".png")}), ready = () => p.waitForFunction(() => typeof S !== "undefined" && S && S.app), until = async f => { for(let i = 0; i < 120; i++){ if(await f()) return true; await p.waitForTimeout(250) } return false };
 const gaps = () => p.evaluate(() => API("/api/v3/luecken", {})), org = async id => (await gaps()).organisation.find(x => x.id === id), A = (a, x) => `[data-act="${a}"]` + (x == null ? "" : `[data-arg="${x}"]`);
 const open = async f => { await p.evaluate(f => { GAP.f = f; GAP.d = null; GAP.ord = {}; KT.tab = "l"; go("kontakte"); R.kontakte() }, f); await p.waitForSelector("#gapk") };
 await p.goto(URL_); await ready(); await open("tags");
 ok("„Tags fehlen“ zeigt Organisationen mit leerem Feld", await p.locator(".gapr .gpt.leer").count() > 0); const before = JSON.stringify((await gaps()).organisation.map(o => [o.id, o.tags, o.art]));
 await p.click(A("gapKi")); await p.waitForSelector("#dlg [name=gapm]"); ok("Zuerst stehen die Notizen zur Wahl", await p.locator("#dlg [value=notes]").isChecked()); await shot("dialog"); await p.click(A("gapKiGo"));
 ok("Vorschläge kommen an", await until(async () => { const G = await gaps(); return !G.ki.wartet && G.organisation.some(o => o.vs.some(v => v.feld === "tags")) })); const G = await gaps(); ok("Gespeichert ist noch nichts", JSON.stringify(G.organisation.map(o => [o.id, o.tags, o.art])) === before);
 ok("Erfundene Adressen fehlen", !G.person.some(x => x.vs.some(v => v.wert === "erfunden@example.org"))); if(G.projekt.some(x => !x.beteiligte.length && x.kand.length)) ok("Auch Beteiligte werden vorgeschlagen", G.projekt.some(x => x.vs.some(v => v.feld === "beteiligte" && !/Erfundene/.test(v.wert))), G.projekt.map(x => [x.name, x.vs.length, x.kand.length]));
 await open("vs"); const L = G.organisation.filter(o => o.vs.some(v => v.feld === "tags")), one = L[0], z = `.gapr[data-id="${one.id}"] `; await p.locator(z).scrollIntoViewIfNeeded(); await shot("liste");
 ok("Quelle steht darunter", /aus deinen Notizen/.test(await p.locator(z + ".gpt small").innerText()));
 await p.click(z + A("gapTagX", "smart-city")); await p.fill(z + ".gti", "Ehrenamt, Digitale Akte"); await p.keyboard.press("Enter"); ok("Chips zeigen die Änderung", (await p.locator(z + ".dtag").allInnerTexts()).map(t => t.replace(/[#✕\s]/g, "")).join() === "breitband,ehrenamt,digitale-akte", await p.locator(z + ".dtag").allInnerTexts()); await shot("chips");
 await p.click(z + A("gapSave")); ok("Übernehmen speichert genau diese Tags", await until(async () => (await org(one.id)).tags.join() === "breitband,digitale-akte,ehrenamt"), await org(one.id));
 ok("Kein Vorschlag bleibt zurück", !(await org(one.id)).vs.length); ok("Der herausgenommene Tag wird auf der Karte nicht wieder angeboten", !(await p.evaluate(n => API("/api/v3/org", {name: n}), one.name)).tag_hints.includes("smart-city"));
 if(L[1]){ const i = L[1].id; await p.click(`.gapr[data-id="${i}"] ` + A("gapNein", i + "|tags")); ok("Verworfen", await until(async () => !(await org(i)).vs.some(v => v.feld === "tags")) && !(await org(i)).tags.length) }
 await p.click(A("gapAlle")); await p.waitForSelector(A("gapAlleGo")); await shot("alle"); await p.click(A("gapAlleGo")); ok("Alle übernehmen", await until(async () => !(await gaps()).organisation.some(o => o.vs.some(v => v.feld === "tags"))));
 for(const w of [1280, 900]){ await p.setViewportSize({width: w, height: 900}); await open("alle"); ok("Nichts läuft seitlich hinaus bei " + w, await p.evaluate(() => [...document.querySelectorAll(".gapr")].every(r => [...r.querySelectorAll(".gpf")].every(e => e.getBoundingClientRect().right <= r.getBoundingClientRect().right + 1)))) }
 await p.setViewportSize({width: 1280, height: 900}); await p.evaluate(() => ACT.langSet("en")); await p.waitForFunction(() => window.LANG === "en"); await ready(); await open("tags"); await p.waitForTimeout(400); const head = await p.locator("#gapk").innerText(); ok("Englisch: Seite", /AI suggests/.test(head) && !/[äöüß]|Notizen/.test(head), head);
 await p.click(A("gapKi")); await p.waitForSelector("#dlg [name=gapm]"); await p.waitForTimeout(300); const d = await p.locator("#dlg").innerText(); ok("Englisch: Fenster", /From your notes/.test(d) && !/[äöüß]|Notizen|Einträge/.test(d), d); await shot("englisch");
 await b.close(); console.log(errors ? errors + " Fehler" : "Alles in Ordnung"); process.exit(errors ? 1 : 0) })().catch(e => { console.error(e); process.exit(2) });
