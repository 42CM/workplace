/* Einstellungen › Datenbank und Fenster „Aufgaben ordnen“: Funde und Vorschläge in einem Zug abarbeiten, ohne dass die Ansicht verschwindet (ab 2.28.1)

   node werkzeuge/tests/checkbatchtest.js <adresse> <arbeitsordner des Teststands> <ergebnisordner>

   Nur gegen einen frischen Teststand. Die Prüfung antwortet hier absichtlich erst nach sechs Sekunden, wie in einem großen Vault. */
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const [URL_, STAND, OUT] = process.argv.slice(2); if(!OUT){ console.error("Aufruf: node checkbatchtest.js <adresse> <arbeitsordner> <ergebnisordner>"); process.exit(2) }
fs.mkdirSync(OUT, {recursive: true}); const V = path.join(STAND, "vault");
let errors = 0; const ok = (n, x, d) => { console.log((x ? "ok     " : "FEHLER ") + n + (x || d == null ? "" : " · " + JSON.stringify(d))); if(!x) errors++ };
const wait = ms => new Promise(r => setTimeout(r, ms)), until = async (fn, ms = 20000) => { const t = Date.now(); while(Date.now() - t < ms){ try { if(await fn()) return true } catch(_){} await wait(100) } return false };

(async () => { const b = await chromium.launch(), p = await (await b.newContext({viewport: {width: 1500, height: 900}, locale: "de-DE", timezoneId: "Europe/Berlin"})).newPage(); p.setDefaultTimeout(12000); p.on("pageerror", e => ok("Keine JS-Fehler", false, e.message));
 await p.goto(URL_); await p.waitForFunction(() => { try { return !!S && document.querySelector("#ldr").classList.contains("off") } catch(_){ return false } }, null, {timeout: 40000}); await p.evaluate(() => { document.querySelector("#wiz").classList.remove("on"); dlgCloseNow() });
 const api = (url, body) => p.evaluate(([u, x]) => API(u, x), [url, body]), rows = async typ => (await api("/api/v3/kern/rows", {typ})).rows, tasks = async w => (await rows("aufgabe")).filter(r => r.text.includes(w) && !r.geloescht);

 /* Zwölf Aufgaben, deren Zeilen außerhalb von work/place verschwinden */
 for(let i = 1; i <= 12; i++) await api("/api/v3/kern/do", {op: "save", typ: "aufgabe", data: {text: `Stapelprobe ${String(i).padStart(2, "0")}`}});
 const T = (await tasks("Stapelprobe")).sort((a, b) => a.text.localeCompare(b.text)), f = path.join(V, T[0].pfad); ok("Zwölf Aufgaben angelegt", T.length === 12 && T.every(t => t.pfad === T[0].pfad), T);
 fs.writeFileSync(f, fs.readFileSync(f, "utf8").split("\n").filter(z => !z.includes("Stapelprobe")).join("\n")); const past = Date.now() / 1000 - 90; fs.utimesSync(f, past, past);

 let checks = 0; await p.route("**/api/v3/pruefung", async r => { checks++; await wait(6000); await r.continue() });
 await p.evaluate(() => WPACT.pfLines()); const btn = (t, keep) => p.locator(`#v-pruef button[data-act="pfFix"][data-arg*='"${t.nr}"'][data-arg*='"${keep}"']`), row = t => p.locator("#v-pruef .pfi", {hasText: t.text});
 ok("Alle zwölf Funde stehen da", await until(async () => await p.locator("#v-pruef .pfi", {hasText: "Stapelprobe"}).count() === 12, 60000));
 /* Ab hier schreibt die Seite mit, ob die Liste je leer war */
 await p.evaluate(() => { window.BLANK = 0; new MutationObserver(() => { const v = document.querySelector("#v-pruef"); if(!v || !v.querySelector(".pfi") || /Lade die Datenbank|Prüfe die Daten/.test(document.querySelector("#v-einstellungen").textContent)) window.BLANK++ }).observe(document.querySelector("#v-einstellungen"), {childList: true, subtree: true}) });
 await p.evaluate(() => { const v = document.querySelector("#v-einstellungen"); v.scrollTop = 120 }); const y = await p.evaluate(() => document.querySelector("#v-einstellungen").scrollTop), c0 = checks, n0 = +(await p.innerText("#dbpn"));

 let slow = 0; for(const t of T.slice(0, 6)){ await btn(t, "note").click(); const s = Date.now(); if(!await until(async () => !await row(t).count(), 1000)) slow++; slow = Math.max(slow, Date.now() - s > 1000 ? 1 : 0); await wait(500) }      // nächster Klick auf eine andere Zeile, nicht als Doppelklick gewertet
 ok("Sechs Funde nacheinander angeklickt, jeder ist sofort weg", !slow); ok("Währenddessen lief keine neue Prüfung", checks === c0, checks - c0); ok("Die Zahl am Reiter zählt mit", +(await p.innerText("#dbpn")) === n0 - 6, await p.innerText("#dbpn"));
 ok("Die Aufgaben sind gelöscht", await until(async () => (await tasks("Stapelprobe")).length === 6)); await p.screenshot({path: path.join(OUT, "in-einem-zug.png")});
 ok("Danach prüft work/place im Hintergrund", await until(async () => checks === c0 + 1 && /prüft im Hintergrund nach/.test(await p.innerText("#dbck")), 15000), checks - c0);

 /* Weiterarbeiten, während die Prüfung läuft: Ihre Antwort kennt diesen Schritt noch nicht */
 await btn(T[6], "note").click(); ok("Klick während der Prüfung wirkt sofort", await until(async () => !await row(T[6]).count(), 1000)); let back = false;
 await until(async () => { if(await row(T[6]).count()) back = true; return checks >= c0 + 2 && await p.evaluate(() => !PF.busy && !PF.tm) }, 40000); ok("Der Fund taucht nicht wieder auf", !back && !await row(T[6]).count());
 ok("Offene Funde stehen noch da", await p.locator("#v-pruef .pfi", {hasText: "Stapelprobe"}).count() === 5); ok("Die Ansicht war nie leer", await p.evaluate(() => window.BLANK) === 0, await p.evaluate(() => window.BLANK)); ok("Die Seite ist nicht gesprungen", await p.evaluate(y => { const v = document.querySelector("#v-einstellungen"); return Math.abs(v.scrollTop - Math.min(y, v.scrollHeight - v.clientHeight)) < 3 }, y), [y, await p.evaluate(() => document.querySelector("#v-einstellungen").scrollTop)]);

 /* Ein Schritt scheitert: Der Fund steht wieder da */
 await p.route("**/api/v3/check/fix", r => r.abort()); await btn(T[7], "note").click(); ok("Gescheiterter Schritt: Meldung und Fund wieder da", await until(async () => await p.locator("#toast .err").count() > 0 && await row(T[7]).count() === 1, 8000)); await p.unroute("**/api/v3/check/fix"); ok("Die Aufgabe ist unverändert", (await tasks(T[7].text)).length === 1);

 /* Über „Bearbeiten“ gelöst */
 { const x = await p.evaluate(() => { const i = PF.d.issues.find(i => i.tun && i.tun.op === "eintrag" && i.tun.typ === "person"); return i && pfKey(i) }); await p.evaluate(() => WPACT.pfF("alle"));
  if(!x) ok("Fund mit „Bearbeiten“ vorhanden", false); else { const r = () => p.evaluateHandle(k => [...document.querySelectorAll("#v-pruef .pfi")].find(e => e.dataset.k === k), x); await (await r()).evaluate(e => e.querySelector('[data-act="dbOpen"]').click()); await p.waitForSelector("#ktf"); await p.fill("#ktf", "Probe Funktion"); await p.click('#dlg .bigbtn');
   ok("Nach dem Speichern bleibt die Liste, der Fund ist gekennzeichnet", await until(async () => await p.evaluate(k => { const e = [...document.querySelectorAll("#v-pruef .pfi")].find(e => e.dataset.k === k); return !!e && e.classList.contains("wait") }, x), 5000)); await p.screenshot({path: path.join(OUT, "bearbeitet.png")});
   ok("Nachgeprüft: Kennzeichen weg", await until(async () => !await p.locator("#v-pruef .pfi.wait").count(), 40000)); ok("Auch hier war die Ansicht nie leer", await p.evaluate(() => window.BLANK) === 0) } }

 /* Einträge: Löschen lässt die Tabelle stehen */
 await p.evaluate(() => { WPACT.dbView("ein"); WPACT.dbTyp("aufgabe") }); await p.waitForSelector('.dbw [data-act="dbDel"]'); await p.evaluate(() => { document.querySelector('[data-keep="db"]').scrollTop = 150; window.GAP2 = 0; new MutationObserver(() => { if(!document.querySelector('.dbw [data-act="dbDel"]')) window.GAP2++ }).observe(document.querySelector("#v-einstellungen"), {childList: true, subtree: true}) }); const top = await p.evaluate(() => document.querySelector('[data-keep="db"]').scrollTop);
 const del = T[8]; await p.evaluate(nr => document.querySelector(`[data-act="dbDel"][data-arg="${nr}"]`).click(), del.id || del.nr); ok("Gelöschter Eintrag ist aus der Tabelle", await until(async () => !await p.locator(`[data-act="dbDel"][data-arg="${del.id || del.nr}"]`).count(), 4000)); await wait(6000);
 ok("Tabelle war nie weg und steht an derselben Stelle", await p.evaluate(() => window.GAP2) === 0 && top > 0 && Math.abs(await p.evaluate(() => document.querySelector('[data-keep="db"]').scrollTop) - top) < 3, [await p.evaluate(() => window.GAP2), top, await p.evaluate(() => document.querySelector('[data-keep="db"]').scrollTop)]);
 await p.locator("#toast button.undo").last().click(); ok("Rückgängig holt ihn zurück", await until(async () => await p.locator(`[data-act="dbDel"][data-arg="${del.id || del.nr}"]`).count() === 1));
 /* „Aufgaben ordnen“: zusammenlegen, ablehnen und zuordnen, während die Liste sechs Sekunden zum Laden braucht */
 const W = ["Leihgeräte Turnhalle zurückbringen", "Rasenmäher Vereinsheim reparieren", "Kaffeemaschine Teeküche entkalken", "Schaukasten Rathausplatz beschriften"];
 for(const w of W) for(let i = 0; i < 2; i++) await api("/api/v3/kern/do", {op: "save", typ: "aufgabe", data: {text: w}});
 const proj = (await rows("projekt")).find(x => x.kunde), org = (await rows("organisation")).find(o => o.name === String(proj.kunde)); await p.evaluate(() => ACT.tmOpen()); await p.waitForSelector("#tmbox");
 let views = 0; await p.route("**/api/v3/tasks/match", async r => { if(JSON.parse(r.request().postData()).op === "view"){ views++; await wait(6000) } await r.continue() });
 await p.click('#dlg [data-act="tmTab"][data-arg="s"]'); const pair = w => p.locator(".tms", {hasText: w}); ok("Alle Paare stehen da", await until(async () => { for(const w of W) if(await pair(w).count() !== 1) return false; return true }));
 let late = 0; for(const [i, w] of W.slice(0, 3).entries()){ await pair(w).locator(i === 1 ? '[data-act="tmDiff"]' : '[data-act="tmMerge"]').click(); if(!await until(async () => !await pair(w).count(), 1000)) late++; await wait(500) }
 ok("Drei Paare nacheinander, jedes ist sofort weg, das Fenster bleibt", !late && !views && await p.locator("#tmbox").count() === 1, [late, views]);
 ok("Zusammengelegt und „verschieden“ stehen in der Datenbank", await until(async () => (await tasks(W[0])).length === 1 && (await tasks(W[1])).length === 2 && (await tasks(W[2])).length === 1));
 await p.locator("#toast button.undo").last().click(); ok("Rückgängig: Das Paar ist gleich wieder da", await until(async () => await pair(W[2]).count() === 1, 3000)); ok("und beide Aufgaben auch", await until(async () => (await tasks(W[2])).length === 2));
 await p.click('#dlg [data-act="tmTab"][data-arg="p"]'); const t = (await tasks(W[3]))[0], sel = `[data-tmsel="${t.nr}"]`; while(await p.locator("#tmbox [data-tmall]:checked").count()) await p.locator("#tmbox [data-tmall]:checked").first().uncheck(); while(await p.locator("#tmbox [data-tm]:checked").count()) await p.locator("#tmbox [data-tm]:checked").first().uncheck();
 if(!await p.locator(sel).count()) await p.click('[data-act="tmMore"]'); const names = await p.locator(sel + " option").allInnerTexts(), mine = names.find(n => n.endsWith(" · " + proj.name)); ok("Vor dem Projekt steht der Kunde", !!mine && (org.kurz ? mine.startsWith(org.kurz + " · ") : true), [names, org]);
 await p.locator(sel).selectOption({label: mine}); await p.locator(sel).focus(); const vf = views; await wait(5000); ok("Ein offenes Auswahlmenü wird nicht neu gezeichnet", views === vf); await p.screenshot({path: path.join(OUT, "kunde-vor-projekt.png")});
 await p.click("#tmgo"); ok("Zugeordnet, die Zeile ist sofort weg", await until(async () => !await p.locator(sel).count(), 1000)); ok("Das Projekt steht an der Aufgabe", await until(async () => (await tasks(W[3])).some(x => x.nr === t.nr && x.projekt === proj.name)));
 ok("Danach lädt die Liste einmal im Hintergrund nach", await until(async () => views === vf + 1 && await p.evaluate(() => !TM.busy && !TM.tm), 20000), views - vf); ok("Die Zeile bleibt weg, die Zahlen stimmen", !await p.locator(sel).count() && await p.evaluate(() => $('[data-act="tmTab"][data-arg="p"]').textContent.endsWith("· " + TM.d.all)));
 await b.close(); console.log(errors ? `${errors} Fehler` : "Alles in Ordnung"); process.exit(errors ? 1 : 0) })().catch(e => { console.error(e); process.exit(1) });
