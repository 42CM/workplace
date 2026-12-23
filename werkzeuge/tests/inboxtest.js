/* Inbox-Seite mit der Maus: echte Dateien, „Aufräumen“, Vorschläge ändern und übernehmen, per Sprache, Rückgängig. Verglichen wird immer mit dem Ordner.

   node werkzeuge/tests/inboxtest.js <adresse> <arbeitsordner des Teststands> <ergebnisordner>
*/
const {chromium} = require("playwright"), fs = require("fs"), path = require("path"), {execFileSync} = require("child_process");
const [URL_, STAND, OUT] = process.argv.slice(2); if(!OUT){ console.error("Aufruf: node inboxtest.js <adresse> <arbeitsordner> <ergebnisordner>"); process.exit(2) }
const V = path.join(STAND, "vault"), IB = path.join(V, "Inbox"), UP = path.join(IB, "Inbox Upload"); fs.mkdirSync(OUT, {recursive: true});
let p, gut = 0, schlecht = 0; const schlaf = ms => new Promise(r => setTimeout(r, ms)), ordner = () => fs.readdirSync(UP).filter(n => n !== "_to_delete").sort();
const ist = async (was, a, b = true) => { if(JSON.stringify(a) === JSON.stringify(b)){ gut++; console.log("✓ " + was) } else { schlecht++; console.log(`✗ ${was}: ${JSON.stringify(a)} statt ${JSON.stringify(b)}`); await p.screenshot({path: path.join(OUT, `inbox-fehler-${schlecht}.png`)}) } };
const T = s => p.$eval(s, e => e.innerText.replace(/\s+/g, " ").trim()).catch(() => null), da = (n, wo) => fs.existsSync(path.join(V, "Projekte", ...wo.split("/"), "Dokumente", n));
/* Menüzahl, Karte und Ordner müssen immer dasselbe sagen */
const zahlen = async was => { const n = ordner().length, m = await T('#rail [data-arg="eingang"] .bd'), k = await T("#v-eingang .ein .pnl:nth-child(3) .cnt"), t = await T("#v-eingang .bigbar b"); await ist(`${was}: Menü, Karte und Überschrift = Ordner (${n})`, [+(m || 0), +k, /leer/.test(t) ? 0 : +t.match(/\d+/)[0]], [n, n, n]) };
(async () => {
 for(const n of fs.readdirSync(UP)) if(fs.statSync(path.join(UP, n)).isFile()) fs.unlinkSync(path.join(UP, n));
 fs.writeFileSync(path.join(IB, "Brain Dump.md"), "# Brain Dump\n"); fs.writeFileSync(path.join(IB, "Sprachnotizen.md"), "# Sprachnotizen\n");
 execFileSync(process.env.PYTHON || "python3", [path.join(__dirname, "inbox_dateien.py"), UP]); fs.writeFileSync(path.join(UP, "Zeitungsseite.txt"), "Bericht über einen Wettbewerb. Eine Frist wird genannt.");
 const b = await chromium.launch(), js = []; p = await (await b.newContext({viewport: {width: 1500, height: 1100}, locale: "de-DE", deviceScaleFactor: 2})).newPage(); p.on("pageerror", e => js.push(String(e)));
 await p.goto(URL_ + "/"); await p.waitForFunction(() => typeof S !== "undefined" && S && S.eingang); await p.evaluate(() => load(true)); await p.evaluate(() => go("eingang")); await schlaf(600);
 await zahlen("Vorher"); await p.screenshot({path: path.join(OUT, "1-vorher.png")});
 await p.click('#v-eingang .bigbar [data-act="eingang"]');
 await p.waitForFunction(() => S.eingang.upload.length === 3 && Object.keys(S.eingang.vorschlag).length === 3, null, {timeout: 60000}); await schlaf(800);
 await zahlen("Nach dem Aufräumen, ohne Neuladen"); await ist("Überschrift sagt, dass eine Entscheidung fehlt", /3 Sachen brauchen deine Entscheidung/.test(await T("#v-eingang .bigbar b")));
 await ist("Nirgends „Ergebnis vom Aufräumen“", /Ergebnis vom Aufräumen/.test(await T("#v-eingang")), false); await ist("Je Datei ein Vorschlag", await p.$$eval("#ibe .ibk", E => E.map(e => e.dataset.ibk)), ordner());
 await ist("Letzte Läufe nennt die abgelegten Dateien", /Bericht\.pdf abgelegt in Förderantrag › Dokumente/.test(await T("#ibr"))); await p.screenshot({path: path.join(OUT, "2-entscheidung.png"), fullPage: true});
 /* Eingaben überstehen das Auffrischen */
 await p.fill("#ibe .ibk:nth-of-type(1) .ibkw textarea, #ibe .ibk .ibkw textarea", "Leg dazu eine Aufgabe an"); await p.evaluate(() => load()); await schlaf(900); await ist("Eingabe bleibt beim Auffrischen stehen", await p.$eval("#ibe .ibkw textarea", e => e.value), "Leg dazu eine Aufgabe an");
 /* Ziel ändern, Notiz ändern, übernehmen */
 const V1 = '#ibe [data-ibk="Vorlage.pptx"] '; await p.selectOption(V1 + "select", "p:Datenplattform"); await p.click(V1 + "summary"); await p.fill(V1 + "details textarea", "Meine eigene Notiz"); await p.click(V1 + '[data-act="ibJa"]'); await p.waitForFunction(() => S.eingang.upload.length === 2);
 await ist("Geändertes Ziel gilt", da("Vorlage.pptx", "Stadt Musterstadt/Datenplattform")); await ist("Geänderte Notiz steht im Projekt", /Meine eigene Notiz/.test(fs.readFileSync(path.join(V, "Projekte/Stadt Musterstadt/Datenplattform/Datenplattform.md"), "utf8"))); await zahlen("Nach einem Klick");
 /* Sprache: das Mikrofon des Teststands „hört“ diktat.txt */
 const sag = async t => { fs.writeFileSync(path.join(STAND, "diktat.txt"), t); await p.click("#ibe .ibev .micb"); await schlaf(700); await p.click("#ibe .ibev .micb") };
 await sag("Die Zeitungsseite nach Strategie 2030"); await p.waitForFunction(() => S.eingang.upload.length === 1, null, {timeout: 20000}); await ist("Per Sprache in ein anderes Projekt", da("Zeitungsseite.txt", "Landkreis Beispiel/Strategie 2030")); await zahlen("Nach Sprache");
 await p.locator("#toast .undo").last().click(); await p.waitForFunction(() => S.eingang.upload.length === 2, null, {timeout: 20000}); await ist("Rückgängig legt die Datei zurück", ordner(), ["Artikel.pdf", "Zeitungsseite.txt"]); await zahlen("Nach Rückgängig");
 await sag("Alles übernehmen"); await p.waitForFunction(() => !S.eingang.upload.length, null, {timeout: 20000}); await ist("„Alles übernehmen“ leert den Ordner", ordner(), []); await zahlen("Alles übernommen"); await schlaf(300); await p.screenshot({path: path.join(OUT, "3-leer.png"), fullPage: true});
 await p.click('#ibr [data-act="ibZur"]'); await p.waitForFunction(() => S.eingang.upload.length === 1, null, {timeout: 20000}); await zahlen("Rückgängig unter Letzte Läufe"); await p.click('#v-eingang .bigbar [data-act="ibAlle"]'); await p.waitForFunction(() => !S.eingang.upload.length, null, {timeout: 20000}); await zahlen("Großer Knopf übernimmt");
 /* Frage der KI beantworten */
 await p.click('#ibr [data-act="ibFrage"]'); await p.fill("#ibft", "Ja, bitte als Aufgabe"); await p.click('#dlg [data-act="ibFrSave"]'); await schlaf(1500); const tage = execFileSync("grep", ["-rl", "Ja, bitte als Aufgabe", path.join(V, "Tage")], {encoding: "utf8"}).trim(); await ist("Antwort auf die Frage geht als Auftrag hinaus", !!tage);
 await p.evaluate(() => load(true)); await zahlen("Nach vollem Neuladen"); await ist("Keine Fehler in der Oberfläche", js, []);
 await b.close(); console.log(`\n${gut + schlecht} geprüft, ${schlecht} Fehler`); process.exit(schlecht ? 1 : 0) })().catch(async e => { console.log("✗ Abbruch: " + e.message); await p.screenshot({path: path.join(OUT, "inbox-abbruch.png"), fullPage: true}).catch(() => {}); process.exit(1) });
