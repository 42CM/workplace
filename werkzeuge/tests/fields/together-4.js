/* Feldtest Zusammenspiel, Teil 4: Bedienelemente, deren Name erst in der laufenden App entsteht und die deshalb lange in keiner Prüfliste standen:
   Menü am Fokus, zweite Reiterzeile, Zeitblock aus einer Aufgabe, Schalter in den Einstellungen, fehlende Angaben einer Organisation, Pause und Hilfe im Spiel. */
const fs = require("fs"), path = require("path");
(async () => {
const S = await require("./settings-lib.js")("together-4"), {T, page, ok, until, wait, tab, tog, save, val} = S, {click, part} = T, A = (a, g) => `[data-act="${a}"]` + (g === undefined ? "" : `[data-arg="${g}"]`), seen = s => page.locator(s).locator("visible=true").count();

await part("Menü am Fokus: Dokument und Projekt", async () => {
 await T.go("heute"); const x = await page.evaluate(() => { const c = focusCandidates().find(c => c.kind === "task" && c.project); return c && {key: c.key, title: c.title, project: c.project} }); if(!ok("Eine Aufgabe mit Projekt steht an", !!x)) return;
 await page.evaluate(k => ACT.focusPick(k), x.key); ok("Sie ist der Fokus", await until(() => page.evaluate(k => S.focus_ref === k, x.key)));
 await click(".fseg"); await click(".focusm " + A("focusDoc")); ok("Dokument-Fenster nennt die Aufgabe", await until(async () => (await val("aufT") || "").includes(x.title), 20000), await val("aufT")); await page.evaluate(() => dlgCloseNow());
 await click(".fseg"); await click(".focusm " + A("focusProject")); ok("Sprung ins Projekt der Aufgabe", await until(() => page.evaluate(n => PAGE === "wp" && WP.v && WP.v.name === n, x.project), 20000)) });

await part("Zweite Reiterzeile: Personen, Organisationen, Lücken", async () => {
 await T.go("kontakte", "p"); const L = await page.$$eval(".subtabs.row2 " + A("subTab"), L => L.map(e => e.dataset.arg)); ok("Mehrere Reiter", L.length > 1, L);
 for(const a of L.concat(L[0])){ await click(".subtabs.row2 " + A("subTab", a)); const [id, t] = a.split("|"); ok("Reiter " + a, await until(() => page.evaluate(([id, t]) => PAGE === id && KT.tab === t, [id, t])) && await page.locator(".subtabs.row2 " + A("subTab", a) + ".on").count() === 1) } });

await part("Fehlende Angaben einer Organisation: Art, Kürzel, Ort", async () => {
 await T.go("kontakte", "l"); await page.waitForSelector("#gapk"); const id = await page.evaluate(() => { for(const r of document.querySelectorAll(".gapr")) if(["art", "kurz", "ort"].every(f => r.querySelector(`[id^="gp-org-"][data-f="${f}"]`))) return r.dataset.id; return "" }); if(!ok("Eine Organisation mit allen drei Lücken steht da", !!id)) return;
 const F = f => `.gapr[data-id="${id}"] [data-f="${f}"]`, art = await page.$$eval(F("art") + " option", L => L.map(o => o.value).filter(Boolean)); await T.pick(F("art"), art[1]); await T.fill(F("kurz"), "ZZT"); await T.fill(F("ort"), "Musterstadt"); await click(`.gapr[data-id="${id}"] ` + A("gapSave"));
 ok("Alle drei stehen in der Datenbank", await until(async () => { const o = (await T.rows("organisation")).find(o => o.id === id); return o && o.kurz === "ZZT" && o.ort === "Musterstadt" && o.art === art[1] }), (await T.rows("organisation")).find(o => o.id === id)) });

await part("Zeitblock aus einer Aufgabe im Projekt", async () => {
 await T.project("Datenplattform"); await page.evaluate(() => { WP.nxAll = 1; R.wp() }); await click(A("wpNxM")); await click(".wppm " + A("pslot")); ok("Fenster nennt das Projekt", /Zeit einplanen für Datenplattform/.test(await page.innerText("#dlg h3"))); await T.fill("#zbt", "Blockprobe"); await click("#dlg " + A("pslotGo"));
 ok("Der Block steht im Kalender", await until(async () => JSON.stringify(await (await fetch(T.URL + "/api/ui")).json()).includes("Blockprobe"), 15000)) });

await part("Schalter: Start mit Windows, Daily Notes in Ordnern", async () => {
 await T.go("einstellungen", "allg"); await until(() => page.$("#s_auto")); const was = await val("s_auto"); await tog("s_auto", !was); ok("Start mit Windows lässt sich speichern", (await save()).ok);   /* der Teststand hat keinen Autostart, der Wert selbst wird unter Windows geprüft */
 await T.go("einstellungen", "ordner"); if(await page.$("#s_dsub")){ const d = await val("s_dsub"); for(const v of [!d, d]){ await tog("s_dsub", v); ok("Daily Notes in Ordnern speichern", (await save()).ok); ok("Steht in config.json", S.app().daily_subfolders === v) } } });

await part("Spiel: Hilfe, Pause, Dokument, Neustart, nächste Etappe, von vorn", async () => {
 await page.evaluate(async () => { store.set("zr.spiel", {set: "klassik", figur: "frida", grad: "leicht", laut: 0, lauf: {leicht: {frei: 1, funken: 50, seiten: 3, herz: 0, kauf: {}}}, sterne: {leicht: [3]}}); store.set("zr.reise", "karten"); go("analyse"); await anLoad(true) }); await until(() => page.evaluate(() => hvB() && !anLoading), 40000); await page.evaluate(() => zeitreise({art: "reise"})); await until(() => page.evaluate(() => window.ZR && ZR.stand().da), 40000); await click("#zrsp"); await until(() => page.evaluate(() => window.SPIEL && !!SPIEL.offen()), 30000);
 const state = () => page.evaluate(() => SPIEL.stand().zust), run = () => until(async () => await state() === "lauf"), x = () => page.evaluate(() => SPIEL.lauf().h.x);
 await click("#sp [data-hilfe]"); ok("Hilfe ist offen", /Leertaste/.test(await page.innerText("#sphilfe"))); await T.shot("hilfe"); await click("#sp [data-hilfe]"); ok("Hilfe ist wieder zu", !await seen("#sphilfe"));
 await click('#sp [data-etappe="0"]'); await click("#sp [data-los]"); ok("Etappe läuft", await run()); await click("#sp [data-pause]"); ok("Pause", await state() === "pause", await state()); await click("#sp [data-fort]"); ok("Weiterlaufen", await run());
 await click("#spr [data-tarn]"); ok("Dokument verdeckt das Spiel", await seen("#spd") === 1); await click("#spd [data-dz]"); ok("Zurück aus dem Dokument", !await seen("#spd")); if(await state() === "lauf") await click("#sp [data-pause]");
 await click("#sp [data-fort]"); await page.evaluate(() => { SPIEL.lauf().h.x += 400 }); const far = await x(); await click("#sp [data-pause]"); await click("#sp [data-nochmal]"); ok("Neu gestartet beginnt vorn", await run() && await x() < far, [far, await x()]);
 await page.evaluate(() => { const g = SPIEL.lauf(); g.schl = 3; g.L.fe.length = 0; g.h.x = g.L.ziel.x - 200; g.h.y = g.L.ziel.y; g.h.vy = 0 }); await page.keyboard.down("ArrowRight"); await until(() => seen("#sp [data-weiter]"), 25000); await page.keyboard.up("ArrowRight"); await click("#sp [data-weiter]"); ok("Die nächste Etappe läuft", await run() && await page.evaluate(() => SPIEL.lauf().nr) === 1, await page.evaluate(() => [SPIEL.stand().zust, SPIEL.lauf().nr]));
 await click("#sp [data-pause]"); await click("#sp [data-menue]"); await click("#sp [data-neu]"); await wait(400); if(await seen("#sp [data-neu]")) await click("#sp [data-neu]"); ok("Von vorn: Fortschritt ist zurückgesetzt", await until(() => page.evaluate(() => { const l = (store.get("zr.spiel", {}).lauf || {}).leicht || {}; return !l.frei && !l.funken })), await page.evaluate(() => store.get("zr.spiel", {}).lauf));
 await page.evaluate(() => { SPIEL.zu(); ZR.zu() }) });
await T.end() })();
