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
 await p.goto(URL_); await p.waitForSelector("#wiz.on .wlang"); ok(await p.evaluate(() => THEME === "fine" && Glass.look.glass_background === "morning") && !("theme" in (cfg().app || {})), "Neue Installationen beginnen mit „Morgenlicht“ und feinen Symbolen"); await knopf('[data-act="wizNext"]');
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
 await knopf('#rg [data-act="rgEigene"]'); await p.waitForSelector("#wvp"); ok(/Meine Notizen$/.test(await p.inputValue("#wvp")), "Vorgeschlagen ist ein neuer Ordner, nicht das Beispiel");
 await p.fill("#wvp", bsp); await knopf('[data-act="wizNext"]'); await p.waitForSelector("#toast .err"); ok(cfg().vault_path === bsp, "Der Beispielordner wird als eigener Ordner abgelehnt"); await p.waitForSelector("#wvp");
 const eigen = path.join(path.resolve(ORD), "home", "Meine Notizen"); await p.fill("#wvp", eigen); await knopf('[data-act="wizNext"]'); await p.waitForSelector(".wmap"); await knopf('[data-act="wizApply"]'); await p.waitForSelector("#wiz .wok");
 ok(cfg().vault_path === eigen, "Eigener Ordner eingerichtet");
 /* jeder Schritt einmal: ausfüllen, speichern, überspringen, zurückspringen */
 const app = () => cfg().app || {}, auf = n => p.waitForFunction(n => WSTEPS[W.step][0] === n && !W.busyLoad, n), weiter = () => knopf('#wiz .wfoot [data-act="wizNext"]'), schritt = async n => { await auf(n); await p.waitForTimeout(400); await bild("schritt-" + n); const q = await p.evaluate(() => { const b = document.querySelector("#wiz .wbody"), s = document.querySelector("#wiz .wside"); return b.scrollWidth <= b.clientWidth + 1 && s.scrollWidth <= s.clientWidth + 1 }); ok(q, "Schritt " + n + ": nichts läuft seitlich hinaus") };
 await weiter(); await schritt("du"); await weiter(); await p.waitForSelector("#toast .err"); await auf("du"); ok(!app().user_name, "Ohne Namen geht es nur mit „Überspringen“ weiter");
 await p.fill("#wnm", "Alex Beispiel"); await p.fill("#wrl", "Beratung"); await knopf('#wiz .wbody .hbtn[data-act="wizFace"]'); await p.waitForSelector(".ovl.on, #ovl.on"); await bild("avatar"); await p.evaluate(() => dlgClose()); ok(await p.inputValue("#wrl") === "Beratung", "Die Bildauswahl lässt Eingetipptes stehen");
 await weiter(); await schritt("claude"); ok(app().user_name === "Alex Beispiel" && app().user_role === "Beratung" && cfg().self_names.includes("Alex Beispiel"), "Name und Rolle gespeichert"); await weiter(); await schritt("look");
 await knopf('#wiz [data-act="lookSet"][data-arg="icon_set|natur"]'); await p.waitForFunction(() => THEME === "natur"); await p.waitForTimeout(600); ok(app().icon_set === "natur", "Symbole gespeichert"); await bild("schritt-look-natur"); await knopf('#wiz [data-act="lookSet"][data-arg="icon_set|fine"]'); await p.waitForTimeout(600);
 await knopf('#wiz [data-act="lookSet"][data-arg="glass_background|gold"]'); await p.waitForTimeout(600); ok(app().glass_background === "gold", "Hintergrund gespeichert"); await weiter();
 await schritt("rhythm"); await knopf('[data-act="wizEnergyPreset"]'); await p.fill("#wws", "9"); await knopf('[data-act="wizEnergy"][data-arg="20"]'); ok(await p.inputValue("#wws") === "9", "Klicks auf Stunden lassen die Arbeitszeit stehen"); await weiter();
 await schritt("kalender"); ok(cfg().workday_start === 9 && app().energy["20"] === undefined && app().energy["7"] === "h", "Arbeitszeit und Energie gespeichert"); for(const k of ["google", "apple", "nextcloud", "other"]){ await knopf(`[data-act="calApp"][data-arg="${k}"]`); await bild("kalender-" + k) } ok(await p.locator(".calg ol li").count() >= 3, "Anleitung je Kalenderprogramm");
 await p.fill("#wcal", "https://calendar.google.com/calendar/embed?src=x"); await weiter(); await p.waitForSelector("#wiz .werr"); await auf("kalender"); ok(/iCal/.test(await p.innerText("#wiz .werr")), "Falscher Google-Link wird erklärt"); await knopf('[data-act="wizPass"]');
 await schritt("quellen"); ok(!cfg().calendar_url, "Überspringen speichert den falschen Link nicht"); await p.fill("#tp_say", "Ich leite eine Kita in Hannover, 100 km"); await knopf('[data-act="tpRead"]'); ok(/Kita und frühe Bildung/.test(await p.innerText("#wiz .wok")) && /30159 Hannover/.test(await p.innerText("#wiz .wok")), "Ein Satz ergibt Arbeitsfeld und Region"); await bild("quellen-arbeitsfeld");
 await weiter(); await p.waitForSelector("#tp_map"); ok(await p.innerText("#tp_o0") === "100 km", "Umkreis aus dem Satz übernommen"); await p.fill("#tp_plz", "99999"); await p.press("#tp_plz", "Enter"); ok(await p.locator("#wiz .werr").count() === 1, "Unbekannte Postleitzahl wird gemeldet"); await knopf('[data-act="tpState"][data-arg="Bayern"]'); await bild("quellen-region");
 await weiter(); await p.waitForSelector("[data-tpsrc]"); const quellenN = await p.locator("[data-tpsrc]").count(); await p.locator("[data-tpsrc]").first().uncheck(); ok(await p.locator('.tps .on').innerText() === "aus", "Google News ist ab Werk aus"); await bild("quellen-vorschlag"); await weiter();
 await schritt("backup"); const Q = await p.evaluate(() => API("/api/v2/quellen/quellen", {})); ok(Q.terms.region.map(r => r.terms.join()).join("|") === "PLZ 30159 + 100 km|Bundesland Bayern" && Q.terms.themen.length === 3 && !Q.terms.suche.length && Q.sources.items.length === quellenN - 1, "Region, Themen und nur angehakte Quellen eingetragen");
 await p.reload(); await auf("backup"); ok(await p.locator("#wiz.on").count() === 1, "Nach einem Neustart geht der Assistent am selben Schritt weiter");
 const sich = path.join(path.resolve(ORD), "sicher"); fs.mkdirSync(sich, {recursive: true}); await p.fill("#wbd", sich); ok(await p.inputValue("#wbe") === "täglich", "Vorgabe der Sicherung ist täglich"); await p.selectOption("#wbe", "wöchentlich"); await weiter();
 await schritt("more"); ok(app().backup_on && app().backup_dir === sich && app().backup_every === "wöchentlich", "Sicherung eingeschaltet"); const vor = app().prep_auto; await p.locator('[data-arg="prep_auto"]').evaluate(e => e.click()); await p.waitForTimeout(500); ok(!!app().prep_auto !== !!vor, "Schalter im Überblick wirken sofort"); await p.locator('[data-arg="prep_auto"]').evaluate(e => e.click()); await p.waitForTimeout(500);
 const ro = await p.locator('[data-act="wizRoutine"]').first(); const rn = await ro.getAttribute("data-arg"), rv = await ro.isChecked(); await ro.evaluate(e => e.click()); await p.waitForTimeout(500); ok(await p.evaluate(async n => (await API("/api/settings")).routines.find(r => r.name === n).on, rn) === !rv, "Routine umgeschaltet"); await weiter();
 await schritt("fertig"); await p.waitForSelector(".wsum>div"); await bild("schritt-fertig"); ok(await p.locator(".wsum>div").count() === 8 && await p.locator(".wsum .dot:not(.gr)").count() >= 1, "Die Übersicht zeigt, was offen ist"); await knopf('.wsum [data-act="wizGo"][data-arg="9"]'); await auf("kalender"); await p.evaluate(() => ACT.wizGo("13")); await auf("fertig");
 await p.setViewportSize({width: 1000, height: 600}); await p.waitForTimeout(300); await bild("schritt-fertig-klein"); await p.setViewportSize({width: 1440, height: 900});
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
 await knopf('[data-act="tpStep"][data-arg="1"]'); await p.waitForTimeout(300); await bild("englisch-region"); ok(await p.innerText('[data-act="tpState"][data-arg="Bayern"]') === "Bavaria", "Englisch: Die Region Bavaria bleibt als Bayern gespeichert");
 ok(!js.length, "Keine JavaScript-Fehler " + js.join(" | ")); await br.close(); console.log(fehler ? fehler + " Punkte offen" : "Alles in Ordnung"); process.exit(fehler ? 1 : 0) })().catch(e => { console.error(e); process.exit(1) });
