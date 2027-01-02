/* The browser part of linktest.py: clicks through clients, contacts and projects like a person and compares what is written on the screen with the second count.

   node werkzeuge/tests/linktest.js <address> <expected.json> <output folder>

   expected.json comes from linktest.py. The screen shows numbers only, names stand in findings.json in the output folder, each finding with a picture. */
const {chromium} = (() => { try { return require("playwright") } catch { return require("playwright-core") } })(), fs = require("fs"), path = require("path");
const [URL_, EXP, OUT] = process.argv.slice(2), want = JSON.parse(fs.readFileSync(EXP, "utf8")), found = []; let good = 0, page;
fs.mkdirSync(OUT, {recursive: true});
const text = sel => page.$$eval(sel, E => E.map(e => e.innerText.trim())), low = L => L.map(x => x.toLowerCase().normalize("NFC")).sort();
async function same(kind, where, name, a, b){ if(JSON.stringify(a) === JSON.stringify(b)){ good++; return }
 const f = `bild-${found.length + 1}.png`; found.push({kind, page: where, name, text: `${JSON.stringify(a)} statt ${JSON.stringify(b)}`, picture: f}); await page.screenshot({path: path.join(OUT, f)}).catch(() => {}) }
const box = async title => page.evaluate(t => { const b = [...document.querySelectorAll("#v-kunden .kub")].find(x => (x.querySelector("h4") || {innerText: ""}).innerText.replace(/^\s+/, "").startsWith(t)); if(!b) return null;
 return {n: +((b.querySelector("h4 small") || {}).innerText || 0), empty: !!b.querySelector(".empty"), names: [...b.querySelectorAll(".kuq b a, .kuq b")].filter(e => e.tagName === "A").map(e => e.innerText.trim())} }, title);
const ago = d => page.evaluate(d => klAgo(klTage(d)), d), day = d => page.evaluate(d => dm(d), d);
const click = async (sel, arg) => page.evaluate(([sel, arg]) => { const e = [...document.querySelectorAll(sel)].find(x => x.dataset.arg === arg); if(e) e.click(); return !!e }, [sel, arg]);

(async () => { const b = await chromium.launch(process.env.CHROME ? {executablePath: process.env.CHROME} : {}), errors = [];
 page = await b.newPage({viewport: {width: 1440, height: 1000}}); page.on("pageerror", e => errors.push(String(e).slice(0, 200)));
 await page.goto(URL_); await page.waitForFunction(() => typeof S !== "undefined" && S && S.kunden, null, {timeout: 120000});
 await page.evaluate(() => { dlgCloseNow(); go("kunden") }); await page.waitForSelector("#v-kunden .klr", {timeout: 60000}); await page.waitForTimeout(1500);
 for(const [name, w] of Object.entries(want.clients)){
  await same("last contact", "Kundenliste", name, await page.evaluate(n => { const e = [...document.querySelectorAll("#v-kunden .klr")].find(x => x.dataset.arg === n); return e && e.querySelector(".klt").innerText.trim() }, name), await ago(w.last));
  if(!await click("#v-kunden .klr", name)){ await same("missing project", "Kundenliste", name, "fehlt", "Eintrag"); continue }
  await page.waitForFunction(n => (document.querySelector("#v-kunden .kuht b") || {}).innerText === n, name, {timeout: 15000}).catch(() => {});
  const line = (await text("#v-kunden .ktfad"))[0] || "", said = line.match(/letzter Kontakt (\d\d\.\d\d\.)/);
  if(line) await same("last contact", "Der Faden", name, said ? said[1] : "", w.last ? await day(w.last) : "");
  const staff = await box("Ansprechpartner"), notes = await box("Aus den Daily Notes"), talks = await box("Gespräche");
  await same("foreign person", "Ansprechpartner", name, low(staff ? staff.names : []), low(w.people));
  await same("empty box", "Aus den Daily Notes", name, !!notes && !notes.empty, w.sections > 0);
  await same("missing conversation", "Gespräche", name, talks ? talks.n : 0, w.talks);
  /* the page of a client and the board count the same open tasks */ const tile = (await text("#v-kunden .kustats div")).find(t => /Aufgaben?$/.test(t)) || "";
  await same("tasks", "Kundenseite und Board", name, parseInt(tile) || 0, await page.evaluate(n => allTasks().filter(t => taskKunde(t) === n).length, name));
  /* only what was found in notes, the tags of the user may be anything */ await page.evaluate(() => { const e = document.querySelector('#v-kunden [data-act="tagMore"]'); if(e) e.click() });
  const tags = low((await text("#v-kunden .kutags .dtag.hint [data-noi18n]")).map(t => t.replace(/^[+\s#]+/, ""))), own = low(w.tags);
  await same("foreign tag", "Kundenseite", name, tags.filter(t => !own.includes(t)), []);
 }
 await page.evaluate(() => { dlgCloseNow(); go("kontakte"); ACT.ktTab && ACT.ktTab("p") }); await page.waitForFunction(() => document.querySelector("#v-kontakte .klr"), null, {timeout: 30000}).catch(() => {}); await page.waitForTimeout(800);
 for(const [name, w] of Object.entries(want.people)) await same("last contact", "Kontakte", name, await page.evaluate(n => { const e = [...document.querySelectorAll("#v-kontakte .klr")].find(x => x.dataset.arg === n); return e && e.querySelector(".klt").innerText.trim() }, name), await ago(w.last));
 /* A promise to several people names all of them, on the page of the project as on the board */
 for(const z of await page.evaluate(() => (S.zusall || []).filter(z => z.project && /, /.test(z.person)).slice(0, 5).map(z => ({tid: z.tid, text: z.text, person: z.person, project: z.project})))){
  const got = await page.evaluate(async z => ((await API("/api/v2/wp/view", {name: z.project})).zus || []).filter(x => x.text === z.text).map(x => x.person), z); if(got.length) await same("missing person", "Projektseite, Zusage", z.text, got[0], z.person) }
 /* Every client the board offers is a real one, and a deleted person is gone from the open project at once. Only in the invented vault, because it changes data. */
 await page.evaluate(() => go("board")); await page.waitForSelector("#bkunde"); await same("foreign section", "Board, Filter nach Kunden", "", await page.evaluate(() => { const real = new Set((S.kunden || []).map(k => k.name)); return [...document.querySelectorAll("#bkunde option")].slice(1).map(o => o.innerText).concat([...document.querySelectorAll(".kbk p span")].map(e => e.innerText)).filter(n => /^(Daily Notes|Sonstige)$/.test(n)) }), []);
 if(want.invented){ await page.evaluate(() => go("wp")); await page.waitForSelector(".wpppl .ppr b", {timeout: 20000}); const staff = () => text(".wpppl .ppr b"), who = (await staff())[0];
  await page.evaluate(n => { go("kontakte"); ACT.ktSel(n) }, who); await page.waitForFunction(n => KT.v && KT.v.name === n, who, {timeout: 15000}); await page.evaluate(() => { ACT.ktDel() }); await page.waitForFunction(n => KT.sel !== n, who, {timeout: 15000});
  await page.evaluate(() => go("wp")); await same("foreign person", "Projektseite nach dem Löschen", who, (await staff()).includes(who), false) }
 for(const e of [...new Set(errors)]) found.push({kind: "script error", page: "", name: "", text: e});
 await b.close(); fs.writeFileSync(path.join(OUT, "findings.json"), JSON.stringify(found, null, 1));
 console.log(`${good} Angaben am Bildschirm stimmen, ${found.length} weichen ab`); for(const k of [...new Set(found.map(f => f.kind + "|" + f.page))]) console.log(`  ${found.filter(f => f.kind + "|" + f.page === k).length} × ${k.replace("|", ", ")}`);
 process.exit(found.length ? 1 : 0) })().catch(e => { console.error(String(e).slice(0, 300)); process.exit(2) });
