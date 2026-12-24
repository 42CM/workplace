/* Quellentest: KI-Vorschläge unter Einstellungen › Quellen von der Suche bis zum Eintrag in der Notiz, mit Wunsch per Sprache und Auswahl per Sprache.
   Die KI und das Netz sind im Teststand durch feste Antworten ersetzt (teststand.py).

   node werkzeuge/tests/quellentest.js <adresse> <arbeitsordner des Teststands> <ergebnisordner> [de|en]
*/
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const [URL_, STAND, OUT, LANG = "de"] = process.argv.slice(2); if(!OUT){ console.error("Aufruf: node quellentest.js <adresse> <arbeitsordner> <ergebnisordner>"); process.exit(2) }
fs.mkdirSync(OUT, {recursive: true}); let gut = 0; const funde = [];
const gilt = (ok, was) => { if(ok) gut++; else funde.push(was); console.log((ok ? "✓ " : "✗ ") + was) };
const lies = n => fs.readFileSync(path.join(STAND, "vault", "System", n), "utf8");
(async () => {
 const b = await chromium.launch(), p = await (await b.newContext({viewport: {width: 1400, height: 950}, locale: "de-DE"})).newPage(); p.on("pageerror", e => funde.push("JavaScript: " + e));
 await p.goto(URL_ + "/"); await p.waitForFunction(() => typeof S !== "undefined" && S && S.eingang);
 await p.evaluate(async l => { await API("/api/settings", {app: {lang: l}}); await API("/api/v2/struct/apply", {}) }, LANG); await p.reload(); await p.waitForFunction(() => typeof S !== "undefined" && S && S.eingang);
 await p.evaluate(() => ACT.quellenGo()); await p.waitForSelector("#tp_say"); await p.click('[data-act="qTab"][data-arg="quellen"]'); await p.waitForSelector("#qki"); await p.screenshot({path: path.join(OUT, "1-start.png")});
 const reihe = await p.$$eval("#qki .qkir > *", E => E.map(e => e.className.includes("micb") ? "mic" : e.tagName)); gilt(reihe.join() === "mic,INPUT,BUTTON", "Einsprechen steht zuerst");
 fs.writeFileSync(path.join(STAND, "diktat.txt"), "mehr zu Datenkultur"); await p.click("#qki .micb"); await p.waitForTimeout(900); await p.click("#qki .micb"); await p.waitForFunction(() => /Datenkultur/.test(document.getElementById("qki_w").value), null, {timeout: 20000}); gilt(true, "Wunsch per Sprache");
 await p.evaluate(() => { ACT.qkiGo(); ACT.qkiGo() }); await p.waitForSelector("#qki .aspin"); await p.screenshot({path: path.join(OUT, "2-laeuft.png")});
 const akt = await p.evaluate(async () => { const d = await API("/api/v2/aktiv", {}); return d.run.concat(d.queue).map(x => x.t).join(" | ") }); gilt(/Event-Quellen suchen/.test(akt), "Statusanzeige zeigt die Suche: " + akt);
 await p.waitForSelector('#qki [data-act="vsOpen"]', {timeout: 40000}); gilt(/^5 /.test(await p.innerText("#qki .qkih")), "Fünf Vorschläge: " + await p.innerText("#qki .qkih"));
 await p.waitForTimeout(300); await p.screenshot({path: path.join(OUT, "3-bereit.png")});
 const st = JSON.parse(fs.readFileSync(path.join(STAND, "data", "state.json"), "utf8")); gilt(st.quellen_ki.wunsch === "mehr zu Datenkultur" && st.quellen_ki.raus === 4, "Wunsch angekommen, vier unbrauchbare weggelassen: " + JSON.stringify(st.quellen_ki));
 gilt(!/fachportal|feed\.xml/.test(lies("Quellen.md")), "Ohne Zustimmung nichts eingetragen");
 await p.click('#qki [data-act="vsOpen"]'); await p.waitForSelector(".vsrow"); await p.fill("#vssay", "Alles übernehmen außer Podcast"); await p.waitForTimeout(300); await p.screenshot({path: path.join(OUT, "4-liste.png")});
 gilt(await p.$$eval("[data-vsck]", E => E.filter(e => !e.checked).length) === 1, "„außer Podcast“ wählt genau einen Vorschlag ab");
 if(await p.$("#dlg")) { const g = p.waitForResponse(r => /vorschlag\/set/.test(r.url())); if(await p.$(".vsrow")) await p.click('[data-act="vsOk"]').catch(() => {}); const r = await (await g).json(); gilt(r.n === 4 && !r.errors.length, "Vier übernommen " + JSON.stringify(r)) }
 await p.waitForTimeout(800); const q = lies("Quellen.md"), v = lies("Veranstaltungen.md");
 gilt(/https:\/\/www\.example\.org\/feed\.xml/.test(q), "Feed der Webseite gefunden und eingetragen"); gilt(/Google News: Stadt Musterstadt/.test(q), "Google-News-Suche eingetragen"); gilt(/\*\*Datenkultur:\*\* Datenkultur, Datenkompetenz/.test(q), "Thema eingetragen");
 gilt(/termine\.ics/.test(v), "Event-Kalender eingetragen"); gilt(!/podcast\.xml|tot|alt\.xml|127\.0/.test(q.split("## Suchbegriffe")[0]), "Abgewähltes und Unbrauchbares fehlt");
 await p.click('[data-act="vsNo"]'); await p.waitForTimeout(900); await p.waitForSelector("#qki"); gilt(!await p.$('#qki [data-act="vsOpen"]'), "Rest verworfen, nichts offen");
 await p.click('[data-act="qkiGo"]'); await p.waitForSelector("#qki .aspin"); await p.waitForFunction(() => QD && QD.ki && !QD.ki.lauf, null, {timeout: 40000}); await p.waitForTimeout(500); gilt(!await p.$('#qki [data-act="vsOpen"]'), "Zweite Suche: nichts doppelt, Abgelehntes kommt nicht wieder"); await p.screenshot({path: path.join(OUT, "5-danach.png")});
 await p.click("#qki_auto"); await p.waitForTimeout(500); gilt(JSON.parse(fs.readFileSync(path.join(STAND, "data", "config.json"), "utf8")).app.quellen_auto === true, "Monatliche Suche gespeichert");
 /* Themen und Region von Hand: nichts geht beim Wechsel der Reiter oder beim Speichern verloren */
 const vorher = lies("Quellen.md"); await p.click('[data-act="qTab"][data-arg="themen"]'); await p.fill("#tp_say", LANG === "de" ? "Ich bin Kfz-Meister bei Kassel" : "Kfz-Werkstatt, Kassel"); await p.click('[data-act="tpRead"]'); await p.waitForSelector(".tpf"); gilt(lies("Quellen.md") === vorher, "Ohne Speichern bleibt die Notiz unverändert");
 await p.click('[data-act="qTab"][data-arg="region"]'); await p.waitForSelector("#tp_r0"); await p.locator("#tp_r0").fill("0"); await p.locator("#tp_r0").dispatchEvent("change"); await p.click('[data-act="qTab"][data-arg="hide"]'); await p.waitForSelector("[data-tphide]"); await p.screenshot({path: path.join(OUT, "6-ausblenden.png")});
 await p.click('[data-act="qTab"][data-arg="quellen"]'); await p.click('[data-act="tpScope"][data-arg="Region|Kfz und Werkstatt"]'); await p.click('[data-act="qTermsSave"]'); await p.waitForTimeout(900); const nun = lies("Quellen.md");
 gilt(/PLZ 34117 \+ 10 km/.test(nun) && /\*\*Werkstatt:\*\*/.test(nun) && /\*\*Kfz und Werkstatt:\*\* Region/.test(nun), "Themen, Umkreis und Suche gespeichert"); gilt(/\*\*Datenkultur:\*\* Datenkultur, Datenkompetenz/.test(nun) && /feed\.xml/.test(nun), "Vorhandene Themen und Quellen bleiben");
 await p.screenshot({path: path.join(OUT, "7-quellen.png")});
 console.log(`Gut: ${gut}, Funde: ${funde.length}`); funde.forEach(f => console.log("  " + f)); await b.close(); process.exit(funde.length ? 1 : 0) })().catch(e => { console.error(e); process.exit(1) });
