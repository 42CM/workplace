/* Handgriffe für die Feldtests des Bereichs „heute“: Termine für heute anlegen, Aufgaben in Datei, Datenbank und Oberfläche vergleichen (wird von today*.js geladen, kein eigener Aufruf) */
const fs = require("fs"), path = require("path");
module.exports = async (area, opt = {}) => {
 const kit = require("./kit.js");
 const T = await kit(area, {...opt, context: {timezoneId: Intl.DateTimeFormat().resolvedOptions().timeZone, ...(opt.context || {})}}), {page, wait, ok} = T;   /* Browser und Server in derselben Zeitzone */
 const only = process.env.PART && new RegExp(process.env.PART), part0 = T.part; T.part = (n, f) => only && !only.test(n) ? null : part0(n, f);
 /* Die Seiten zeichnen sich nach dem Laden neu: bis zu drei Versuche, erst dann gilt ein Klick als misslungen */
 const click0 = T.click; T.click = async (sel, on = page) => { for(let i = 0; i < 2; i++) try { await on.locator(sel).locator("visible=true").first().click({timeout: 2500}); await wait(180); return true } catch(e){ await wait(400) } return click0(sel, on) };
 T.act = (a, arg) => `[data-act="${a}"]` + (arg === undefined ? "" : `[data-arg="${String(arg).replace(/["\\]/g, "\\$&")}"]`);
 T.ui = async () => (await fetch(T.URL + "/api/ui")).json();
 T.ruhig = async () => { await T.until(async () => !(await T.post("/api/v2/stand")).building, 15000) };
 T.reload = async () => { await T.ruhig(); await page.evaluate(() => load(true)); await wait(300) };
 T.txt = (sel, on = page) => on.locator(sel).locator("visible=true").first().innerText({timeout: 4000}).catch(() => "");
 T.sees = (sel, on = page) => on.locator(sel).locator("visible=true").count();
 T.toast = async rx => T.until(() => page.evaluate(r => [...document.querySelectorAll("#toast > *")].some(e => new RegExp(r, "i").test(e.textContent)), rx.source), 5000);
 T.toasts = () => page.evaluate(() => [...document.querySelectorAll("#toast > *")].map(e => e.textContent));
 T.noToast = () => page.evaluate(() => document.querySelector("#toast").innerHTML = "");
 T.dlg = () => page.evaluate(() => document.querySelector("#ovl").classList.contains("on"));
 T.say = s => fs.writeFileSync(path.join(T.WORK, "diktat.txt"), s);
 T.write = (rel, s) => { const f = path.join(T.WORK, "vault", rel); fs.mkdirSync(path.dirname(f), {recursive: true}); fs.writeFileSync(f, s); const old = Date.now() / 1000 - 40 - Math.random(); fs.utimesSync(f, old, old) };   /* die Notiz ruht: neue Zeilen daraus werden erst nach einer halben Minute Ruhe vorgeschlagen */
 /* Notizen ändern keine Daten: von außen geschriebene Aufgaben sind Vorschläge und gelten erst nach „Übernehmen“ */
 T.take = async (rx, n) => { let L = []; await T.until(async () => (L = (await T.post("/api/v3/tasks/match", {op: "view"})).notes.filter(x => rx.test(x.text))).length === n, 15000); ok("Vorschläge aus Notizen: " + rx.source, L.length === n, L.map(x => x.text)); await T.post("/api/v3/tasks/match", {op: "take", keys: L.map(x => x.key)}) };
 T.opened = () => { try { return fs.readFileSync(path.join(T.WORK, "geoeffnet.log"), "utf8") } catch(e){ return "" } };
 const p2 = n => String(n).padStart(2, "0"), iso = d => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`; T.iso = iso; T.day = n => { const d = new Date(); d.setDate(d.getDate() + n); return iso(d) };
 /* Termine heute, in Minuten ab jetzt; bestehende Termine der Datei bleiben */
 T.calendar = L => { const f = path.join(T.WORK, "vault/System/calendar.ics"), now = new Date(), t = m => { const d = new Date(Math.round((+now + m * 6e4) / 3e5) * 3e5); if(iso(d) !== iso(now)) d.setTime(+new Date(iso(now) + (m < 0 ? "T00:00" : "T23:55"))); return `${iso(d).replace(/-/g, "")}T${p2(d.getHours())}${p2(d.getMinutes())}00` };
  let s = fs.readFileSync(f, "utf8").replace(/BEGIN:VEVENT\r\nUID:heute[\s\S]*?END:VEVENT\r\n/g, ""); L.forEach(([title, a, b], i) => s = s.replace("END:VCALENDAR", `BEGIN:VEVENT\r\nUID:heute${i}@example.org\r\nDTSTART:${t(a)}\r\nDTEND:${t(b)}\r\nSUMMARY:${title}\r\nLOCATION:Raum 2\r\nEND:VEVENT\r\nEND:VCALENDAR`)); fs.writeFileSync(f, s) };
 /* Einsprechen: Knopf, kurz warten, noch einmal, Text kommt im Feld an */
 T.mic = async (id, name, text = "Diktat für " + id + " mit Umlauten äöü") => { T.say(text); if(!(await T.click(T.act("micInto", id)))) return; await wait(500); await T.click(T.act("micInto", id)); const v = await T.until(async () => { const x = await page.evaluate(i => (document.getElementById(i) || {}).value || "", id); return x.includes(text) && x }, 9000); return ok("Einsprechen: " + name, v, await page.evaluate(i => (document.getElementById(i) || {}).value, id)) };
 T.dbTask = async t => (await T.rows("aufgabe")).filter(x => String(x.text || "").includes(t));
 return T };
