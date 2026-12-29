// Größe der Oberfläche (ab 2.23.0): Tasten, Mausrad und Regler ändern eine Einstellung. Die Hülle ist hier nur angedeutet (window.pywebview), den Zoom selbst prüft windows.yml.
// node zoomtest.js <url> <arbeitsordner> <ergebnisordner>
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const [URL_, , OUT = "."] = process.argv.slice(2); let errors = 0; const ok = (n, x, d) => { console.log((x ? "ok     " : "FEHLER ") + n + (x || d == null ? "" : " · " + JSON.stringify(d))); if(!x) errors++ };
const until = async (fn, ms = 15000) => { const t = Date.now(); while(Date.now() - t < ms){ try { if(await fn()) return true } catch(_){} await new Promise(r => setTimeout(r, 150)) } return false };
(async () => { fs.mkdirSync(OUT, {recursive: true}); const b = await chromium.launch(), H = {"X-Cockpit": "1"};
 const open = async (shell, url = "/") => { const p = await b.newPage({viewport: {width: 1440, height: 900}, locale: "de-DE"}); p.on("pageerror", e => ok("Keine JS-Fehler", false, e.message)); if(shell) await p.addInitScript(() => { if(window === top) window.pywebview = {} }); await p.goto(URL_ + url); return p };
 const home = async shell => { const p = await open(shell); await p.waitForFunction(() => typeof S !== "undefined" && S && S.app); await p.evaluate(() => $("#wiz").classList.remove("on")); return p };
 const p = await home(true), size = async () => (await (await p.request.get(URL_ + "/api/settings", {headers: H})).json()).app.ui_zoom, is = async (n, w) => ok(n, await until(async () => await size() === w), await size());
 await is("Beginnt bei 100 %", 100);
 await p.keyboard.press("Control++"); await is("Strg +", 110); ok("Meldung nennt die Größe", await until(async () => /Größe 110 %/.test(await p.innerText("#toast"))));
 await p.keyboard.press("Control+-"); await p.keyboard.press("Control+-"); await is("Zweimal Strg −", 90); await p.keyboard.press("Control+0"); await is("Strg+0", 100);
 await p.keyboard.press("Control+NumpadAdd"); await is("Plus auf dem Ziffernblock", 110); await p.keyboard.press("Meta+NumpadSubtract"); await is("Cmd − (Mac)", 100);
 for(let i = 0; i < 8; i++) await p.keyboard.press("Control++"); await is("Höchstens 150 %", 150); await p.keyboard.press("Control+0"); await is("Zurück", 100);
 await p.focus("#q"); await p.keyboard.type("+-0"); ok("Ohne Strg bleiben es Zeichen", await p.inputValue("#q") === "+-0" && await size() === 100); await p.keyboard.press("Control++"); await is("Auch im Textfeld", 110); await p.keyboard.press("Control+0"); await p.fill("#q", ""); await is("Zurück", 100);
 const wheel = (q, y) => q.evaluate(y => { const e = new WheelEvent("wheel", {deltaY: y, ctrlKey: true, bubbles: true, cancelable: true}); document.body.dispatchEvent(e); return e.defaultPrevented }, y);
 ok("Strg und Mausrad", await wheel(p, -100)); await is("Mausrad vergrößert", 110); ok("Spreizen am Touchpad bleibt dem Fenster", !await wheel(p, -4)); await p.waitForTimeout(300); await is("Touchpad ändert nichts", 110);
 /* Regler */
 await p.evaluate(() => { stTab = "look"; go("einstellungen") }); await p.waitForSelector("#s_zoom"); ok("Regler zeigt die Größe", await p.inputValue("#s_zoom") === "110" && await p.innerText("#s_zoomv") === "110 %");
 await p.fill("#s_zoom", "130"); await is("Regler", 130); await p.click('[data-act="uiZoom"][data-arg="out"]'); await is("Knopf Kleiner", 120); await p.keyboard.press("Control++"); ok("Regler folgt den Tasten", await until(async () => await p.inputValue("#s_zoom") === "130" && await p.innerText("#s_zoomv") === "130 %"));
 await p.locator("#s_zoom").scrollIntoViewIfNeeded(); await p.waitForTimeout(500); await p.screenshot({path: path.join(OUT, "zoom-regler.png")}); await p.click('[data-act="uiZoom"][data-arg="reset"]'); await is("Zurücksetzen", 100);
 await p.reload(); await p.waitForFunction(() => typeof S !== "undefined" && S && S.app); await p.evaluate(() => { $("#wiz").classList.remove("on"); go("wp"); WPACT.wpGo("Datenplattform") });
 /* Reiter eines Projekts: eigene Seite im Rahmen, dieselben Tasten */
 await p.waitForSelector('.wptabs [data-arg="board"]'); await p.click('.wptabs [data-arg="board"]');
 let f; await until(() => (f = p.frames().find(x => /embed=1/.test(x.url())))); if(f){ await f.waitForSelector("#page *"); await f.evaluate(() => { document.body.tabIndex = -1; document.body.focus() }); await p.keyboard.press("Control++"); await is("Strg + im Reiter eines Projekts", 110); ok("Die App weiß davon", await until(() => p.evaluate(() => S.app.ui_zoom === 110))) } else ok("Reiter gefunden", false, p.frames().map(x => x.url()));
 const w = await open(true, "/project?name=Datenplattform"); await w.waitForSelector("#page *"); await w.keyboard.press("Control+0"); await is("Projektfenster", 100);
 /* Browser ohne Hülle */
 const q = await home(false); await q.keyboard.press("Control++"); ok("Browser: Mausrad bleibt beim Browser", !await wheel(q, -100)); await q.waitForTimeout(600); await is("Browser ändert die Einstellung nicht", 100); await q.evaluate(() => { stTab = "look"; go("einstellungen") }); ok("Browser: Hinweis statt Regler", await until(async () => /über den Zoom des Browsers/.test(await q.innerText("#v-einstellungen")) && !await q.locator("#s_zoom").count()));
 await b.close(); console.log(errors ? errors + " Fehler" : "Alles in Ordnung"); process.exit(errors ? 1 : 0) })().catch(e => { console.log("ABBRUCH " + e.message); process.exit(1) });
