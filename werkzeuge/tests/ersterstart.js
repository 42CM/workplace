/* Erster Start: Assistent ohne eingerichteten Ordner, Beispiel anlegen, Rundgang durch alle Stationen, danach eigener Ordner und zurück.

   python werkzeuge/tests/teststand.py <arbeitsordner> --neu --port 8801
   node werkzeuge/tests/ersterstart.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
*/
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const [URL_, ORD, OUT] = process.argv.slice(2);
if(!URL_ || !ORD || !OUT){ console.error("Aufruf: node ersterstart.js <adresse> <arbeitsordner> <ergebnisordner>"); process.exit(2) }
fs.mkdirSync(OUT, {recursive: true});
let fehler = 0; const ok = (b, t) => { console.log((b ? "ok   " : "FEHLT ") + t); if(!b) fehler++ };
const cfg = () => JSON.parse(fs.readFileSync(path.join(ORD, "data", "config.json"), "utf-8"));
(async () => {
 const br = await chromium.launch(), p = await br.newPage({viewport: {width: 1440, height: 900}, locale: "de-DE"}); p.setDefaultTimeout(12000);
 const js = []; p.on("pageerror", e => js.push(e.message));
 const bild = n => p.screenshot({path: path.join(OUT, n + ".png")}), knopf = a => p.click(a), da = () => p.waitForFunction(() => { try { return !!S && document.querySelector("#ldr").classList.contains("off") } catch(e){ return false } });
 await p.goto(URL_); await p.waitForSelector("#wiz.on .wlang"); await knopf('[data-act="wizNext"]');
 await p.waitForSelector(".wwahl"); await bild("01-wahl"); ok(await p.locator(".wwahl button.emp").count() === 1, "Das Beispiel ist empfohlen, wenn noch kein Ordner da ist");
 await knopf('[data-act="wizBsp"]'); await p.waitForSelector("#rg"); await da();
 const bsp = cfg().vault_path; ok(fs.existsSync(path.join(bsp, "System", "beispiel.json")), "Beispielordner angelegt und aktiv"); ok(!await p.locator("#wiz.on").count(), "Der Assistent ist zu"); ok(await p.locator("#bsp").count() === 1, "Die Leiste sagt, dass die Daten erfunden sind");
 const n = await p.evaluate(() => RGS.length);
 for(let i = 0; i < n; i++){
  await p.waitForFunction(i => RG.n === i, i); await p.waitForTimeout(1300); await bild("station-" + (i + 1));
  const L = await p.evaluate(() => { const k = document.querySelector("#rg").getBoundingClientRect(), z = document.querySelector("#rgz"), q = typeof RGS[RG.n].z === "function" ? RGS[RG.n].z() : RGS[RG.n].z, v = document.querySelector(".view.on"); return {im: k.top >= 0 && k.left >= 0 && k.right <= innerWidth && k.bottom <= innerHeight, ziel: !q || !!z, voll: v.innerText.trim().length > 60} });
  ok(L.im && L.ziel && L.voll, `Station ${i + 1}: Karte sichtbar, Stelle markiert, Seite gefüllt`);
  if(i === 2){ await knopf('[data-act="rgSatz"]'); await p.waitForFunction(() => S.eingang.braindump.length === 3); ok(true, "Der Beispielsatz liegt in der Inbox") } else if(i < n - 1) await knopf(`#rg [data-act="rgGo"][data-arg="${i + 1}"]`) }
 await p.reload(); await da(); await p.waitForSelector("#rg"); ok(await p.evaluate(() => RG.n) === n - 1, "Nach dem Neuladen geht der Rundgang an derselben Station weiter");
 /* eigener Ordner */
 await knopf('#rg [data-act="rgEigene"]'); await p.waitForSelector("#wvp"); ok(await p.inputValue("#wvp") === "", "Der Beispielordner ist nicht als eigener Ordner vorgeschlagen");
 await p.fill("#wvp", bsp); await knopf('[data-act="wizNext"]'); await p.waitForSelector("#toast .err"); ok(cfg().vault_path === bsp, "Der Beispielordner wird als eigener Ordner abgelehnt"); await p.waitForSelector("#wvp");
 const eigen = path.join(path.resolve(ORD), "home", "Meine Notizen"); await p.fill("#wvp", eigen); await knopf('[data-act="wizNext"]'); await p.waitForSelector(".wmap"); await knopf('[data-act="wizApply"]'); await p.waitForSelector("#wiz .wok");
 ok(cfg().vault_path === eigen, "Eigener Ordner eingerichtet");
 for(let i = 0; i < 9 && !await p.locator('[data-act="wizDone"]').count(); i++){ if(await p.locator("#wnm").count()) await p.fill("#wnm", "Alex Beispiel"); await knopf('[data-act="wizNext"]'); await p.waitForTimeout(500) }
 await knopf('[data-act="wizDone"]'); await p.waitForTimeout(1500); await da(); await bild("eigener-ordner");
 ok(!await p.locator("#bsp").count() && !await p.locator("#rg").count(), "Eigener Ordner ohne Leiste und ohne Rundgang");
 ok(!/Muster Logistik|Birken/.test(await p.evaluate(() => JSON.stringify(S))), "Keine erfundenen Daten im eigenen Ordner");
 await p.evaluate(() => go("pstat")); await p.waitForSelector('#v-pstat [data-act="wpNewProj"]'); await p.evaluate(() => go("kunden")); await p.waitForSelector('#v-kunden [data-act="wpNewKunde"]'); ok(true, "Leere Seiten Projektstatus und Kunden führen zum ersten Eintrag");
 /* noch einmal ansehen und zurück */
 await p.evaluate(() => ACT.rgStart()); await p.waitForSelector("#bsp"); await da(); ok(cfg().vault_path === bsp, "Das vorhandene Beispiel wird weiterverwendet");
 await knopf('#bsp [data-act="rgEigene"]'); await p.waitForFunction(() => !document.querySelector("#bsp")); await da(); ok(cfg().vault_path === eigen, "Zurück zu den eigenen Notizen mit einem Klick");
 /* Auf Englisch dürfen Auswahllisten ihre gespeicherten Werte nicht mit übersetzen (Region, Sicherung) */
 await p.evaluate(() => ACT.langSet("en")); await p.waitForFunction(() => window.LANG === "en"); await da();
 await p.evaluate(async () => { await wizOpen(); W.step = WSTEPS.findIndex(x => x[0] === "quellen"); wizR() }); await p.waitForTimeout(400);
 const O = await p.evaluate(() => [...document.querySelectorAll("#wiz option")].map(o => [o.text, o.value])); await bild("englisch-region"); ok(O.some(o => o[0] === "Bavaria" && o[1] === "Bayern"), "Englisch: Die Region Bavaria wird als Bayern gespeichert");
 ok(!js.length, "Keine JavaScript-Fehler " + js.join(" | ")); await br.close(); console.log(fehler ? fehler + " Punkte offen" : "Alles in Ordnung"); process.exit(fehler ? 1 : 0) })().catch(e => { console.error(e); process.exit(1) });
