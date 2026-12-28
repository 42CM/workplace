/* Fenster „Aufgaben ordnen“ mit den Hinweisen aus Notizen, eigene Veranstaltungen und die Knöpfe der Datenprüfung für Aufgaben, deren Zeile fehlt (ab 2.7.0)

   node werkzeuge/tests/taskordertest.js <adresse> <arbeitsordner des Teststands> <ergebnisordner>

   Nur gegen einen frischen Teststand. Verglichen wird mit den Antworten des Servers und mit den Notizen auf der Platte. */
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const [URL_, STAND, OUT] = process.argv.slice(2); if(!OUT){ console.error("Aufruf: node taskordertest.js <adresse> <arbeitsordner> <ergebnisordner>"); process.exit(2) }
fs.mkdirSync(OUT, {recursive: true}); const V = path.join(STAND, "vault");
let errors = 0; const ok = (n, x, d) => { console.log((x ? "ok     " : "FEHLER ") + n + (x || d == null ? "" : " · " + JSON.stringify(d))); if(!x) errors++ };
const wait = ms => new Promise(r => setTimeout(r, ms)), until = async (fn, ms = 20000) => { const t = Date.now(); while(Date.now() - t < ms){ try { if(await fn()) return true } catch(_){} await wait(200) } return false };

(async () => { const b = await chromium.launch(), p = await (await b.newContext({viewport: {width: 1500, height: 1000}, locale: "de-DE", timezoneId: "Europe/Berlin"})).newPage(); p.setDefaultTimeout(12000); p.on("pageerror", e => ok("Keine JS-Fehler", false, e.message));
 await p.goto(URL_); await p.waitForFunction(() => { try { return !!S && document.querySelector("#ldr").classList.contains("off") } catch(_){ return false } }, null, {timeout: 40000}); await p.evaluate(() => { document.querySelector("#wiz").classList.remove("on"); dlgCloseNow() });
 const api = (url, body) => p.evaluate(([u, x]) => API(u, x), [url, body]), all = async () => (await api("/api/v3/kern/rows", {typ: "aufgabe"})).rows.filter(r => !r.geloescht), tasks = async word => (await all()).filter(r => r.text.includes(word));
 const make = text => api("/api/v3/kern/do", {op: "save", typ: "aufgabe", data: {text}}), closed = () => until(() => p.evaluate(() => !document.querySelector("#ovl").classList.contains("on")));

 /* Doppelte zusammenlegen, zurücknehmen, als verschieden merken */
 await make("Musterheft Nordlicht bestellen"); await make("Musterheft Nordlicht bestellen"); await make("Blaues Regal aufbauen");
 const pair = p.locator(".tms", {hasText: "Nordlicht"}), tab = t => p.evaluate(t => { TM.tab = t; TM.more = 1; tmDraw() }, t);
 await p.evaluate(() => ACT.tmOpen()); await p.waitForSelector("#tmbox"); await p.click('#dlg [data-act="tmTab"][data-arg="s"]'); ok("Doppelte Aufgabe wird genannt", await pair.count() === 1);
 await pair.locator('[data-act="tmMerge"]').click(); ok("Zusammengelegt: eine bleibt", await until(async () => (await tasks("Nordlicht")).length === 1)); ok("Das Paar ist aus der Liste", await until(async () => await pair.count() === 0));
 await p.locator("#toast button.undo").last().click(); ok("Rückgängig: wieder zwei", await until(async () => (await tasks("Nordlicht")).length === 2)); ok("Das Paar steht wieder da", await until(async () => { await tab("s"); return await pair.count() === 1 }));
 await pair.locator('[data-act="tmDiff"]').click(); ok("„Verschiedene Aufgaben“ fragt nicht noch einmal", await until(async () => await pair.count() === 0) && !(await api("/api/v3/tasks/match", {op: "view"})).same.some(x => x.keep.text.includes("Nordlicht"))); ok("Beide Aufgaben bleiben", (await tasks("Nordlicht")).length === 2);

 /* Projekt zuordnen, ausdrücklich keinem Projekt zuordnen */
 await tab("p"); const [shelf] = await tasks("Blaues Regal"), [book] = await tasks("Nordlicht");
 while(await p.locator("#tmbox [data-tm]:checked").count()) await p.locator("#tmbox [data-tm]:checked").first().uncheck();
 ok("Ohne Haken lässt sich nichts zuordnen", await p.isDisabled("#tmgo"));
 await p.selectOption(`[data-tmsel="${shelf.nr}"]`, {index: 2}); await p.selectOption(`[data-tmsel="${book.nr}"]`, "-"); ok("Die Wahl setzt den Haken und zählt mit", await p.isChecked(`[data-tm="${shelf.nr}"]`) && /^2 /.test(await p.innerText("#tmgo")), await p.innerText("#tmgo"));
 await p.screenshot({path: path.join(OUT, "aufgaben-ordnen.png")}); await p.click("#tmgo"); ok("Projekt steht an der Aufgabe", await until(async () => !!(await tasks("Blaues Regal"))[0].projekt)); ok("Beide sind aus der Liste", await until(async () => !(await api("/api/v3/tasks/match", {op: "view"})).projects.some(x => [shelf.nr, book.nr].includes(x.tid))));
 await p.evaluate(() => dlgCloseNow());

 /* Aus Notizen: Zeilen von außerhalb sind Vorschläge, der Editor von work/place ist eine Eingabe */
 { const host = (await all()).find(r => r.status === "offen" && /^Projekte/.test(r.pfad || "")), f = path.join(V, host.pfad), read = () => fs.readFileSync(f, "utf8"), project = f.split(path.sep).pop().replace(/\.md$/, "");
  const outside = (file, text) => { fs.mkdirSync(path.dirname(file), {recursive: true}); fs.writeFileSync(file, text); const t = Date.now() / 1000 - 90; fs.utimesSync(file, t, t) }, notes = async () => (await api("/api/v3/tasks/match", {op: "view"})).notes, row = w => p.locator(".tms", {hasText: w});
  outside(f, read() + "\n- [ ] Von außen notiert 📅 2027-04-09\n- [ ] Von außen verworfen\n"); const day = await p.evaluate(() => TODAY);
  const daily = (await all()).map(r => r.pfad || "").find(x => /\d{4}-\d{2}-\d{2}\.md$/.test(x)), top = daily.split("/")[0]; outside(path.join(V, top, day.slice(0, 4), day.slice(0, 7), day + " Zusatz.md"), `# Zusatz\n\n## Unklar (bitte prüfen)\n\n- In work/place eintragen: [[${project}]], Ziel: Leitfaden bis Juni 2027\n`);
  ok("Drei Hinweise aus Notizen", await until(async () => (await notes()).filter(x => /Von außen|Leitfaden bis Juni/.test(x.text)).length === 3), (await notes()).map(x => x.text)); ok("Daraus ist noch keine Aufgabe geworden", !(await tasks("Von außen")).length);
  await p.evaluate(() => ACT.tmOpen()); ok("Der Reiter „Aus Notizen“ steht vorn", await until(async () => await row("Von außen notiert").count() === 1)); await p.screenshot({path: path.join(OUT, "aus-notizen.png")});
  await row("Von außen notiert").locator('[data-act="tmNote"]').click(); ok("Übernommen mit Frist", await until(async () => { const [t] = await tasks("Von außen notiert"); return t && t.frist === "2027-04-09" && read().includes("🆔 " + t.nr) }));
  await until(async () => await row("Von außen notiert").count() === 0); await row("Von außen verworfen").locator('[data-act="tmNoteNo"]').click(); ok("Abgelehnt kommt nicht wieder", await until(async () => !(await notes()).some(x => x.text.includes("verworfen"))) && !(await tasks("verworfen")).length);
  await row("Leitfaden bis Juni").locator('[data-act="tmNote"]').click(); ok("Das Ziel steht in der Projektnotiz", await until(() => read().split("Leitfaden bis Juni 2027").length > 1)); ok("Der Hinweis ist erledigt", await until(async () => !(await notes()).some(x => x.text.includes("Leitfaden bis Juni")))); await p.evaluate(() => dlgCloseNow());
  outside(f, read() + "\n- [ ] Sammelzeile eins\n- [ ] Sammelzeile zwei\n"); outside(path.join(V, top, day.slice(0, 4), day.slice(0, 7), day + " Zusatz.md"), `# Zusatz\n\n## Unklar (bitte prüfen)\n\n- In work/place eintragen: [[${project}]], Beteiligte: Erika Musterfrau\n`); await until(async () => (await notes()).filter(x => /Sammelzeile|Erika/.test(x.text)).length === 3); await p.evaluate(() => ACT.tmOpen());
  await p.locator('[data-act="tmNoteAll"]').click(); ok("Alle Aufgaben auf einmal übernommen", await until(async () => (await tasks("Sammelzeile")).length === 2)); await until(async () => await row("Sammelzeile").count() === 0);
  await row("Erika Musterfrau").locator('[data-act="tmNoteGo"]').click(); ok("„Projekt öffnen“ führt zur Projektseite", await until(async () => await p.evaluate(x => !document.querySelector("#ovl.on") && !!document.querySelector("#v-wp.on") && document.querySelector("#v-wp").innerText.includes(x), project)));
  const n = await api("/api/v2/note/read", {path: host.pfad}).catch(() => null); if(n && n.text){ await api("/api/v2/note/save", {path: host.pfad, text: n.text + "\n- [ ] Im Editor geschrieben\n", mtime: n.mtime}); ok("Zeile aus dem Editor wird ohne Nachfrage zur Aufgabe", await until(async () => (await tasks("Im Editor geschrieben")).length === 1, 60000)) } else ok("Notiz lesen", false, n);
 }

 /* Eigene Veranstaltung */
 const events = async () => (await p.evaluate(async () => { const U = await (await fetch("/api/ui")).json(); return (U.evAll || []).concat(U.evUndated || []) })).filter(e => JSON.stringify(e).includes("Fachtag Nordlicht")), edit = id => p.evaluate(id => ACT.evEdit(id), id);
 await p.evaluate(() => go("events")); await edit(""); await p.fill("#ev_title", "Fachtag Nordlicht"); await p.fill("#ev_starts_on", "2027-03-10"); await p.fill("#ev_place", "Musterstadt"); await p.selectOption("#ev_status", "geplant"); await p.click('#dlg [data-act="evSave"]');
 ok("Veranstaltung eingetragen", await until(async () => (await events()).length === 1)); const ev = (await events())[0] || {}; await until(() => p.evaluate(id => (S.evAll || []).some(x => x.id === id), ev.id)); await closed();
 await edit(ev.id); ok("Das Fenster zeigt die Angaben", await p.inputValue("#ev_place") === "Musterstadt" && await p.inputValue("#ev_status") === "geplant"); await p.fill("#ev_place", "Beispielstadt"); await p.click('#dlg [data-act="evSave"]');
 ok("Ort geändert, kein zweiter Eintrag", await until(async () => { const L = await events(); return L.length === 1 && JSON.stringify(L[0]).includes("Beispielstadt") })); await closed();
 await edit(ev.id); await p.click('#dlg [data-act="evDel"]'); ok("Gelöscht", await until(async () => !(await events()).length)); await p.locator("#toast button.undo").last().click(); ok("Rückgängig: wieder da", await until(async () => (await events()).length === 1));

 /* Die Zeile einer Aufgabe fehlt in ihrer Notiz */
 const fix = (tid, keep) => p.locator(`button[data-act="pfFix"][data-arg*='"${tid}"'][data-arg*='"${keep}"']`), show = async tid => { for(let i = 0; i < 8; i++){ await p.evaluate(() => WPACT.pfLines()); if(await until(() => fix(tid, "task").count(), 3000)) return true } return false };
 const one = (await all()).find(r => r.status === "offen" && /^Projekte/.test(r.pfad || "")), f = path.join(V, one.pfad), lines = () => fs.readFileSync(f, "utf8").split("\n"), own = l => l.includes("🆔 " + one.nr);
 const cut = () => fs.writeFileSync(f, lines().filter(l => !own(l)).join("\n"));
 cut(); ok("Fehlende Zeile steht in der Prüfung", await show(one.nr)); ok("Die Knöpfe sagen, was sie tun", await fix(one.nr, "task").innerText() === "Zeile wieder einfügen" && await fix(one.nr, "note").innerText() === "Aufgabe löschen"); await p.screenshot({path: path.join(OUT, "pruefung-zeile-fehlt.png")});
 await fix(one.nr, "task").click(); ok("Zeile ist wieder in der Notiz", await until(() => lines().some(own)));
 cut(); await show(one.nr); await fix(one.nr, "note").click(); ok("Aufgabe liegt im Papierkorb", await until(async () => !(await all()).some(r => r.nr === one.nr)));
 console.log(errors ? errors + " Fehler" : "Alles in Ordnung"); await b.close(); process.exit(errors ? 1 : 0) })().catch(e => { console.log("ABBRUCH " + e.message); process.exit(2) });
