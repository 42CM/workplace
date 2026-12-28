/* Vorhandene Notizen übernehmen über die Oberfläche: neuer Rechner, fremder Notizordner, Schritt im Einrichtungsassistenten, danach Wiederholung in den Einstellungen.

   python werkzeuge/tests/teststand.py <arbeitsordner> --neu --port 8801
   node werkzeuge/tests/vaultimporttest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
*/
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const [URL_, DIR, OUT = "."] = process.argv.slice(2), VAULT = path.join(path.resolve(DIR), "home", "Notes");
let errors = 0; const ok = (n, x, d) => { console.log((x ? "ok     " : "FEHLER ") + n + (x || d == null ? "" : " · " + JSON.stringify(d))); if(!x) errors++ };
const NOTES = {"Contacts/Musterfrau, Erika.md": "---\ncompany: \"[[Stadt Musterstadt]]\"\nrole: Leitung\nemail: erika@example.org\n---\n", "Contacts/Peter.md": "", "Clients/Muster GmbH.md": "", "Clients/Muster AG.md": "", "Kim Beispiel.md": "---\ntags: [person]\n---\n",
 "03 Projekte/Stadt Musterstadt/Datenplattform/! Datenplattform.md": "---\nstatus: aktiv\n---\n- [ ] Termin abstimmen\n", "03 Projekte/Ohne Kunde.md": "---\nstatus: beauftragt\n---\n", "03 Projekte/Noch eins.md": "---\nstatus: aktiv\n---\n",
 "00 Cockpit/Start.md": "", "01 Daily Notes/2026-12-01.md": "# Tag\n", "02 Inbox/Idee.md": "Idee\n"};
(async () => { fs.mkdirSync(OUT, {recursive: true}); for(const [f, t] of Object.entries(NOTES)){ fs.mkdirSync(path.dirname(path.join(VAULT, f)), {recursive: true}); fs.writeFileSync(path.join(VAULT, f), t) }
 const DBF = path.join(VAULT, "System", "kern.db"), b = await chromium.launch(), p = await b.newPage({viewport: {width: 1280, height: 860}, locale: "de-DE"}); p.setDefaultTimeout(20000); p.on("pageerror", e => ok("Keine JS-Fehler", false, e.message));
 const shot = n => p.screenshot({path: path.join(OUT, n + ".png")}), at = n => p.waitForFunction(n => WSTEPS[W.step][0] === n && !W.busyLoad, n), next = () => p.click('#wiz .wfoot [data-act="wizNext"]'), rows = typ => p.evaluate(typ => API("/api/v3/kern/rows", {typ}).then(r => r.rows.map(x => x.name).sort()), typ), take = () => p.evaluate(() => viTaken().length);
 /* Einrichtung bis zum Schritt */
 await p.goto(URL_); await p.waitForSelector("#wiz.on .wlang"); await next(); await p.waitForSelector(".wwahl"); await p.locator('#wiz [data-act="wizNext"]').first().click(); await p.waitForSelector("#wvp"); await p.fill("#wvp", VAULT); await next(); await p.waitForSelector(".wmap"); await p.click('[data-act="wizApply"]'); await p.waitForSelector("#wiz .wok"); await next();
 await at("du"); await p.waitForSelector("#wnm"); await p.fill("#wnm", "Alex Beispiel"); await next(); await at("claude"); await p.click('[data-act="wizPass"]'); await at("import"); await p.waitForSelector('#wiz [data-act="viLook"]');
 await p.waitForTimeout(1500); ok("Ohne Zustimmung entsteht keine Datenbank", !fs.existsSync(DBF)); await shot("schritt");
 const jump = n => p.evaluate(n => ACT.wizGo(String(WSTEPS.findIndex(x => x[0] === n))), n);
 await jump("fertig"); await at("fertig"); await p.waitForSelector(".wsum>div"); ok("Übersicht zeigt die ausstehende Übernahme als offen", /Vorhandene Notizen\s*noch offen/.test(await p.innerText(".wsum")), await p.innerText(".wsum")); await jump("import"); await at("import"); await p.waitForSelector('#wiz [data-act="viLook"]');
 /* Lesen, ansehen, antworten */
 await p.click('[data-act="viLook"]'); await p.waitForSelector(".vigo"); ok("Lesen legt nichts an", !fs.existsSync(DBF)); const sure = await take(); await shot("vorschlaege");
 ok("Rückfragen zu Kunde, Namen und ähnlichen Einträgen", (await p.$$eval("[data-vis]", L => L.map(x => x.dataset.vis))).filter(x => ["client", "same", "name", "check"].includes(x)).length === 4);
 await p.click('[data-act="viFold"][data-arg="projekt"]'); ok("Quelle steht am Vorschlag", /Quelle:.*! Datenplattform\.md/s.test(await p.innerText('[data-vis="projekt"]')));
 await p.selectOption("#vi_b_client", "@own"); await p.click('[data-vis="same"] [data-v="new"]'); await p.fill("[data-vikey]", "Peter Klein"); await p.keyboard.press("Tab"); await p.waitForTimeout(400); ok("Jede Antwort kommt in die Auswahl", await take() === sure + 4, [sure, await take()]);
 ok("Nichts läuft seitlich hinaus", await p.evaluate(() => { const b = document.querySelector("#wiz .wbody"); return b.scrollWidth <= b.clientWidth + 1 }));
 await p.click('[data-act="viGo"]'); await p.waitForFunction(() => VI.st === "done" || VI.err, null, {timeout: 60000}); const R = await p.evaluate(() => VI.res || VI.err); await shot("ergebnis");
 ok("Sicherung liegt vor", !!R.backup && fs.existsSync(R.backup), R); ok("Bericht nennt die Quellen", /Quelle: Contacts\/Peter\.md/.test(fs.readFileSync(path.join(VAULT, R.report), "utf8")));
 ok("Personen", (await rows("person")).join() === "Erika Musterfrau,Peter Klein", await rows("person")); ok("Projekte", (await rows("projekt")).join() === "Datenplattform,Noch eins,Ohne Kunde", await rows("projekt")); ok("Fremde Notizen sind unverändert", ["Contacts/Peter.md", "Contacts/Musterfrau, Erika.md", "Kim Beispiel.md"].every(f => fs.readFileSync(path.join(VAULT, f), "utf8") === NOTES[f]));
 /* Übersicht am Ende, dann Einstellungen */
 await next(); await at("look"); await jump("fertig"); await at("fertig"); await p.waitForSelector(".wsum>div"); ok("Übersicht nennt die Übernahme", /Vorhandene Notizen\s*übernommen/.test(await p.innerText(".wsum")), await p.innerText(".wsum")); await p.click('[data-act="wizDone"]'); await p.waitForFunction(() => !document.querySelector("#wiz.on"));
 await p.reload(); await p.waitForFunction(() => typeof S !== "undefined" && S && S.app); await p.evaluate(() => { stTab = "db"; DB.view = "ein"; go("einstellungen") }); await p.click('.dbv [data-arg="import"]'); await p.click('[data-act="viLook"]'); await p.waitForSelector(".vigo"); ok("Zweites Lesen schlägt nichts doppelt vor", await take() === 0 && await p.evaluate(() => VI.d.items.length) === 1, await p.evaluate(() => VI.d.items.map(i => i.key)));
 await p.click('[data-vis="check"] [data-act="viTake"]'); await p.waitForTimeout(200); await shot("zweites-lesen"); await p.click('[data-act="viGo"]'); await p.waitForFunction(() => VI.st === "done" || VI.err, null, {timeout: 60000}); await p.waitForTimeout(500); ok("Ergebnis bleibt in den Einstellungen sichtbar", await p.locator("#v-einstellungen .vi .wok").count() === 1); ok("Bestätigte Person ist dazugekommen", (await rows("person")).includes("Kim Beispiel"));
 await p.click('[data-act="viLook"]'); await p.waitForFunction(() => VI.st === "review"); ok("Danach ist alles bekannt", await p.evaluate(() => VI.d.items.length) === 0); await shot("alles-bekannt");
 /* Englisch */
 await p.evaluate(() => ACT.langSet("en")); await p.waitForFunction(() => window.LANG === "en"); await p.waitForFunction(() => S && S.app); await p.evaluate(() => { stTab = "db"; DB.view = "import"; go("einstellungen") }); await p.waitForSelector('[data-act="viLook"]'); await p.waitForTimeout(500); const en = await p.innerText("#v-einstellungen .vi"); ok("Englische Texte", /Read notes/.test(en) && !/Notizen|übernehmen/.test(en), en); await shot("englisch");
 await b.close(); console.log(errors ? errors + " Fehler" : "Alles in Ordnung"); process.exit(errors ? 1 : 0) })().catch(e => { console.error(e); process.exit(2) });
