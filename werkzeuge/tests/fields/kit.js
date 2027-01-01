/* Gemeinsames Werkzeug der Feldtests (ab 2.5.0). Jeder Feldtest prüft einen Bereich der App: jeden Knopf und jedes Feld mit Maus und Tastatur,
   danach den Wert auf der Seite, nach dem Neuladen und in der Datenbank oder Datei.

   node werkzeuge/tests/fields/<bereich>.js <adresse> <arbeitsordner des Teststands> <ergebnisordner>

   Nur gegen einen Teststand (teststand.py) laufen lassen. Ergebnis: <bereich>.log.json mit allen Prüfungen, <bereich>.json mit allen bedienten
   Elementen (Prüfliste, siehe ../coverage.js). */
const {chromium} = require("playwright"), fs = require("fs"), path = require("path"), {track} = require("../coverage.js"), status = require("../status.js");
const {execFileSync} = require("child_process");
const wait = ms => new Promise(r => setTimeout(r, ms));
module.exports = async function kit(area, opt = {}){
 const [URL_, WORK, OUT] = process.argv.slice(2); if(!URL_ || !WORK || !OUT){ console.error("Aufruf: node " + area + ".js <adresse> <arbeitsordner> <ergebnisordner>"); process.exit(2) } fs.mkdirSync(OUT, {recursive: true});
 const br = await chromium.launch(), cx = await br.newContext({viewport: {width: 1500, height: 920}, locale: opt.lang || "de-DE", timezoneId: process.env.TZ || "Europe/Berlin", acceptDownloads: true, ...(opt.context || {})}); await track(cx, path.join(OUT, area + ".json"));
 const log = []; let bad = 0, step = "Start"; const save = () => fs.writeFileSync(path.join(OUT, area + ".log.json"), JSON.stringify(log, null, 1));
 const ok = (name, good, detail) => { status.tick(); log.push({name, ok: !!good, ...(good ? {} : {step, detail})}); if(!good){ bad++; console.log("✗ " + name + (detail === undefined ? "" : "  " + JSON.stringify(detail).slice(0, 400))) } save(); return !!good };
 let calls = 0; const expected = [];   /* expect(/muster/): eine Ablehnung, die hier richtig ist, zum Beispiel ein leeres Pflichtfeld */
 const watch = p => { p.setDefaultTimeout(8000); p.on("pageerror", e => ok("Kein JavaScript-Fehler", false, String(e.stack || e).slice(0, 400))); p.on("dialog", d => d.dismiss().catch(() => {})); p.on("request", r => { if(r.method() === "POST") calls++ });
  p.on("console", m => { if(m.type() === "error" && !/Failed to load resource|ERR_/.test(m.text())) ok("Keine Fehlermeldung in der Konsole", false, m.text().slice(0, 300)) });
  p.on("response", r => { if(r.status() >= 400 && r.url().startsWith(URL_)){ const t = r.status() + " " + r.url().slice(URL_.length) + " " + (r.request().postData() || "").slice(0, 200); if(!expected.some(x => x.test(t))) ok("Kein abgelehnter Aufruf", false, t) } }) };
 cx.on("page", watch); const page = await cx.newPage();
 const T = {URL: URL_, WORK, OUT, br, cx, page, wait, ok, expect: r => expected.push(r), calls: () => calls,
  step: s => { step = s; status.beat(s); console.log("· " + s) },
  /* post: dieselbe Schnittstelle wie die Oberfläche, nur zum Nachsehen und für die Ausgangslage. Bedient wird mit click, fill, pick */
  post: async (p, d) => { const r = await fetch(URL_ + p, {method: "POST", headers: {"X-Cockpit": "1", "Content-Type": "application/json"}, body: JSON.stringify(d || {})}), j = await r.json(); if(!r.ok) throw new Error(p + ": " + (j.error || r.status)); return j },
  /* entry: eine Veranstaltung oder einen Beitrag in die Datenbank eintragen, auf demselben Weg wie die KI-Aufträge (kern.py). Gibt die ID zurück */
  entry: (what, data) => execFileSync("python3", [path.join(__dirname, "../../../kern.py"), path.join(WORK, "vault"), what, "neu", JSON.stringify(data)], {encoding: "utf8"}).trim().split(/\s+/).pop(),
  rows: async typ => (await T.post("/api/v3/kern/rows", {typ})).rows,
  plan: (project, d) => T.post("/api/v3/plan", {project, ...(d || {op: "view"})}),
  file: rel => { const f = path.join(WORK, "vault", rel); return fs.existsSync(f) ? fs.readFileSync(f, "utf8") : "" },
  until: async (f, ms = 6000) => { const t = Date.now(); for(;;){ let r; try { r = await f() } catch(e){ r = false } if(r || Date.now() - t > ms) return r; await wait(100) } },
  load: async () => { await page.goto(URL_ + "/", {waitUntil: "domcontentloaded"}); await page.waitForFunction(() => { try { return !!S && document.querySelector("#ldr").classList.contains("off") } catch(e){ return false } }, null, {timeout: 40000}); await page.evaluate(() => { const w = document.querySelector("#wiz"); w && w.classList.remove("on"); dlgCloseNow() }) },
  go: async (p, sub) => { await page.evaluate(([p, sub]) => { dlgCloseNow(); if(p === "einstellungen"){ stTab = sub || "allg"; store.set("sttab", stTab); go(p) } else if(p === "kontakte") ACT.subTab("kontakte|" + (sub || "p")); else go(p) }, [p, sub]); await wait(500) },
  project: async name => { await page.evaluate(async n => { dlgCloseNow(); go("wp"); await wpOpen(n) }, name); await page.waitForSelector("#wppl"); await wait(500) },
  /* Projektmanagement in der Projektseite: gibt den Rahmen zurück, at ist die Seite (board, offer, billing …) */
  embed: async (name, at) => { await page.evaluate(([n, a]) => { dlgCloseNow(); planOpen(n, a) }, [name, at]); return T.until(async () => { for(const f of page.frames()) if(/\/project\?/.test(f.url()) && await f.evaluate(() => typeof V !== "undefined" && !!V).catch(() => false) && await (await f.frameElement()).isVisible().catch(() => false)) return f; return null }, 15000) },
  /* Bedienung wie ein Mensch: sichtbar, erreichbar, dann klicken. sel ist ein Selektor, on die Seite oder ein Rahmen */
  /* Seiten zeichnen sich nach einer Antwort neu: bis zu drei Versuche, erst dann gilt ein Klick als misslungen */
  /* Steht das Feld unter „Weitere Angaben“, wird das zuerst aufgeklappt */
  unfold: async (sel, on = page) => { if(!await on.locator(sel).locator("visible=true").count().catch(() => 1)) await on.evaluate(s => { try { const e = document.querySelector(s), d = e && e.closest("details.ewmore:not([open])"); if(d) d.querySelector("summary").click(); const f = e && e.closest(".fdr[hidden]"); if(f) f.nextElementSibling.click() } catch(_){} }, sel).catch(() => {}) },
  click: async (sel, on = page) => { await T.unfold(sel, on); for(let n = 1; ; n++){ const l = on.locator(sel).locator("visible=true").first(); try { await l.scrollIntoViewIfNeeded({timeout: 4000}); await l.click({timeout: 5000}); await wait(180); return true } catch(e){ if(n > 2) return ok("Klickbar: " + sel, false, e.message.split("\n").slice(0, 6).join(" ")) } } },
  fill: async (sel, v, on = page) => { await T.unfold(sel, on); const l = on.locator(sel).locator("visible=true").first(); try { await l.fill(String(v), {timeout: 5000}); await l.press("Tab"); await wait(180); return true } catch(e){ return ok("Ausfüllbar: " + sel, false, e.message.split("\n")[0]) } },
  pick: async (sel, v, on = page) => { await T.unfold(sel, on); const l = on.locator(sel).locator("visible=true").first(); try { await l.selectOption(v, {timeout: 5000}); await wait(180); return true } catch(e){ return ok("Wählbar: " + sel, false, e.message.split("\n")[0]) } },
  /* Übersprungen wird nur, was watch.py nach zwei Hängern gesperrt hat. Fertige Teile laufen nach einem Neustart noch einmal, weil spätere auf ihnen aufbauen */
  part: async (name, f) => { if(status.skip(name)){ console.log("übersprungen: " + name); return } T.step(name); try { await f() } catch(e){ ok(name + ": Ablauf", false, String(e.message).split("\n").slice(0, 4).join(" ")); await page.screenshot({path: path.join(OUT, area + "-" + log.length + ".png")}).catch(() => {}) } },
  shot: n => page.screenshot({path: path.join(OUT, area + "-" + n + ".png")}),
  end: async () => { await br.close(); console.log(`${area}: ${log.length} Prüfungen, ${bad} Funde`); process.exit(bad ? 1 : 0) }};
 await T.load(); return T };
