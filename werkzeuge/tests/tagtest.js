/* Tags bei Kunden und Organisationen: Vorschläge aus Notizen annehmen und ablehnen, eigene eintragen und entfernen, zurücknehmen, Bearbeiten-Fenster, Suche, Englisch.

   python werkzeuge/tests/teststand.py <arbeitsordner> --port 8801
   node werkzeuge/tests/tagtest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
*/
const {chromium} = require("playwright"), fs = require("fs"), path = require("path");
const [URL_, DIR, OUT] = process.argv.slice(2);
if(!URL_ || !DIR || !OUT){ console.log("Aufruf: tagtest.js <adresse> <arbeitsordner> <ergebnisordner>"); process.exit(2) }
let errors = 0; const ok = (n, x, d) => { console.log((x ? "ok     " : "FEHLER ") + n + (x || d == null ? "" : " · " + JSON.stringify(d))); if(!x) errors++ };
const ORG = "Stadt Musterstadt", OTHER = "Landkreis Beispiel", FOUND = ["breitband", "fachtag", "foerderung", "leitbild", "rathaus", "umfrage"];
(async () => { fs.mkdirSync(OUT, {recursive: true});
 const day = new Date(Date.now() - 3 * 864e5).toISOString().slice(0, 10), dir = path.join(DIR, "vault", "Tage", day.slice(0, 4)), walk = d => fs.readdirSync(d, {withFileTypes: true}).flatMap(e => e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]);
 const old = fs.existsSync(dir) && walk(dir).find(f => path.basename(f).startsWith(day)), note = old || path.join(dir, day + ".md"); fs.mkdirSync(path.dirname(note), {recursive: true});
 fs.appendFileSync(note, `\n\n## [[${ORG}]] Abstimmung\n\nBesprochen: ${FOUND.map(t => "#" + t).join(" ")}\n\n## [[${OTHER}]] Rückruf\n\nNur hier: #wasserwerk\n`);
 const b = await chromium.launch(), p = await b.newPage({viewport: {width: 1280, height: 860}, locale: "de-DE"}); p.setDefaultTimeout(20000); p.on("pageerror", e => ok("Keine JS-Fehler", false, e.message));
 const shot = n => p.screenshot({path: path.join(OUT, n + ".png")}), ready = () => p.waitForFunction(() => typeof S !== "undefined" && S && S.app), stored = () => p.evaluate(n => API("/api/v3/org", {name: n}).then(v => ({tags: v.tags, hints: v.tag_hints})), ORG);
 const row = () => p.evaluate(() => { const e = [...document.querySelectorAll(".kutags")].find(x => x.offsetParent); const t = L => [...L].map(x => x.textContent.replace(/[#+✕\s]/g, "")); return {own: t(e.querySelectorAll(".dtag:not(.hint)")), hints: t(e.querySelectorAll(".dtag.hint"))} });
 const vis = s => p.locator(".kutags:visible " + s), until = async (n, f) => { let v; for(let i = 0; i < 40; i++){ v = await f(); if(v === true) break; await p.waitForTimeout(150) } ok(n, v === true, v === true ? null : {row: await row(), stored: await stored()}) };
 const page = async to => { await p.evaluate(async ([to, n]) => { document.querySelectorAll("#ovl.on").forEach(x => x.classList.remove("on")); await load(true); if(to === "kunden") kSel = n; else { KT.tab = "o"; KT.osel = n; KT.ov = null } go(to) }, [to, ORG]); await p.waitForSelector(".kutags:visible") };
 const undo = () => p.locator("#toast button, .toast button").filter({hasText: "Rückgängig"}).last().click();
 await p.goto(URL_); await ready(); for(let i = 0; i < 20 && (await stored()).hints.length < FOUND.length; i++){ await p.waitForTimeout(500); await p.evaluate(() => load(true)) }     // die App liest die neue Notiz erst beim nächsten Durchgang
 await page("kunden");
 let r = await row(), s = await stored(); ok("Gefundenes ist nur ein Vorschlag", !r.own.length && FOUND.every(t => s.hints.includes(t)), {r, s}); ok("Tag eines anderen Kunden fehlt", !s.hints.includes("wasserwerk"), s);
 ok("Zuerst vier Vorschläge", r.hints.length === 4, r); await shot("vorschlaege"); await vis('[data-act="tagMore"]').click(); ok("Weitere Vorschläge aufklappen", (await row()).hints.length === s.hints.length, await row());
 await vis('[data-act="tagAdd"][data-arg$="|breitband"]').click(); await until("Vorschlag übernommen", async () => (await stored()).tags.join() === "breitband" && (await row()).own.join() === "breitband");
 await vis('.hint [data-act="tagDrop"][data-arg$="|umfrage"]').click(); await until("Abgelehntes wird nicht mehr vorgeschlagen", async () => { const v = await stored(); return !v.hints.includes("umfrage") && !v.tags.includes("umfrage") });
 await page("kunden"); ok("Abgelehntes bleibt nach dem Neuladen weg", !(await row()).hints.includes("umfrage"), await row());
 await vis('[data-act="tagNew"]').click(); await p.fill("#tagIn", "Smart City, #Vergaberecht"); await shot("dialog"); await p.keyboard.press("Enter"); await until("Eigene Tags gespeichert", async () => (await stored()).tags.join() === "breitband,smart-city,vergaberecht");
 await vis('.dtag:not(.hint) [data-act="tagDrop"][data-arg$="|breitband"]').click(); await until("Tag entfernt, auch als Vorschlag", async () => { const v = await stored(); return !v.tags.includes("breitband") && !v.hints.includes("breitband") }); await shot("entfernt");
 await undo(); await until("Rückgängig holt den Tag zurück", async () => (await stored()).tags.includes("breitband") && (await row()).own.includes("breitband"));
 await page("kontakte"); await p.waitForFunction(() => KT.ov && KT.ov.name); ok("Organisationskarte zeigt dieselben Tags", (await row()).own.join() === (await stored()).tags.join(), await row()); await shot("organisation");
 await vis('.dtag:not(.hint) [data-act="tagDrop"][data-arg$="|vergaberecht"]').click(); await until("Entfernen auf der Organisationskarte", async () => !(await stored()).tags.includes("vergaberecht"));
 await p.click('.ktc [data-act="orgEdit"]'); await p.waitForSelector("#db_name"); await p.locator(".ewmore").evaluate(e => { e.open = true }); const box = p.locator("#db_tags"); await box.scrollIntoViewIfNeeded(); await shot("bearbeiten"); ok("Bearbeiten zeigt die Tags", /breitband/.test(await box.inputValue()) && /smart-city/.test(await box.inputValue()), await box.inputValue());
 await box.fill("smart-city; ehrenamt"); await p.click('[data-act="entrySave"]'); await until("Bearbeiten speichert die Tags", async () => (await stored()).tags.join() === "ehrenamt,smart-city");
 for(const w of [1280, 900]){ await p.setViewportSize({width: w, height: 860}); await page("kunden"); ok("Nichts läuft seitlich hinaus bei " + w, await p.evaluate(() => { const e = [...document.querySelectorAll(".kutags")].find(x => x.offsetParent), c = e.parentElement.getBoundingClientRect(); return [...e.children].every(x => x.getBoundingClientRect().right <= c.right + 1) })) }
 await p.setViewportSize({width: 1280, height: 860}); await p.evaluate(() => ACT.langSet("en")); await p.waitForFunction(() => window.LANG === "en"); await ready(); await page("kunden"); await p.waitForTimeout(400); const en = await vis("").first().innerText().catch(() => p.locator(".kutags:visible").innerText()); ok("Englisch", /Suggestions/.test(en) && !/Vorschl/.test(en), en);
 await vis('[data-act="tagNew"]').click(); await p.waitForTimeout(300); const d = await p.locator("h3:visible").filter({hasText: ORG}).first().innerText(); ok("Englisch: Fenster", /^Tags for/.test(d), d); await shot("englisch");
 await b.close(); console.log(errors ? errors + " Fehler" : "Alles in Ordnung"); process.exit(errors ? 1 : 0) })().catch(e => { console.error(e); process.exit(2) });
