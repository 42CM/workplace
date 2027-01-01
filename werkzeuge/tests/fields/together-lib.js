/* Gemeinsames für together.js und together-2.js: Text aller Seiten einsammeln und vergleichen */
const read = r => r.evaluate(() => { const v = document.querySelector(".view.on") || document.body, L = [v.innerText]; v.querySelectorAll("input:not([type=checkbox]),textarea").forEach(e => e.offsetParent && L.push(e.value)); v.querySelectorAll("select").forEach(e => e.offsetParent && e.selectedOptions[0] && L.push(e.selectedOptions[0].textContent)); v.querySelectorAll("svg text").forEach(e => L.push(e.textContent)); return L.join("\n").replace(/[ \u00a0\t]+/g, " ") });
module.exports = T => { const {page, wait} = T;
 const calm = async (r, ms = 5000) => { let a = "", n = 0; const t = Date.now(); while(Date.now() - t < ms){ await wait(130); const b = await read(r).catch(() => ""); if(b && b === a){ if(++n > 1) return b } else n = 0; a = b } return a };
 const FR = ["order", "goals", "packages", "team", "tender", "document", "costs", "contracts", "board", "work", "strands", "schedule", "log", "effort", "finance", "invoices"];
 const V = {
  heute: async () => { await T.go("heute"); return calm(page) },
  board: async () => { await T.go("board"); return calm(page) },
  pipeline: async () => { await T.go("pipeline"); return calm(page) },
  pstat: async () => { await page.evaluate(() => { dlgCloseNow(); RAD.more = "plist"; go("pstat") }); await page.waitForFunction(() => !/Lade|Lese ich|wird gelesen/.test(document.querySelector("#v-pstat").innerText)).catch(() => 0); await wait(900); return calm(page) },
  woche: async () => { await page.evaluate(() => { dlgCloseNow(); go("woche"); if(calN !== 4) ACT.calN("4") }); await wait(500); return calm(page) },
  kunden: async c => { await T.go("kunden"); const l = page.locator(`#v-kunden [data-act=kSel][data-arg="${c.org}"]`); if(await l.count()) { await l.first().click(); await wait(400) } await page.evaluate(() => document.querySelectorAll('#v-kunden [data-act="fold"][aria-expanded="false"]').forEach(b => b.click())); return calm(page) },
  person: async c => { await T.go("kontakte", "p"); const l = page.locator(`#v-kontakte [data-act=ktSel][data-arg="${c.person}"]`); if(await l.count()) { await l.first().click(); await wait(500) } return calm(page) },
  organisation: async c => { await T.go("kontakte", "o"); const l = page.locator(`#v-kontakte [data-act=ktOSel][data-arg="${c.org}"]`); if(await l.count()) { await l.first().click(); await wait(500) } return calm(page) },
  alle: async () => { await page.evaluate(() => { dlgCloseNow(); go("wp"); WP.all || WPACT.wpAll() }); await wait(500); const s = await page.locator(".wpallp").innerText().catch(() => ""); await page.evaluate(() => { WP.all = false; R.wp() }); return s },
  ueberblick: async c => { await page.evaluate(() => { WP.tab = "home" }); await T.project(c.project); await page.evaluate(() => { FOLD.add("p|" + WP.name + "|points"); WP.tab = "home"; R.wp() }); return calm(page) },
  notizen: async c => { await page.evaluate(() => { WP.tab = "home" }); await T.project(c.project); await T.click('.wptabs [data-arg="notes"]'); await wait(400); return calm(page) },
  dokumente: async c => { await page.evaluate(() => { WP.tab = "home" }); await T.project(c.project); await T.click('.wptabs [data-arg="docs"]'); await wait(400); return calm(page) },
  suche: async c => { let s = ""; for(const q of [c.project, c.person, c.org, c.event]) { if(!q) continue; await page.fill("#q", q); await wait(500); s += "\n[" + q + "]\n" + await page.evaluate(() => { const L = document.querySelector("#sres.on"); return L ? L.innerText : "" }) } await page.fill("#q", ""); await page.keyboard.press("Escape"); return s }
 };
 for(const g of ["contracts", "offers", "orders", "invoices", "documents"]) V["ctl " + g] = async () => { await T.go(g); await page.waitForFunction(g => PAGE === g && CT.d, g).catch(() => 0); await wait(500); return calm(page) };
 for(const g of FR) V["plan " + g] = async c => { const f = await T.embed(c.project, g); if(!f) return ""; await f.waitForFunction(n => V && V.project.name === n, c.project).catch(() => 0); const k = await f.evaluate(() => page).catch(() => ""); const s = await calm(f); return k === g ? s : s };
 /* seen: alle Ansichten lesen (oder nur die genannten) */
 const seen = async (c, only) => { const o = {}; for(const k of only || Object.keys(V).filter(k => c.live || !(k.startsWith("plan ") || ["ueberblick", "notizen", "dokumente"].includes(k)))) try { o[k] = await V[k](c) } catch(e){ T.ok("Ansicht lesbar: " + k, false, String(e.message).slice(0, 200)); o[k] = "" } return o };
 return {seen, V, FR, calm, read} };
