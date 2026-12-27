/* Gemeinsame Handgriffe der Feldtests für die Einstellungen (settings.js bis settings-5.js) */
module.paths.push(process.env.NODE_PATH || "/usr/local/lib/node_modules_global");
const fs = require("fs"), path = require("path"), {spawn} = require("child_process");
module.exports = async (area, opt) => {
 const kitFile = path.join(__dirname, "kit.js"); let kit;
 if(opt && opt.fresh){ const M = require("module"), m = new M(kitFile, module); m.filename = kitFile; m.paths = module.paths; m._compile(fs.readFileSync(kitFile, "utf8").replace("await T.load(); return T", "return T"), kitFile); kit = m.exports } else kit = require(kitFile);   /* erster Start: noch keine Daten, auf die das Werkzeug warten könnte */
 const T = await kit(area, opt); const {page, ok, WORK, wait, until} = T;
 /* Klick wie im Werkzeug, aber noch einmal, wenn die Seite das Element gerade neu gezeichnet hat */
 T.click = async (sel, on = page) => { let m = ""; for(let i = 0; i < 3; i++) try { await on.locator(sel).locator("visible=true").first().click({timeout: 4000}); await wait(120); return true } catch(e){ m = e.message.split("\n").slice(0, 8).join(" ") } return ok("Klickbar: " + sel, false, m) };
 /* Der Platzhalter für die KI antwortet im Testlauf mit OK, sonst meldet die App zu Recht einen Fehler */
 const ki = path.join(WORK, "bin", "claude"), ks = fs.readFileSync(ki, "utf8"); if(!/Wort OK/.test(ks)) fs.writeFileSync(ki, ks.replace("time.sleep(1.5)", 'time.sleep(.6)\nif "Antworte nur mit dem Wort OK" in " ".join(a):\n    print("OK"); sys.exit(0)'));
 const DEF = (await (await fetch(T.URL + "/api/settings", {headers: {"X-Cockpit": "1"}})).json()).app;
 const root = () => JSON.parse(fs.readFileSync(path.join(WORK, "data", "config.json"), "utf8")), app = () => ({...DEF, ...(root().app || {})});
 const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b), NASTY = 'Ümläute & <b>fett</b> "Zitat" ß €', LONG = "Langer Text äöü ".repeat(12).trim();
 const toastT = () => page.evaluate(() => (document.querySelector("#toast") || {}).innerText || "");
 const clearToast = () => page.evaluate(() => { const t = document.querySelector("#toast"); if(t) t.innerHTML = "" });
 const tab = async t => { await T.click(`.stn [data-act="stTab"][data-arg="${t}"]`); await until(() => page.evaluate(t => document.querySelector("#v-einstellungen").dataset.tab === t && !!document.querySelector("#v-einstellungen .stb"), t)); await wait(120) };
 const val = id => page.evaluate(id => { const e = document.getElementById(id); return e ? e.type === "checkbox" ? e.checked : e.value : null }, id);
 const tog = async (id, on) => { if(await val(id) !== on) await T.click(`label.tg:has(#${id}) i`); await wait(60); return ok(`Schalter ${id} steht auf ${on ? "an" : "aus"}`, await val(id) === on) };
 const put = async (id, v) => typeof v === "boolean" ? tog(id, v) : await page.evaluate(id => document.getElementById(id).tagName, id) === "SELECT" ? T.pick("#" + id, v) : T.fill("#" + id, v);
 const save = async () => { await clearToast(); const r = page.waitForResponse(r => /\/api\/settings$/.test(r.url()) && r.request().method() === "POST", {timeout: 25000}); await T.click('.stb .stbar [data-act="stSave"]'); const t0 = Date.now(), x = await r, j = await x.json().catch(() => ({})); await wait(250); return {ok: x.ok(), ms: Date.now() - t0, msg: j.error || await toastT()} };
 /* Werte setzen, ohne Speichern den Reiter wechseln und zurück, speichern, Datei und Seite vergleichen */
 const round = async (name, t, F, other = "erin") => { for(const [id, , v] of F) await put(id, v); await tab(t === other ? "spick" : other); await tab(t);
  for(const [id, k, v] of F) ok(`${name}: ${k} bleibt beim Reiterwechsel`, String(await val(id)) === String(v), [await val(id), v]);
  const r = await save(); ok(`${name}: speichert`, r.ok, r.msg);
  for(const [id, k, v, stored, shown] of F){ const c = k.startsWith("/") ? root()[k.slice(1)] : app()[k], want = stored !== undefined ? stored : v; ok(`${name}: ${k} steht in config.json`, eq(c, want), [c, want]); ok(`${name}: ${k} steht nach dem Speichern im Feld`, String(await val(id)) === String(shown !== undefined ? shown : v), [await val(id), v]) } };
 const reject = async (name, t, id, v, rx, back) => { await tab(t); const old = fs.readFileSync(path.join(WORK, "data", "config.json"), "utf8"), was = await val(id); T.expect(/\/api\/settings /); await put(id, v); const r = await save(); ok(`${name}: „${v}“ wird abgelehnt`, !r.ok && old === fs.readFileSync(path.join(WORK, "data", "config.json"), "utf8"), r); ok(`${name}: Meldung ist verständlich`, rx.test(r.msg) && !/[a-z]+_[a-z]+/.test(r.msg), r.msg); await put(id, back !== undefined ? back : was); await save() };
 const every = async (name, t, id, k, conv = x => x) => { await tab(t); const O = await page.evaluate(id => [...document.getElementById(id).options].filter(o => !o.disabled).map(o => o.value), id); for(const v of O){ await T.pick("#" + id, v); const r = await save(); ok(`${name}: Auswahl „${v}“ gespeichert und steht`, r.ok && eq(app()[k], conv(v)) && await val(id) === v, [r.msg, app()[k], await val(id)]) } return O };
 const dictate = async (id, text) => { fs.writeFileSync(path.join(WORK, "diktat.txt"), text); const b = `[data-act="micInto"][data-arg="${id}"]`; const was = await val(id); await T.click(b); await until(() => page.evaluate(() => MIC.st === 1)); await wait(500); await T.click(b); await until(async () => (await val(id)) !== was, 9000); await until(() => page.evaluate(() => MIC.st === 0)); return val(id) };

 const restart = async () => { const port = new URL(T.URL).port, pf = WORK + ".pid"; try { process.kill(+fs.readFileSync(pf, "utf8")) } catch(e){} await wait(1200); const p = spawn("python3", ["-c", "import sys;sys.path.insert(0,sys.argv.pop(1));import teststand as t;t.aufbauen=lambda *a,**k:None;t.main()", path.dirname(__dirname), WORK, "--port", port], {detached: true, stdio: "ignore"}); p.unref(); fs.writeFileSync(pf, String(p.pid)); await until(async () => (await fetch(T.URL + "/")).ok, 30000); await wait(1500) };
 return {T, page, ok, WORK, wait, until, root, app, eq, NASTY, LONG, toastT, clearToast, tab, val, tog, put, save, round, reject, every, dictate, restart, fs, path} };
