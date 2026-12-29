// Logos von Organisationen (ab 2.26.0): Fenster für eine und für alle, eigene Datei, entfernen mit „Rückgängig“. Der Teststand hat kein Netz, die Websites sind nachgestellt.
// node orglogotest.js <url> <arbeitsordner> <ergebnisordner>
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const [URL_, WORK, OUT = "."] = process.argv.slice(2); let errors = 0; const ok = (n, x, d) => { console.log((x ? "ok     " : "FEHLER ") + n + (x || d == null ? "" : " · " + JSON.stringify(d))); if(!x) errors++ };
const until = async (fn, ms = 15000) => { const t = Date.now(); while(Date.now() - t < ms){ try { if(await fn()) return true } catch(_){} await new Promise(r => setTimeout(r, 150)) } return false };
const svg = (w, h, f) => "data:image/svg+xml;base64," + Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}"><rect width="${w}" height="${h}" rx="6" fill="${f}"/><circle cx="${h / 2}" cy="${h / 2}" r="${h / 4}" fill="#ffd84a"/></svg>`).toString("base64");
(async () => { fs.mkdirSync(OUT, {recursive: true}); const b = await chromium.launch(), p = await b.newPage({viewport: {width: 1440, height: 900}, locale: "de-DE"}), H = {"X-Cockpit": "1"};
 p.on("pageerror", e => ok("Keine JS-Fehler", false, e.message)); const asked = [];
 await p.route("**/api/v3/org-logo", async r => { const q = r.request().postDataJSON(); if(q.op !== "find") return r.continue(); asked.push(q.website);
  if(/leer/.test(q.website)) return r.fulfill({json: {url: q.website, found: []}}); if(/weg/.test(q.website)) return r.fulfill({status: 409, json: {error: "Die Website antwortet nicht"}});
  return r.fulfill({json: {url: q.website, found: [{data: svg(60, 60, "#0e7490"), from: "Kopf der Website"}, {data: svg(300, 60, "#7c3aed"), from: "Angabe der Website"}, {data: "data:image/png;base64,AAAA", from: "kaputt"}]}}) });
 const post = async (u, data) => (await p.request.post(URL_ + u, {headers: H, data})).json(), list = () => post("/api/v3/org-logo", {op: "list"}), dir = path.join(WORK, "vault", "System", "Logos"), files = () => fs.existsSync(dir) ? fs.readdirSync(dir) : [];
 const ready = async () => { await p.waitForFunction(() => typeof S !== "undefined" && S && S.app); await p.evaluate(() => $("#wiz").classList.remove("on")) };
 await p.goto(URL_); await ready(); const all = (await list()).rows; ok("Liste nennt Organisationen ohne Logo", all.length > 3, all.length); const [A, B, C] = all;
 for(const [o, w] of [[A, "https://a.example.org"], [B, "https://leer.example.org"]]) await post("/api/v3/org/save", {name: o.name, website: w});
 /* Eine Organisation über das Zeichen auf ihrer Karte */
 const card = async n => { await p.evaluate(n => { KT.tab = "o"; KT.osel = n; KT.ov = KT.d = null; go("kontakte") }, n); return until(async () => await p.innerText(".kth h2") === n) };
 ok("Karte offen", await card(A.name)); ok("Ohne Logo steht der Buchstabe da", !await p.$(".kth .slogo")); await p.click('.kth [data-act="olOne"]');
 ok("Sucht von selbst, wenn die Website bekannt ist", await until(async () => await p.locator(".olp button").count() === 2), asked); ok("Erster Fund ist gewählt", await p.locator('.olp [aria-checked="true"]').count() === 1);
 ok("Vor der Zustimmung liegt nichts im Ordner", files().length === 0, files()); await p.locator(".olp button").nth(1).click(); await p.screenshot({path: path.join(OUT, "logo-eine.png")}); await p.click("#olgo");
 ok("Genau eine Datei mit der Nummer der Organisation", await until(() => files().join() === A.id + ".png"), files()); ok("Breites Logo steht auf der Karte", await until(async () => await p.$(".kth .slogo.wide img")));
 ok("In der Liste bleibt bei einem breiten Logo der Buchstabe", await until(async () => await p.$(".klr.on .seal")) && !await p.$(".klr.on .slogo"));
 const saved = await p.request.get(URL_ + "/api/v3/org-logo?id=" + A.id); ok("Gespeichert ist ein PNG", saved.headers()["content-type"] === "image/png" && (await saved.body()).slice(1, 4).toString() === "PNG");
 ok("Falsche Nummern werden abgelehnt", !(await p.request.get(URL_ + "/api/v3/org-logo?id=../kern")).ok()); ok("SVG wird abgelehnt", !!(await post("/api/v3/org-logo", {op: "save", id: C.id, data: svg(9, 9, "red")})).error && files().length === 1);
 /* Umbenennen: dasselbe Logo, dieselbe Datei */
 await post("/api/v3/org/save", {name: A.name, neuer_name: A.name + " Neu"}); await p.reload(); await ready(); ok("Nach dem Umbenennen noch da", await card(A.name + " Neu") && await until(async () => await p.$(".kth .slogo")) && files().length === 1);
 /* Ersetzen und entfernen */
 await p.click('.kth [data-act="olOne"]'); await until(async () => await p.locator(".olp button").count() === 2); await p.click("#olgo"); ok("Kompaktes Logo steht auch in der Liste", await until(async () => await p.$(".klr.on .slogo img"))); ok("Weiter nur eine Datei", files().length === 1, files());
 await p.click('.kth [data-act="olOne"]'); await p.click('[data-act="olDrop"]'); ok("Entfernt", await until(async () => files().length === 0 && !await p.$(".kth .slogo"))); await p.locator("#toast .undo").last().click(); ok("„Rückgängig“ holt es zurück", await until(async () => files().length === 1 && await p.$(".kth .slogo"), 30000));
 /* Alle zusammen */
 await p.click('[data-act="olAll"]'); const row = o => p.locator(`[data-ol="${o.id}"]`); ok("Nur Organisationen ohne Logo", await until(async () => await p.locator(".olr").count() === all.length - 1)); ok("Ohne Fund steht ein Hinweis", await until(async () => /kein Logo zu finden/.test(await row(B).innerText())));
 await row(C).locator("input").fill("weg.example.org"); await row(C).locator('[data-act="olFind"]').click(); ok("Nicht erreichbar", await until(async () => /antwortet nicht/.test(await row(C).innerText()))); ok("Nichts gewählt, nichts zu speichern", await p.isDisabled("#olgo"));
 await row(C).locator("input").fill("c.example.org"); await row(C).locator('[data-act="olFind"]').click(); await until(async () => await row(C).locator(".olp button").count() === 2);
 const [ch] = await Promise.all([p.waitForEvent("filechooser"), row(B).locator('[data-act="olFile"]').click()]); await ch.setFiles({name: "eigen.svg", mimeType: "image/svg+xml", buffer: Buffer.from(svg(80, 60, "#be185d").split(",")[1], "base64")});
 ok("Zwei gewählt", await until(async () => /^2 Logos/.test(await p.innerText("#olgo"))), await p.innerText("#olgo")); await p.screenshot({path: path.join(OUT, "logo-alle.png")}); await p.click("#olgo"); ok("Drei Dateien", await until(() => files().length === 3), files());
 const now = async n => (await post("/api/v3/org", {name: n})).website; ok("Gefundene Website eingetragen", await until(async () => await now(C.name) === "c.example.org"), await now(C.name)); ok("Eigene Datei ändert die Website nicht", await now(B.name) === "https://leer.example.org");
 /* Kundenseite */
 const k = await p.evaluate(() => (S.kunden || []).map(x => x.name)); const kn = k.find(n => [B.name, C.name].includes(n)) || k[0]; await p.evaluate(n => { kSel = n; go("kunden") }, kn); ok("Kundenseite hat das Zeichen mit Knopf", await until(async () => await p.$('.kuhero [data-act="olOne"]')));
 await p.waitForTimeout(500); await p.screenshot({path: path.join(OUT, "logo-kunde.png")}); await p.setViewportSize({width: 900, height: 800}); await p.click('.kuhero [data-act="olOne"]'); ok("Fenster passt ins schmale Fenster", await until(async () => await p.evaluate(() => { const d = $("#dlg"); return d.scrollWidth <= d.clientWidth + 1 })));
 await b.close(); console.log(errors ? errors + " Fehler" : "Alles in Ordnung"); process.exit(errors ? 1 : 0) })().catch(e => { console.log("ABBRUCH " + e.message); process.exit(1) });
