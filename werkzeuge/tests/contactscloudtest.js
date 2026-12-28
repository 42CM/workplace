/* Adressbuch einer Nextcloud über die Oberfläche: verbinden, Vorschläge prüfen, übernehmen, „Braucht dich“, neu verbinden, trennen, Englisch.
   Die Nextcloud ist ein Stellvertreter (cloud_stand_in.py), den der Test selbst startet.

   python werkzeuge/tests/teststand.py <arbeitsordner> --port 8801
   node werkzeuge/tests/contactscloudtest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
*/
const {chromium} = require("playwright"), {spawn} = require("child_process"), fs = require("fs"), path = require("path");
const [URL_, DIR, OUT] = process.argv.slice(2);
if(!URL_ || !DIR || !OUT){ console.log("Aufruf: contactscloudtest.js <adresse> <arbeitsordner> <ergebnisordner>"); process.exit(2) }
let errors = 0; const ok = (n, x, d) => { console.log((x ? "ok     " : "FEHLER ") + n + (x || d == null ? "" : " · " + JSON.stringify(d))); if(!x) errors++ };
const PORT = +new URL(URL_).port + 1000, CLOUD = "http://127.0.0.1:" + PORT, tel = n => "0511" + " 0000" + n;       // erfundene Nummern
const card = (n, l) => `BEGIN:VCARD\r\nVERSION:3.0\r\nN:${n.split(" ").slice(1).join(" ")};${n.split(" ")[0]};;;\r\nFN:${n}\r\n${l.join("\r\n")}\r\nEND:VCARD`;
const BOOK = [card("Kim Neumann", ["ORG:Stadt Musterstadt;", "TITLE:Sachbearbeitung", "TEL;TYPE=WORK:" + tel(2)]), card("Robin Neu", ["ORG:Neue Werke GmbH;"]), card("Mira Privat", ["TEL;TYPE=HOME:" + tel(3)])];
const cloud = (what, body) => fetch(CLOUD + "/test/" + what, {method: "POST", body: body ? JSON.stringify(body) : ""}).then(r => r.json());
(async () => { fs.mkdirSync(OUT, {recursive: true}); const srv = spawn(process.platform === "win32" ? "python" : "python3", [path.join(__dirname, "cloud_stand_in.py"), String(PORT)], {stdio: ["ignore", "pipe", "inherit"]}); process.on("exit", () => srv.kill());
 await new Promise((r, no) => { srv.stdout.once("data", r); srv.once("exit", () => no(Error("Der Stellvertreter startet nicht"))) }); await cloud("cards", BOOK);
 const b = await chromium.launch(), p = await b.newPage({viewport: {width: 1280, height: 860}, locale: "de-DE"}); p.setDefaultTimeout(20000); p.on("pageerror", e => ok("Keine JS-Fehler", false, e.message));
 const shot = n => p.screenshot({path: path.join(OUT, n + ".png")}), text = () => p.innerText("#cimc"), people = () => p.evaluate(() => API("/api/v3/kern/rows", {typ: "person"}).then(r => Object.fromEntries(r.rows.map(x => [x.name, x])))), ready = () => p.waitForFunction(() => typeof S !== "undefined" && S && S.app);
 const needs = () => p.evaluate(async () => { AKT.d = await API("/api/v2/aktiv", {}).catch(() => AKT.d); return aktDich().filter(x => x.arg === "kimport").map(x => x.t) });
 await p.goto(URL_); await ready(); await p.evaluate(() => { document.querySelectorAll("#ovl.on").forEach(x => x.classList.remove("on")); go("kimport") }); await p.waitForSelector("#cimaddr"); const before = Object.keys(await people()).length; await shot("start");
 await p.click('[data-act="cimLink"]'); ok("Ohne Adresse kommt ein Hinweis", /Adresse deiner Nextcloud angeben/.test(await p.innerText("#v-kimport .werr")));
 await p.fill("#cimaddr", "http://cloud.example.org"); await p.keyboard.press("Enter"); await p.waitForFunction(() => /https/.test(CIM.err)); ok("Unverschlüsselt wird abgelehnt, die Eingabe bleibt", await p.inputValue("#cimaddr") === "http://cloud.example.org");
 await p.fill("#cimaddr", CLOUD); await p.click('[data-act="cimLink"]'); await p.waitForSelector('[data-act="cimCancel"]'); await shot("warten"); ok("Browser zur Anmeldung geöffnet", fs.readFileSync(path.join(DIR, "geoeffnet.log"), "utf8").includes(CLOUD + "/index.php/login/v2/flow/x"));
 await cloud("confirm"); await p.waitForSelector('[data-act="cimLook"]'); ok("Verbunden, Vorschläge gezählt", /2 Vorschläge/.test(await text()) && /1 Person ohne Organisation/.test(await text()), await text()); await shot("verbunden"); ok("Lesen speichert nichts", Object.keys(await people()).length === before);
 ok("Steht unter „Braucht dich“", (await needs()).join() === "2 Vorschläge aus deinem Adressbuch", await needs());
 await p.click('[data-act="cimLook"]'); await p.waitForFunction(() => CIM.st === "review"); ok("Vorausgewählt ist nur die bekannte Organisation", await p.innerText('[data-act="cimGo"]') === "1 Kontakt übernehmen", await p.innerText('[data-act="cimGo"]')); await shot("vorschlaege");
 await p.click('[data-act="cimGo"]'); await p.waitForFunction(() => CIM.st === "done"); let P = await people(); ok("Übernommen ist nur die Auswahl", P["Kim Neumann"] && P["Kim Neumann"].telefon === tel(2) && !P["Robin Neu"] && !P["Mira Privat"]);
 await cloud("cards", [BOOK[0].replace(tel(2), tel(9)), BOOK[1], BOOK[2]]); await p.click('[data-act="cimNew"]'); await p.waitForSelector('[data-act="cimNow"]'); await p.click('[data-act="cimNow"]'); await p.waitForFunction(() => CIM.cs.n === 2); P = await people(); ok("Geänderte Nummer ist nur ein Vorschlag", P["Kim Neumann"].telefon === tel(2));
 await p.click('[data-act="cimLook"]'); await p.waitForFunction(() => CIM.st === "review"); await p.click('[data-cimg="change"] .vih'); ok("Alt und neu nebeneinander", (await p.innerText('[data-cimg="change"]')).includes(tel(2)) && (await p.innerText('[data-cimg="change"]')).includes(tel(9))); await p.click('[data-act="cimNew"]');
 await cloud("revoke"); await p.waitForSelector('[data-act="cimNow"]'); await p.click('[data-act="cimNow"]'); await p.waitForSelector('[data-act="cimAgain"]'); ok("Beendeter Zugriff wird erklärt", /nicht mehr lesen/.test(await text())); ok("Auch unter „Braucht dich“", /nicht mehr lesen/.test((await needs()).join())); await shot("abgelehnt");
 await p.click('[data-act="cimAgain"]'); await p.waitForSelector('[data-act="cimCancel"]'); await cloud("confirm"); await p.waitForSelector('[data-act="cimLook"]'); ok("Neu verbunden ohne neue Adresse", await p.evaluate(() => CIM.cs.on && !CIM.cs.denied));
 /* Englisch */
 await p.evaluate(() => ACT.langSet("en")); await p.waitForFunction(() => window.LANG === "en"); await ready(); await p.evaluate(() => go("kimport")); await p.waitForSelector('[data-act="cimLook"]'); await p.waitForTimeout(400);
 const german = sel => p.evaluate(s => { const re = /[äöüß]|\b(der|die|das|und|nicht|wird|dein|deiner|Kontakte|Personen|Vorschläge)\b/, L = [], w = document.createTreeWalker(document.querySelector(s), 4); while(w.nextNode()){ const n = w.currentNode; if(re.test(n.textContent) && !n.parentElement.closest("[data-noi18n]")) L.push(n.textContent.trim()) } return L }, sel);
 ok("Englisch: verbunden", !(await german("#cimc")).length, await german("#cimc")); await p.click("#cimc summary"); await p.click('[data-act="cimCut"]'); await p.waitForTimeout(300); ok("Englisch: Rückfrage", !(await german("#dlg")).length, await german("#dlg"));
 await p.click('[data-act="cimCutGo"]'); await p.waitForSelector("#cimaddr"); await p.waitForTimeout(300); ok("Getrennt, übernommene Kontakte bleiben", !!(await people())["Kim Neumann"] && !(await needs()).length); ok("Englisch: getrennt", !(await german("#cimc")).length, await german("#cimc")); await shot("getrennt");
 for(const w of [1280, 900]){ await p.setViewportSize({width: w, height: 860}); ok(`Nichts läuft seitlich hinaus bei ${w}`, await p.evaluate(() => { const v = document.querySelector("#v-kimport"); return v.scrollWidth <= v.clientWidth + 1 })) }
 const log = await fetch(CLOUD + "/test/log").then(r => r.json()); ok("Am Adressbuch wurde nur gelesen", log.filter(x => x[1].includes("/dav/")).every(x => ["PROPFIND", "REPORT"].includes(x[0]))); ok("App-Passwort zurückgegeben", log.some(x => x[0] === "DELETE" && x[1].endsWith("/core/apppassword")));
 await b.close(); console.log(errors ? errors + " Fehler" : "Alles in Ordnung"); process.exit(errors ? 1 : 0) })().catch(e => { console.error(e); process.exit(2) });
