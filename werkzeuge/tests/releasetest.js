// Neuerungen nach einem Update: Fenster beim ersten Öffnen, bleibt bis zum Schließen, danach nur noch über die Einstellungen
// node releasetest.js <url> <arbeitsordner> <ergebnisordner>      (Teststand mit --seen 2.2.0)
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const [URL_, DIR, OUT = "."] = process.argv.slice(2);
let errors = 0; const ok = (n, x, d) => { console.log((x ? "ok     " : "FEHLER ") + n + (x || d == null ? "" : " · " + JSON.stringify(d))); if(!x) errors++ };
const seen = () => JSON.parse(fs.readFileSync(path.join(DIR, "data", "state.json"), "utf-8")).release_seen;
(async () => { fs.mkdirSync(OUT, {recursive: true}); const b = await chromium.launch(), p = await b.newPage({viewport: {width: 1440, height: 900}, locale: "de-DE", timezoneId: "Europe/Berlin"});
 p.on("pageerror", e => ok("Keine JS-Fehler", false, e.message));
 const open = async () => { await p.goto(URL_); await p.waitForFunction(() => { try { return !!S && $("#ldr").classList.contains("off") } catch(e){ return false } }, null, {timeout: 60000}) };
 const win = p.locator("#dlg .relh"), lang = l => p.evaluate(x => API("/api/settings", {app: {lang: x}}), l), shown = () => p.evaluate(() => $("#ovl").classList.contains("on"));
 await open(); await win.waitFor({timeout: 10000}); const version = await p.evaluate(async () => (await API("/api/settings")).version), text = await p.innerText("#dlg");
 ok("Das Fenster nennt die neue und die vorige Fassung", text.includes("Neu in work/place " + version) && text.includes("von 2.2.0 auf " + version), text);
 ok("Übersprungene Fassungen stehen darunter, 2.2.0 nicht", await p.evaluate(() => { const t = $$("#dlg details summary").map(x => x.textContent); return t.includes("Fassung 2.3.0") && !t.includes("Fassung 2.2.0") }));
 ok("Hervorhebungen sind formatiert", !(await p.evaluate(() => $("#dlg").textContent)).includes("**") && await p.locator("#dlg .rel li b").count() > 0);
 await p.screenshot({path: path.join(OUT, "release-de.png")});
 await p.locator("#dlg details summary").first().click(); await p.waitForTimeout(200); ok("Der Knopf bleibt sichtbar", await p.locator('#dlg .bb [data-act="dlgClose"]').isVisible()); await p.screenshot({path: path.join(OUT, "release-open.png")});
 ok("Ungelesen gilt nicht als gesehen", seen() === "2.2.0", seen());
 await lang("en"); await open(); await win.waitFor({timeout: 10000}); await p.waitForTimeout(300); const en = await p.innerText("#dlg");
 ok("Nach dem Neuladen wieder da, auf Englisch", en.includes("New in work/place " + version) && en.includes("Got it") && en.includes("The update from 2.2.0"), en); await p.screenshot({path: path.join(OUT, "release-en.png")});
 await p.click('#dlg .bb [data-act="dlgClose"]'); await p.waitForTimeout(800); ok("Geschlossen heißt gesehen", seen() === version, seen());
 await p.evaluate(() => load(true)); await p.waitForTimeout(1200); ok("Kein zweites Mal in derselben Sitzung", !(await shown()));
 await lang("de"); await open(); await p.waitForTimeout(1200); ok("Kein zweites Mal nach dem Neuladen", !(await shown()));
 await p.evaluate(() => { stTab = "ueber"; go("einstellungen") }); await p.click('[data-act="relNotes"]'); await win.waitFor(); ok("Einstellungen zeigen die letzten zehn Fassungen", await p.locator("#dlg details").count() === 9);
 await p.keyboard.press("Escape"); await p.waitForTimeout(200); ok("Esc schließt", !(await shown()));
 await b.close(); console.log(errors ? errors + " Fehler" : "Alles in Ordnung"); process.exit(errors ? 1 : 0) })().catch(e => { console.error(e); process.exit(1) });
