/* The only hands of the agents of night.py: a small MCP server on stdin and stdout. An agent has no files, no shell and no network, only these tools.

   node werkzeuge/tests/night_tools.js <mode> <output folder> [<address> [<duty as JSON>]]

   mode app:   look at the throwaway app, click, type, report a finding        mode check: the same, plus verdict, to refute findings of others
   mode data:  suggest a correction of a record                                 mode doubt: verdict on suggestions
   Every call is one line in trace.jsonl (sign of life for the supervisor), findings stand in findings.jsonl at once, so nothing is lost if an agent fails.
   duty: pages, number of clients and projects and steps an agent has to go through before done is accepted, so that nobody stops after a minute. */
const fs = require("fs"), path = require("path"), readline = require("readline");
const [MODE, OUT, URL_, DUTY = "{}"] = process.argv.slice(2), duty = {pages: [], clients: 0, projects: 0, steps: 0, ...JSON.parse(DUTY)}, been = {pages: new Set(), clients: new Set(), projects: new Set(), steps: 0, since: 0}, APP = MODE === "app" || MODE === "check"; fs.mkdirSync(OUT, {recursive: true});
const add = (f, x) => fs.appendFileSync(path.join(OUT, f), JSON.stringify(x) + "\n");
const lines = f => { try { return fs.readFileSync(path.join(OUT, f), "utf8").split("\n").filter(Boolean).length } catch { return 0 } };
let browser, page, errors = [], before = "", pictures = 0;
const wait = ms => new Promise(r => setTimeout(r, ms));

async function start(){ const {chromium} = (() => { try { return require("playwright") } catch { return require("playwright-core") } })();
 browser = await chromium.launch(process.env.CHROME ? {executablePath: process.env.CHROME} : {}); const c = await browser.newContext({viewport: {width: 1440, height: 900}, locale: "de-DE", timezoneId: "Europe/Berlin", acceptDownloads: false});
 await c.route("**/*", r => r.request().url().startsWith(URL_ + "/") || /^(data|blob):/.test(r.request().url()) ? r.continue() : r.abort());
 const p = await c.newPage(); p.setDefaultTimeout(8000); c.on("page", x => { if(x !== p) x.close().catch(() => {}) }); p.on("dialog", d => d.accept().catch(() => {}));
 p.on("pageerror", e => errors.push("JavaScript: " + String(e).slice(0, 200))); p.on("response", r => { if(r.status() >= 500) errors.push("Server " + r.status() + " " + r.url().slice(URL_.length, URL_.length + 80)) });
 await p.goto(URL_ + "/"); await p.waitForFunction(() => typeof S !== "undefined" && S && S.kunden, null, {timeout: 120000}); await wait(1500); page = p }

const seen = () => page.evaluate(() => { const out = [], show = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 2 && r.height > 2 && s.visibility !== "hidden" && s.display !== "none" };
 document.querySelectorAll("[data-night]").forEach(e => e.removeAttribute("data-night")); let n = 0;
 for(const e of document.querySelectorAll("button,a,input,textarea,select,[data-act],[contenteditable=true]")){ if(!show(e)) continue; const p = e.parentElement && e.parentElement.closest("[data-night]"); if(p && p.innerText === e.innerText && !e.matches("input,textarea,select")) continue;
  const r = e.getBoundingClientRect(), x = Math.min(innerWidth - 1, Math.max(0, r.x + r.width / 2)), y = r.y + r.height / 2, inside = y > 0 && y < innerHeight, top = inside && document.elementFromPoint(x, y), free = !inside || (top && (e.contains(top) || top.contains(e)));
  e.setAttribute("data-night", ++n); out.push({n, t: (e.matches("input,textarea,select") ? `[Feld ${e.type || e.tagName.toLowerCase()}] ${e.placeholder || e.getAttribute("aria-label") || ""} = ${(e.value || "").slice(0, 40)}` : (e.innerText || "").trim().replace(/\s+/g, " ").slice(0, 70)) || "(" + (e.title || e.getAttribute("aria-label") || e.dataset.act || "ohne Text") + ")", below: !inside, free}) }
 return {text: document.body.innerText.replace(/\n{2,}/g, "\n"), items: out} });
const news = () => { const e = [...new Set(errors)]; errors = []; return e.length ? "\nFEHLER IM HINTERGRUND: " + e.join(" | ") : "" };
async function look(find, from = 0){ const s = await seen(); before = s.text; const q = (find || "").toLowerCase();
 const L = s.text.split("\n"), T = q ? L.flatMap((l, i) => l.toLowerCase().includes(q) ? L.slice(Math.max(0, i - 2), i + 5) : []) : L, I = s.items.filter(i => i.free && (!q || i.t.toLowerCase().includes(q)));
 const text = T.join("\n"); return `TEXT (${text.length} Zeichen, ab ${from}):\n${text.slice(from, from + 3500)}\n\nKLICKBAR (${I.length}):\n${I.slice(0, 90).map(i => `${i.n}: ${i.t}${i.below ? " ↓" : ""}`).join("\n")}${I.length > 90 ? "\n… mehr mit look und Suchwort" : ""}${news()}` }
/* Where the agent is: counted by the app itself, not by what the agent says */
async function walked(){ been.steps++; been.since++; const w = await page.evaluate(() => ({page: PAGE, client: PAGE === "kunden" ? kSel : "", project: PAGE === "wp" ? WP.name : ""})); been.pages.add(w.page); for(const k of ["client", "project"]) if(w[k]) been[k + "s"].add(w[k]) }
const open = () => [...duty.pages.filter(p => !been.pages.has(p)).map(p => "Seite " + p), ...["clients", "projects"].filter(k => been[k].size < duty[k]).map(k => `${duty[k] - been[k].size} weitere ${k === "clients" ? "Kunden" : "Projekte"} öffnen`), ...(been.steps < duty.steps ? [`noch ${duty.steps - been.steps} Schritte`] : [])];
async function after(){ await wait(900); const s = await seen(), old = new Set(before.split("\n")), fresh = s.text.split("\n").filter(l => l.trim() && !old.has(l)); before = s.text;
 return `NEU ZU SEHEN:\n${fresh.join("\n").slice(0, 1800) || "(nichts hat sich sichtbar geändert)"}${news()}\nNummern gelten nach jedem Schritt neu, hole sie mit look.` }
const el = n => page.locator(`[data-night="${+n}"]`).first();

const str = d => ({type: "string", description: d}), num = d => ({type: "integer", description: d}), T = {};
const tool = (name, description, props, required, run) => T[name] = {name, description, inputSchema: {type: "object", properties: props, required}, run};
if(APP){
 tool("look", "Zeigt den Text der Seite und alle klickbaren Stellen mit Nummer. Mit find nur, was das Suchwort enthält.", {find: str("Suchwort"), from: num("Text ab diesem Zeichen")}, [], a => look(a.find, a.from || 0));
 tool("click", "Klickt die Stelle mit dieser Nummer.", {n: num("Nummer aus look"), right: {type: "boolean", description: "rechte Maustaste"}, twice: {type: "boolean", description: "Doppelklick"}}, ["n"], async a => { await el(a.n).click({button: a.right ? "right" : "left", clickCount: a.twice ? 2 : 1, timeout: 6000}); return after() });
 tool("type", "Schreibt in ein Feld (ersetzt den Inhalt).", {n: num("Nummer aus look"), text: str("Text"), enter: {type: "boolean", description: "danach Eingabetaste"}}, ["n", "text"], async a => { const e = el(a.n); if(await e.evaluate(x => x.tagName === "SELECT")) await e.selectOption({label: a.text}); else { await e.click(); await page.keyboard.press("ControlOrMeta+a"); await page.keyboard.type(a.text, {delay: 8}) } if(a.enter) await page.keyboard.press("Enter"); return after() });
 tool("press", "Drückt eine Taste, z. B. Escape, Enter, Tab.", {key: str("Taste")}, ["key"], async a => { await page.keyboard.press(a.key); return after() });
 tool("history", "Zurück, vor oder Seite neu laden.", {way: {type: "string", enum: ["back", "forward", "reload"]}}, ["way"], async a => { await (a.way === "back" ? page.goBack() : a.way === "forward" ? page.goForward() : page.reload()); await wait(1500); return look() });
 tool("picture", "Bild des Fensters, höchstens zwölf je Lauf. Nur, wenn das Aussehen zählt.", {}, [], async () => { if(++pictures > 12) return "Keine Bilder mehr übrig."; return {image: (await page.screenshot({type: "jpeg", quality: 55})).toString("base64")} });
}
if(MODE === "app") tool("report", "Meldet einen Fund mit Bild des jetzigen Fensters. Vorher die Stelle öffnen und den Fehler ein zweites Mal prüfen.",
 {title: str("ein Satz"), where: str("Seite und Stelle"), steps: str("Schritte zum Nachmachen"), expected: str("was stehen oder geschehen müsste und warum"), kind: {type: "string", enum: ["app", "daten", "bedienung"], description: "app: die App rechnet oder zeigt falsch. daten: ein Datensatz ist falsch. bedienung: unklar oder umständlich"}, weight: {type: "integer", enum: [1, 2, 3], description: "1 falsche Angabe oder Datenverlust, 2 störend, 3 Kleinigkeit"}},
 ["title", "where", "steps", "expected", "kind", "weight"], async a => { const nr = lines("findings.jsonl") + 1, picture = `bild-${nr}.png`; await page.screenshot({path: path.join(OUT, picture)}).catch(() => {}); add("findings.jsonl", {...a, nr, picture}); return `Fund ${nr} ist notiert.` });
if(MODE === "data") tool("suggest", "Schlägt die Korrektur eines Datensatzes vor. Es wird nichts geändert, der Mensch entscheidet.",
 {title: str("was falsch ist, ein Satz"), record: str("Datensatz und Feld"), correction: str("Vorschlag"), evidence: str("Beleg: wörtliche Stelle mit Notiz und Tag"), certain: {type: "integer", enum: [1, 2, 3], description: "1 eindeutig belegt, 2 wahrscheinlich, 3 nur ein Hinweis"}}, ["title", "record", "correction", "evidence", "certain"],
 async a => { const nr = lines("findings.jsonl") + 1; add("findings.jsonl", {...a, nr}); return `Vorschlag ${nr} ist notiert.` });
if(MODE === "check" || MODE === "doubt") tool("verdict", "Dein Urteil zu einem Fund.", {id: str("Kennung des Funds"), holds: {type: "boolean", description: "true nur, wenn der Widerlegungsversuch gescheitert ist"}, why: str("Begründung in einem Satz, mit dem, was du selbst gesehen hast")}, ["id", "holds", "why"], async a => { if(APP && been.since < 2) throw Error("Stell diesen Fund zuerst selbst in der App nach, dann urteile"); been.since = 0; add("verdicts.jsonl", a); return "Notiert." });
tool("done", "Beendet deinen Auftrag.", {summary: str("was du geprüft hast, was nicht, zwei bis vier Sätze")}, ["summary"], async a => { const L = MODE === "app" ? open() : []; if(L.length) throw Error("Noch nicht fertig: " + L.join(", ") + ". Seitennamen: heute, woche (Kalender), board, eingang (Inbox), wp (Projekte), kunden, kontakte (Personen), tage (Daily Notes)"); add("done.jsonl", {...a, pages: [...been.pages], clients: been.clients.size, projects: been.projects.size, steps: been.steps}); return "Danke, du kannst aufhören." });

const say = x => process.stdout.write(JSON.stringify({jsonrpc: "2.0", ...x}) + "\n"); let queue = Promise.resolve();
async function call(id, p){ const t = T[p.name], a = p.arguments || {}; let text = "", image = "", bad = false;
 try { if(!t) throw Error("Dieses Werkzeug gibt es nicht"); for(const k of t.inputSchema.required) if(a[k] === undefined) throw Error("Es fehlt: " + k); if(APP && !page) await start(); const r = await t.run(a); if(APP && !["report", "verdict", "done"].includes(p.name)) await walked(); if(r && r.image) image = r.image; else text = String(r) }
 catch(e){ bad = true; text = "Ging nicht: " + String(e.message || e).split("\n")[0].slice(0, 300) + (APP && page ? "\nVielleicht verdeckt oder nicht mehr da. Hole mit look den jetzigen Stand." : "") }
 add("trace.jsonl", {t: new Date().toISOString(), tool: p.name, a, bad, r: text.slice(0, 160)}); say({id, result: {isError: bad, content: [image ? {type: "image", data: image, mimeType: "image/jpeg"} : {type: "text", text}]}}) }
readline.createInterface({input: process.stdin}).on("line", l => { let m; try { m = JSON.parse(l) } catch { return } if(m.id === undefined) return;
 if(m.method === "initialize") say({id: m.id, result: {protocolVersion: m.params.protocolVersion, capabilities: {tools: {}}, serverInfo: {name: "app", version: "1"}}});
 else if(m.method === "tools/list") say({id: m.id, result: {tools: Object.values(T).map(({run, ...t}) => t)}});
 else if(m.method === "tools/call") queue = queue.then(() => call(m.id, m.params));
 else if(m.method === "ping") say({id: m.id, result: {}}); else say({id: m.id, error: {code: -32601, message: "unbekannt"}}) })
 .on("close", async () => { await queue.catch(() => {}); if(browser) await browser.close().catch(() => {}); process.exit(0) });
