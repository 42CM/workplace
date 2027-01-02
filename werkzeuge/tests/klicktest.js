/* Klicktest: geht mit echter Mausbewegung durch alle Seiten, Reiter und Knöpfe von work/place.

   node werkzeuge/tests/klicktest.js <adresse> <ergebnisordner> [--teil wege,knoepfe,zufall] [--seite wp,kontakte|o] [--ohne handbuch] [--laeufe 3] [--schritte 250] [--start 1] [--limit 0]

   Nur gegen einen Teststand (teststand.py) laufen lassen, die Klicks ändern und löschen Daten.
   wege:    jeder Wechsel von jeder Seite zu jeder anderen (Seitenleiste, dann Reiter)
   knoepfe: jeder sichtbare Knopf jeder Seite, jeweils von einem frischen Stand aus; Knöpfe in geöffneten Dialogen ebenso
   zufall:  lange Klickfolgen quer durch die App, mit Zurück/Vor, Esc, Suche; der Startwert macht einen Lauf wiederholbar
   --ohne:  diese Seiten auslassen, für den letzten von mehreren Teilen: so bleibt keine Seite übrig
   --limit: wie oft derselbe Knopf je Seite geklickt wird. Ohne Angabe 3 (Seitenwechsel und Reiter 30) und höchstens 30 Knöpfe je Dialog,
            0 hebt alle Grenzen auf (Volltest). Dann mit --seite aufteilen, das Projektmanagement prüfen die Feldtests in fields/
   Befunde: JavaScript-Fehler, Serverfehler, Fehlermeldungen, verdeckte Knöpfe, Klicks ohne jede Wirkung, Seiten, die nicht fertig laden.
*/
const {chromium} = (() => { try { return require("playwright") } catch { return require("playwright-core") } })(), fs = require("fs"), path = require("path"), status = require("./status.js");
const [URL_, OUT, ...R] = process.argv.slice(2);
if(!URL_ || !OUT){ console.error("Aufruf: node klicktest.js <adresse> <ergebnisordner> [Optionen]"); process.exit(2) }
const opt = (n, d) => { const i = R.indexOf("--" + n); return i < 0 ? d : R[i + 1] };
const TEILE = opt("teil", "wege,knoepfe,zufall").split(","), NUR = (opt("seite", "") || "").split(",").filter(Boolean), OHNE = opt("ohne", "").split(",").filter(Boolean), LAEUFE = +opt("laeufe", 3), SCHRITTE = +opt("schritte", 250), START = +opt("start", 1), LIMIT = +opt("limit", 3) || Infinity, LIMIT_TAB = LIMIT === Infinity ? Infinity : Math.max(30, LIMIT), LIMIT_DLG = LIMIT === Infinity ? Infinity : 30;
fs.mkdirSync(OUT, {recursive: true});
const funde = [], zahl = {wege: 0, knoepfe: 0, dialogknoepfe: 0, zufall: 0};
const gesehen = new Set();
/* Welche Aktionen (data-act) der Test gesehen und angeklickt hat: abdeckung.json, zum Vergleich mit allen Aktionen im Quelltext */
const ABD = {geklickt: new Set(), gesehen: new Set()};
process.on("exit", () => { try { fs.writeFileSync(path.join(OUT, "abdeckung.json"), JSON.stringify({geklickt: [...ABD.geklickt].sort(), gesehen: [...ABD.gesehen].sort()}, null, 1)) } catch(e){} });
/* Knöpfe, die den Teststand selbst beenden oder umschalten würden */
const LASSEN = /^(updApply|appQuit|quit|restart|wsSwitch|wsDel|wizStart|appUpdate|langSet)$/;
/* Hinweise auf ein leeres Pflichtfeld sind richtiges Verhalten, wenn der Test einen leeren Dialog abschickt */
const PFLICHT = /^Bitte (einen|eine|ein|erst|mindestens|zuerst|„)/;
const LADEN = /(^|\s)(Lade|Wird geladen|Aktualisiere|Einen Moment)[^.]{0,40}…/;

let page, ctx, seite = "", schritt = "", js = [], http = [], reqN = 0, maus = [20, 20];
const schlaf = ms => new Promise(r => setTimeout(r, ms));
async function fund(art, text, extra){
 const key = [art, seite, (extra && extra.knopf) || "", text.slice(0, 90)].join("|"); if(gesehen.has(key)) return; gesehen.add(key);
 const n = funde.length + 1, bild = `fund-${String(n).padStart(3, "0")}.png`; try { await page.screenshot({path: path.join(OUT, bild)}) } catch(e){}
 funde.push({n, art, seite, schritt, text, bild, ...(extra || {})}); console.log(`#${n} [${art}] ${seite} · ${schritt} · ${text.slice(0, 220)}`);
 fs.writeFileSync(path.join(OUT, "funde.json"), JSON.stringify({zahl, funde}, null, 1)) }

async function neu(browser){
 if(ctx) await ctx.close().catch(() => {});
 ctx = await browser.newContext({viewport: {width: 1500, height: 920}, locale: "de-DE", timezoneId: "Europe/Berlin"}); page = await ctx.newPage(); page.setDefaultTimeout(8000);
 page.on("pageerror", e => js.push(String(e.stack || e).slice(0, 600)));
 page.on("console", m => { if(m.type() === "error" && !/Failed to load resource|ERR_/.test(m.text())) js.push("console: " + m.text().slice(0, 400)) });
 page.on("request", r => { if(!/\/api\/(status|v2\/aktiv|v2\/stand|ping|rec$|jobs)/.test(r.url())) reqN++ });
 page.on("response", r => { if(r.status() >= 400 && r.url().startsWith(URL_)) http.push(r.status() + " " + r.url().slice(URL_.length) + " " + (r.request().postData() || "").slice(0, 160)) });
 page.on("filechooser", () => { reqN++ });
 await ctx.exposeFunction("abdeckung", (g, s) => { g.forEach(x => ABD.geklickt.add(x)); s.forEach(x => ABD.gesehen.add(x)) });
 await ctx.addInitScript(() => { const G = new Set(), S_ = new Set(); addEventListener("click", e => { const d = e.target.closest && e.target.closest("[data-act]"); if(d) G.add(d.dataset.act) }, true);
  setInterval(() => { document.querySelectorAll("[data-act]").forEach(e => { if(e.getClientRects().length) S_.add(e.dataset.act) }); if(G.size || S_.size){ abdeckung([...G], [...S_]); G.clear(); S_.clear() } }, 300) });
 page.on("dialog", d => d.dismiss().catch(() => {})) }
async function laden(p, sub){
 await page.goto(URL_ + "/", {waitUntil: "domcontentloaded"});
 await page.waitForFunction(() => { try { return !!S && document.querySelector("#ldr").classList.contains("off") } catch(e){ return false } }, null, {timeout: 120000}); /* the first load of a large vault on a slow disk takes over 40 seconds */
 await page.evaluate(() => { const w = document.querySelector("#wiz"); w && w.classList.remove("on"); dlgClose() });
 if(p) await hin(p, sub) }
/* Seite direkt ansteuern, nur zum Herstellen der Ausgangslage; die Prüfung selbst klickt */
async function hin(p, sub){
 try { await page.evaluate(([p, sub]) => { if(typeof WP !== "undefined"){ WP.all = false; WP.menu = false } if(p === "einstellungen"){ stTab = sub || "allg"; store.set("sttab", stTab); go(p) } else if(p === "kontakte"){ ACT.subTab("kontakte|" + (sub || "p")) } else if(p === "handbuch"){ if(sub) hbSel = sub; go(p) } else if(p === "wp" && sub){ WPACT.wpGo(sub) }
  else { go(p); if(sub && ACT[sub.split(":")[0]]) ACT[sub.split(":")[0]](sub.split(":")[1]) } }, [p, sub]) } catch(e){ await fund("JavaScript", String(e).slice(0, 600), {knopf: "Seite öffnen"}); if(!hin.neu){ hin.neu = 1; try { await laden(p, sub) } finally { hin.neu = 0 } } return }
 await ruhe() }
async function ruhe(max = 1500){ const t = Date.now(); let last = -1; while(Date.now() - t < max){ await schlaf(110); const n = reqN; const h = await page.evaluate(() => document.body.innerHTML.length).catch(() => -2); if(h === last && n === ruhe.n) return; last = h; ruhe.n = n } }
const stand = () => page.evaluate(() => { const o = (document.querySelector("#ovl") || document.body).classList.contains("on"); const v = document.querySelector(".view.on");
 const f = [...document.querySelectorAll("input,textarea,select")].map(e => e.type === "checkbox" ? e.checked : e.value).join("|");
 return {page: PAGE, ovl: o, html: (v ? v.innerHTML : "") + "§" + document.querySelector("#head").innerHTML + "§" + (o ? document.querySelector("#dlg").innerHTML : "") + "§" + f + "§" + document.body.children.length + document.body.className + "§" + (document.querySelector("#aktp") || {}).className + "§" + document.querySelector("#sres").className,
  sc: v ? v.scrollTop : 0, txt: v ? v.innerText.slice(0, 4000) : "", err: [...document.querySelectorAll("#toast .err")].map(e => e.textContent), toast: document.querySelector("#toast").children.length, leer: !v || v.innerText.trim().length < 3, errbox: v ? [...v.querySelectorAll(".err")].filter(e => e.offsetParent).map(e => e.innerText.slice(0, 200)) : [], akt: document.activeElement && document.activeElement.id } });
async function pruefen(knopf){ status.tick();
 for(const e of js.splice(0)) await fund("JavaScript", e, {knopf});
 const pflicht = await page.evaluate(() => [...document.querySelectorAll("#toast .err")].map(e => e.textContent)).then(L => L.some(x => PFLICHT.test(x)));
 /* Logo suchen: Die erfundene Website des Teststands antwortet nicht, die Absage ist richtig */
 for(const e of http.splice(0)) if(!(pflicht && /^4/.test(e)) && !/^409 \/api\/v3\/org-logo .*"op":"find"/.test(e)) await fund(/^5/.test(e) ? "Serverfehler" : "Abgelehnt", e, {knopf});
 const s = await stand();
 if(await page.$("#zr")){   /* Zeitreise und Projektweg liegen über allem: aufbauen lassen, schließen, danach ist die App wieder da */
  await page.waitForFunction(() => !window.ZR || !ZR.offen() || ZR.stand().da || /3D/.test((document.querySelector("#zrld") || {}).textContent || ""), null, {timeout: 60000}).catch(() => fund("Zeitreise", "baut sich nicht auf", {knopf}));
  s.html += "§zr"; s.leer = false; await page.click("#zrx").catch(() => {}); await schlaf(200); if(await page.$("#zr")) await fund("Zeitreise", "lässt sich nicht schließen", {knopf}) }
 for(const e of s.err) if(!PFLICHT.test(e)) await fund("Fehlermeldung", e, {knopf}); for(const e of s.errbox) await fund("Fehlerkasten", e, {knopf});
 await page.evaluate(() => document.querySelectorAll("#toast .err").forEach(e => e.remove()));
 if(s.leer && !s.ovl) { await schlaf(1500); if((await stand()).leer) await fund("Leere Seite", "Seite " + s.page + " zeigt nichts", {knopf}) }
 return s }
/* Bleibt „Lade …“ stehen? */
async function fertig(knopf){ for(let i = 0; i < 24; i++){ const t = await page.evaluate(() => { const o = (document.querySelector("#ovl") || document.body).classList.contains("on"); return ((document.querySelector(".view.on") || {}).innerText || "") + (o ? document.querySelector("#dlg").innerText : "") }); if(!LADEN.test(t)) return true; await schlaf(500) }
 await fund("Lädt endlos", "Nach 12 Sekunden steht noch „Lade …“ da", {knopf}); return false }

/* Unter der festen Leiste auf Heute gilt ein Knopf als sichtbar: dann bis zur Mitte rollen, wie ein Mensch es tut */
const frei = e => { const b = e.getBoundingClientRect(), t = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2), l = t && t.closest(".hvl"); if(l && !l.contains(e)) e.scrollIntoView({block: "center"}) };
/* Klick mit sichtbarer Mausbewegung auf die Mitte; meldet, wenn etwas anderes darüber liegt */
async function klick(h, knopf){
 await h.scrollIntoViewIfNeeded({timeout: 2000}).catch(() => {}); await h.evaluate(frei).catch(() => {}); const b = await h.boundingBox(); if(!b || b.width < 2 || b.height < 2) return "weg";
 let x = b.x + b.width / 2, y = b.y + b.height / 2;
 const ok = await h.evaluate((el, [x, y]) => { const t = document.elementFromPoint(x, y); if(!t) return "außerhalb"; if(el === t || el.contains(t)) return ""; const a = t.closest("[data-act]"); if(t.contains(el) && !a) return ""; return "verdeckt von " + t.tagName + "." + String(t.className && t.className.baseVal !== undefined ? t.className.baseVal : t.className).slice(0, 50) + "#" + t.id }, [x, y]).catch(() => "weg");
 if(ok === "weg") return "weg";
 if(ok) { if(ok !== "außerhalb"){ const r = await h.evaluate(el => { const R = [...el.getClientRects()]; for(const r of R) for(const [a, c] of [[.5, .5], [.2, .5], [.8, .5], [.5, .2], [.5, .8]]){ const x = r.left + r.width * a, y = r.top + r.height * c, t = document.elementFromPoint(x, y); if(t && (t === el || el.contains(t))) return [x, y] } return null }).catch(() => null); if(!r) { await fund("Verdeckt", ok, {knopf}); return "verdeckt" } [x, y] = r } else return "außerhalb" }
 await page.mouse.move(maus[0], maus[1]); await page.mouse.move(x, y, {steps: 4}); maus = [x, y]; await page.mouse.down(); await schlaf(15); await page.mouse.up(); return "" }
const name = d => `${d.act}${d.arg ? ":" + d.arg.slice(0, 40) : ""} „${d.txt}“`;
const liste = wo => page.evaluate(wo => { const r = document.querySelector(wo); if(!r) return []; return [...r.querySelectorAll("[data-act],summary,a[href],[onclick]")].map((e, i) => { const b = e.getBoundingClientRect(), cs = getComputedStyle(e); return {i, tag: e.tagName, act: e.dataset.act || e.tagName.toLowerCase(), arg: e.dataset.arg || "", txt: (e.innerText || e.title || e.getAttribute("aria-label") || e.placeholder || "").trim().replace(/\s+/g, " ").slice(0, 50), type: e.type || "", vis: b.width > 2 && b.height > 2 && cs.visibility !== "hidden" && cs.opacity !== "0" && !e.disabled && !!e.getClientRects().length, on: e.classList.contains("on") } }).filter(d => d.vis) }, wo);
const griff = async (wo, d) => { const hs = await page.$$(wo + " [data-act]," + wo + " summary," + wo + " a[href]," + wo + " [onclick]"); for(const h of [hs[d.i], ...hs].filter(Boolean)){ const m = await h.evaluate(e => [e.dataset.act || e.tagName.toLowerCase(), e.dataset.arg || ""]).catch(() => null); if(m && m[0] === d.act && m[1] === d.arg) return h } return null };

async function zustaende(){
 const st = await page.evaluate(() => ({set: ST_GROUPS.flatMap(g => g[1]), hb: HB.map(x => x.id), proj: (S.pipeline || []).map(p => p.name || p.project).filter(Boolean).slice(0, 3), pages: PAGES.filter(p => !p.wp || S.app.workplace).map(p => p.id), rad: typeof RADV !== "undefined" ? RADV.map(v => v[0]) : []}));
 const Z = []; for(const p of st.pages){ if(p === "kontakte") Z.push(["kontakte", "p"], ["kontakte", "o"], ["kontakte", "l"]); else if(p === "radar") st.rad.forEach(r => Z.push(["radar", "radView:" + r])); else if(p === "bilanz") ["kern", "zeit", "bilanz"].forEach(r => Z.push(["bilanz", "bilV:" + r])); else if(p === "board") Z.push(["board", "bView:kanban"], ["board", "bView:datum"], ["board", "bView:client"], ["board", "bView:project"], ["board", "bView:sort"]); else if(p === "themen") Z.push(["themen", "thV:karte"], ["themen", "thV:trend"]); else Z.push([p, ""]) }
 st.proj.forEach(p => Z.push(["wp", p])); st.set.forEach(s => Z.push(["einstellungen", s])); st.hb.forEach(s => Z.push(["handbuch", s])); Z.push(["papierkorb", ""]);
 return Z.filter(z => !OHNE.includes(z[0])).filter(z => !NUR.length || NUR.some(n => n === z[0] || n === z[0] + "|" + z[1])) }

/* ---------- Teil 1: alle Wege zwischen den Seiten ---------- */
async function wege(){
 await laden("heute"); const seiten = await page.evaluate(() => [...document.querySelectorAll("#rail [data-act]")].filter(e => e.offsetParent && ["page", "settings"].includes(e.dataset.act)).map(e => e.dataset.arg || "einstellungen"));
 const knopf = p => p === "einstellungen" ? '#rail [data-act="settings"]' : `#rail [data-act="page"][data-arg="${p}"]`;
 for(const a of seiten) for(const b of seiten){ if(a === b) continue; if(NUR.length && !NUR.includes(a)) continue; seite = a; schritt = a + " → " + b;
  await klick(await page.$(knopf(a)), "Seitenleiste " + a); await schlaf(120); const e = await klick(await page.$(knopf(b)), "Seitenleiste " + b); zahl.wege++; if(e) await fund("Klick", e, {knopf: "Seitenleiste " + b});
  await schlaf(200); const s = await pruefen("Seitenleiste " + b); if(s.page !== b && !(b === "wp" && s.page === "wp")) await fund("Falsches Ziel", `Klick auf ${b} landet auf ${s.page}`, {knopf: b});
  if(a === seiten[0]){ await fertig("Seitenleiste " + b); const tabs = await liste("#head"); for(const t of tabs.filter(t => ["page", "subTab", "radView", "thV", "bView"].includes(t.act))){ schritt = b + " › Reiter " + t.txt; const h = await griff("#head", t); if(!h) continue; await klick(h, name(t)); zahl.wege++; await ruhe(); await fertig(name(t)); await pruefen(name(t)); await page.evaluate(() => { if($("#ovl").classList.contains("on")) dlgCloseNow() }) } } }   // „Dokument erstellen“ öffnet ein Fenster statt einer Seite
 /* Zurück und Vor müssen dieselbe Folge rückwärts und vorwärts zeigen */
 await laden("heute"); schritt = "Zurück/Vor"; const folge = ["eingang", "wp", "board", "woche", "kunden", "tage", "radar", "bilanz"].filter(p => seiten.includes(p)); for(const p of folge){ await klick(await page.$(knopf(p)), p); await schlaf(350) }
 for(let i = folge.length - 2; i >= 0; i--){ await page.evaluate(() => history.back()); await schlaf(450); const s = await stand(); if(s.page !== folge[i]) await fund("Zurück", `erwartet ${folge[i]}, gezeigt ${s.page}`, {knopf: "Zurück"}) }
 for(let i = 1; i < folge.length; i++){ await page.evaluate(() => history.forward()); await schlaf(450); const s = await stand(); if(s.page !== folge[i]) await fund("Vor", `erwartet ${folge[i]}, gezeigt ${s.page}`, {knopf: "Vor"}) } }

/* ---------- Teil 2: jeder Knopf jeder Seite ---------- */
async function einKnopf(z, wo, d, vor){
 const kn = name(d); schritt = (vor ? vor + " › " : "") + kn; const h = await griff(wo, d); if(!h) return null;
 const v = await stand(), r0 = reqN, chosen = d.act === "tsel" && await h.evaluate(e => !!e.closest(".cur")); /* Aufgabe ist schon ausgewählt */ const e = await klick(h, kn); if(e) return null; ABD.geklickt.add(d.act);
 await schlaf(260); let s = await pruefen(kn); let anders = s.page !== v.page || s.ovl !== v.ovl || s.html !== v.html || s.toast !== v.toast || s.sc !== v.sc || s.akt !== v.akt || reqN !== r0;
 if(!anders && !d.on && !chosen && d.type !== "text"){ await schlaf(900); s = await pruefen(kn); anders = s.page !== v.page || s.ovl !== v.ovl || s.html !== v.html || s.toast !== v.toast || s.sc !== v.sc || s.akt !== v.akt || reqN !== r0; if(!anders) await fund("Ohne Wirkung", "Klick verändert nichts", {knopf: kn}) }
 await fertig(kn); return s }
async function knoepfe(){
 await laden("heute"); const Z = await zustaende(); console.log(Z.length + " Ansichten");
 for(const z of Z){ seite = z.filter(Boolean).join(" › "); if(status.skip(seite)){ console.log("übersprungen: " + seite); continue } status.beat(seite); schritt = "öffnen"; await laden(z[0], z[1]); await fertig("öffnen"); await pruefen("öffnen");
  const L = await liste("#views .view.on"), je = {}; const W = L.filter(d => { if(LASSEN.test(d.act) || d.tag === "SELECT") return false; je[d.act] = (je[d.act] || 0) + 1; return je[d.act] <= (/^(page|subTab|radView|stTab|setTab|hbSel)$/.test(d.act) ? LIMIT_TAB : LIMIT) });
  for(const d of W){ await hin(z[0], z[1]); if((await stand()).ovl) await page.evaluate(() => dlgClose()); zahl.knoepfe++;
   const s = await einKnopf(z, "#views .view.on", d); if(!s) { if(js.length || (await stand()).page !== z[0]) await laden(z[0], z[1]); continue }
   /* ⋯-Menüs: jeden Eintrag wählen, und in dem Dialog, der sich dann öffnet, jeden Knopf */
   if(!s.ovl && await page.$(".wppm")){ for(const m of (await liste(".wppm")).filter(x => !LASSEN.test(x.act))){
     const auf = async tief => { await laden(z[0], z[1]); const h = await griff("#views .view.on", d); if(!h || await klick(h, name(d))) return false; await schlaf(350); if(!tief) return !!(await page.$(".wppm")); const g = await griff(".wppm", m); if(!g || await klick(g, name(m))) return false; await schlaf(600); return (await stand()).ovl };
     if(!(await auf(0))) break; zahl.dialogknoepfe++; const r = await einKnopf(z, ".wppm", m, name(d)); if(!r || !r.ovl) continue;
     for(const x of (await liste("#dlg")).filter(x => !LASSEN.test(x.act) && x.tag !== "SELECT").slice(0, LIMIT_DLG)){ if(!(await stand()).ovl && !(await auf(1))) break; zahl.dialogknoepfe++; await einKnopf(z, "#dlg", x, name(d) + " › " + name(m)) } } await laden(z[0], z[1]); continue }
   if(s.ovl){ const D = (await liste("#dlg")).filter(x => !LASSEN.test(x.act) && x.tag !== "SELECT").slice(0, LIMIT_DLG);
    for(const x of D){ if(!(await stand()).ovl){ await laden(z[0], z[1]); const h = await griff("#views .view.on", d); if(!h || await klick(h, name(d))) break; await schlaf(500) } zahl.dialogknoepfe++; await einKnopf(z, "#dlg", x, name(d)) } }
   if(zahl.knoepfe % 12 === 0 || (await stand()).page !== z[0]) await laden(z[0], z[1]) }
  console.log(`${seite}: ${W.length} Knöpfe, Funde gesamt ${funde.length}`); status.done(seite) } }

/* ---------- Teil 3: lange Zufallswege ---------- */
async function zufall(){
 for(let l = 0; l < LAEUFE; l++){ let x = (START + l) * 7919; const rnd = n => { x = (x * 1103515245 + 12345) & 0x7fffffff; return Math.floor(x / 0x7fffffff * n) }; await laden("heute"); const weg = [];
  for(let i = 0; i < SCHRITTE; i++){ zahl.zufall++; const s0 = await stand(); seite = "Zufall " + (START + l); const w = rnd(100);
   if(w < 5){ schritt = "Zurück"; await page.evaluate(() => history.back()); await schlaf(200); if(!page.url().startsWith(URL_)) await laden("heute") } else if(w < 7){ schritt = "Vor"; await page.evaluate(() => history.forward()) } else if(w < 11){ schritt = "Esc"; await page.keyboard.press("Escape") }
   else if(w < 14 && !s0.ovl){ schritt = "Suche"; const q = await page.$("#q"); if(q && !(await klick(q, "Suche"))){ await q.fill(["an", "stadt", "daten", "pro"][rnd(4)]); await schlaf(300); const t = await liste("#sres"); if(t.length){ const h = await griff("#sres", t[rnd(t.length)]); h && await klick(h, "Treffer") } } }
   else { const wo = s0.ovl ? "#dlg" : w < 32 ? "#rail" : w < 42 ? "#head" : "#views .view.on"; const L = (await liste(wo)).filter(d => !LASSEN.test(d.act) && d.tag !== "SELECT"); if(!L.length){ if(s0.ovl) await page.keyboard.press("Escape"); continue }
    const d = L[rnd(L.length)]; schritt = `${s0.page}: ${name(d)}`; const h = await griff(wo, d); if(h) await klick(h, name(d)) }
   weg.push(schritt); await schlaf(130 + rnd(500)); const a = funde.length; await pruefen(schritt); if(i % 5 === 0) await fertig(schritt); for(let k = a; k < funde.length; k++) funde[k].weg = weg.slice(-8);
   if((await stand()).page !== s0.page && /^\/(?!$)/.test(new URL(page.url()).pathname)) await laden("heute") } console.log("Zufallslauf " + (START + l) + " fertig, Funde gesamt " + funde.length) } }

(async () => { const browser = await chromium.launch(process.env.CHROME ? {executablePath: process.env.CHROME} : {}); await neu(browser); const t0 = Date.now();
 for(const [n, f] of [["wege", wege], ["knoepfe", knoepfe], ["zufall", zufall]]) if(TEILE.includes(n)) try { await f() } catch(e){ await fund("Testabbruch", String(e.stack || e)) }
 fs.writeFileSync(path.join(OUT, "funde.json"), JSON.stringify({zahl, dauer_s: Math.round((Date.now() - t0) / 1000), funde}, null, 1));
 console.log(JSON.stringify(zahl), "Funde:", funde.length, funde.some(f => Object.values(f).includes("Testabbruch")) ? "Abgebrochen nach s:" : "Dauer s:", Math.round((Date.now() - t0) / 1000)); await browser.close(); process.exit(funde.length ? 1 : 0) })();
