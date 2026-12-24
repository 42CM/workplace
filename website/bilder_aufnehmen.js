/* Nimmt die Bilder der Website aus dem Beispiel-Workplace (website/beispiel_wirtschaft.py) neu auf.

   node website/bilder_aufnehmen.js <adresse> <de|en> <zielordner> [name,name …]

   Vorher den Beispiel-Workplace mit --daten anlegen und server.py darauf starten (BRIEFING_DATA). Die Uhr des Servers steht
   dabei über libfaketime auf Freitag, 18.12.2026, 10:25 Uhr (FAKETIME="@2026-12-18 10:25:30"), damit Termin und Vorbereitung passen.
   Die Handy-Bilder kommen aus handy_bilder.js. */
const {chromium} = require("playwright"), path = require("path"), fs = require("fs");
const [URL_, L, ZIEL, NUR] = process.argv.slice(2);
if(!URL_ || !L || !ZIEL){ console.error("Aufruf: node bilder_aufnehmen.js <adresse> <de|en> <zielordner> [namen]"); process.exit(2) }
const DOK = "Projekte/Muster Logistik GmbH/Datenplattform/Dokumente/Projektstand Datenplattform November.pptx";
const set = (tab, db) => ["einstellungen", ([t, d]) => { stTab = t; store.set("sttab", t); if(d) DB.view = d; go("einstellungen") }, [tab, db]];
/* Inbox mit zwei Rückfragen und dem letzten Lauf. Die Angaben sind erfunden und stehen nur in der Seite, im Beispiel-Ordner ändert sich nichts. */
const INBOX = L => { const de = L === "de", P = "Projekte/Muster Logistik GmbH/Datenplattform/Dokumente", E = S.eingang, d = (rel, kb) => ({rel, top: rel, kb}), t = (a, b) => de ? a : b;
  const N = [t("Fachartikel Lagerlogistik.pdf", "Article warehouse logistics.pdf"), t("Vorlage Strategie.pptx", "Template strategy.pptx")], ab = (name, id, frage) => ({name, id, ziel: P + "/" + name, projekt: "Datenplattform", da: true, datei: true, notiz: ["Projekte/Muster Logistik GmbH/Datenplattform/Datenplattform.md", "Tage/2026/2026-12/2026-12-18.md"], frage});
  Object.assign(E, {upload: N, upload_top: N.map(n => ({name: n, dir: false, n: 1})), upload_files: 2, upload_all: [d(N[0], 440), d(N[1], 3180)], braindump: [], voice: "", vorschlag: {
    [N[0]]: {titel: t("Automatisierung im Lager, Beispiele aus drei Betrieben", "Warehouse automation, examples from three companies"), grund: t("Der Artikel passt zur Datenplattform, nennt das Projekt aber nicht.", "The article fits the data platform but does not name the project."), notizen: [t("Drei Betriebe berichten von kürzeren Wegen im Lager.", "Three companies report shorter routes in the warehouse.")], ziel: P, projekt: "Datenplattform", alt: [], gelesen: true, frage: t("Soll der Artikel in die nächste Vorstandsvorlage?", "Should the article go into the next board paper?")},
    [N[1]]: {titel: t("Foliensatz für Strategie-Workshops", "Slide deck for strategy workshops"), grund: t("Die Vorlage ist allgemein und passt zu mehreren Projekten.", "The template is general and fits several projects."), notizen: [t("Zwölf Folien mit Ablauf und Übungen.", "Twelve slides with agenda and exercises.")], ziel: P, projekt: "Datenplattform", alt: [], gelesen: true, frage: ""}},
    ergebnis: {protokoll: "", frueher: [], laeufe: [{art: "dateien", ok: true, von: "2026-12-18T10:18", at: "2026-12-18T10:21", offen: N.map(name => ({name})), abgelegt: [ab(t("Angebot Sensorik.pdf", "Quote sensors.pdf"), "a1", ""), ab(t("Kennzahlen November.xlsx", "Figures November.xlsx"), "a2", "")]}]}});
  rail(); R.eingang() };
/* Je Bereich der Einstellungen ein Bild. Der Pfad des Beispiel-Ordners wird im Bild neutral gezeigt. */
const REITER = ["allg", "profil", "look", "energie", "ordner", "vorl", "sicher", "handy", "quellen", "kanaele", "kal", "vorb", "erin", "spick", "claude", "leser", "ueber"];
const NEUTRAL = de => { const t = s => s.replace(/(\/tmp|\/home|[A-Z]:)[^\s"„“<]*/g, x => de ? "D:\\Notizen" : "D:\\Notes");
  const w = document.createTreeWalker(document.querySelector("#v-einstellungen"), NodeFilter.SHOW_TEXT); while(w.nextNode()) if(/(\/tmp|\/home)\//.test(w.currentNode.data)) w.currentNode.data = t(w.currentNode.data);
  document.querySelectorAll("#v-einstellungen input").forEach(i => { if(/(\/tmp|\/home)\//.test(i.value)) i.value = t(i.value); if(/(\/tmp|\/home)\//.test(i.placeholder)) i.placeholder = t(i.placeholder) }) };
/* Name → Seite, dazu bei Bedarf eine Handlung im Fenster */
const B = {
  heute: ["", async () => { for(const n of ["Vortrag Datenkultur", "Rahmenvertrag", "Datenplattform"]){ await WPACT.wpGo(n); await new Promise(r => setTimeout(r, 1500)) } go("heute") }], eingang: ["eingang", INBOX, L], board: ["board"], woche: ["woche"], beitraege: ["beitraege"], tage: ["tage"], events: ["events"], news: ["news"],
  themen: ["themen"], radar: ["radar", () => ACT.radView("kunde")], netz: ["netz"], pipeline: ["pipeline"], aufm: ["aufm"], pstat: ["pstat"], kmap: ["kmap"],
  kunden: ["kunden", () => ACT.kSel("Beispiel Maschinenbau AG")], papierkorb: ["papierkorb"], kontakte: ["", async () => { ACT.subTab("kontakte|p"); await new Promise(r => setTimeout(r, 1500)); [...document.querySelectorAll('#v-kontakte [data-act="ktSel"]')].find(x => /Weber, Anna/.test(x.textContent) && !/Webers/.test(x.textContent)).click() }], datenbank: set("db", "daten"), einstellungen: set("allg"), look: set("look"),
  /* Kontakte › Zu ergänzen: zwei Personen mit Vorschlägen der KI (der Ersatz für die KI liefert erfundene Funde) */
  vorschlag: ["", async () => { KT.tab = "l"; GAP.f = "alle"; go("kontakte"); await new Promise(r => setTimeout(r, 2500)); const i = [...document.querySelectorAll('.gapr[data-typ="person"]')].slice(0, 2).map(z => z.dataset.id); await API("/api/v2/stamm", {nur: i});
    for(let n = 0; n < 40 && !document.querySelector(".gapr .vor"); n++){ await new Promise(r => setTimeout(r, 1000)); ACT.gapReload() } }],
  bilanz: ["bilanz"], zeitreise: ["heute", () => zeitreise({art: "reise"})], projektweg: ["", async () => { await WPACT.wpGo("Datenplattform"); zeitreise({art: "weg", name: "Datenplattform"}) }],
  spiel: ["heute", () => zeitreise({art: "reise"})], playful: ["heute", () => zeitreise({art: "reise"})],
  handbuch: ["handbuch", () => ACT.hbSel("heute")], status: ["heute", () => ACT.status()],
  wp: ["", () => WPACT.wpGo("Datenplattform")], werk: ["werk", t => { const b = document.querySelector("#wk_brief"); b.value = t; b.dispatchEvent(new Event("input", {bubbles: true}));
    const k = document.querySelector("#wk_kunde"); k.value = "Muster Logistik GmbH"; k.dispatchEvent(new Event("change", {bubbles: true})) },
    L === "de" ? "Projektstand Datenplattform für den Vorstand, 10 Folien, in der Vorlage von Muster Logistik" : "Project status Datenplattform for the board, 10 slides, in the template of Muster Logistik"]};
/* So sieht ein Bereich auf einem eingerichteten Rechner aus: KI und Aufnahme bereit, Beispielkurve, neutrale Ordner, keine Autorenzeile */
const BEREIT = {claude: async () => { await ACT.kiCheck(); for(let n = 0; n < 30 && (SET.claude || {}).status !== "ok"; n++) await new Promise(r => setTimeout(r, 1000)); SET.rec_ok = true; R.einstellungen() }, energie: () => ACT.enPre("Morgenmensch"),
  ueber: () => { SET.program_dir = "C:\\…\\Programs\\Workplace"; SET.data_dir = "C:\\…\\Workplace"; SET.app.update_source = "D:\\Downloads\\Workplace"; R.einstellungen(); document.querySelector("#v-einstellungen .about div > span").remove() },
  quellen: async () => { if(QD && QD.err){ await ACT.qAnlegen(); await new Promise(r => setTimeout(r, 800)) } [...document.querySelectorAll("#v-einstellungen span")].forEach(x => { if(/^(Fehler|Error)$/.test(x.textContent.trim())) x.remove() }) }};
for(const t of REITER) B["st-" + t] = set(t);
/* Erster Start: das Beispiel für neue Nutzer (beispiel.py) mit Station 2 des Rundgangs. Es entsteht im Benutzerordner des Servers, danach geht es zurück in den Beispiel-Workplace. */
B.start = ["", async () => { await API("/api/v2/setup/beispiel", {}); store.set("rg", 1) }];
const SETS = ["klassisch", "siebdruck", "natur", "weltraum", "bunt", "sanft", "pixel", "nuechtern"];
fs.mkdirSync(ZIEL, {recursive: true});
(async () => {
  const br = await chromium.launch({args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]}), will = n => !NUR || NUR.split(",").includes(n);
  const neu = async (o = {}) => { const c = await br.newContext({viewport: {width: 1440, height: 900}, deviceScaleFactor: 1.25, locale: L === "de" ? "de-DE" : "en-GB", timezoneId: "Europe/Berlin", ...o});
    const p = await c.newPage(); await p.clock.install({time: new Date("2026-12-18T10:25:40+01:00")}); p.on("pageerror", e => console.log("FEHLER", e.message)); return p };
  const ruhe = async p => { await p.waitForLoadState("networkidle").catch(() => {}); await p.waitForTimeout(1300) };
  const foto = async (p, n) => { await p.evaluate(() => { document.activeElement && document.activeElement.blur(); document.querySelector("#toast") && (document.querySelector("#toast").innerHTML = "") }); await p.mouse.move(1, 899);
    await p.waitForTimeout(250); await p.screenshot({path: path.join(ZIEL, n + ".jpg"), type: "jpeg", quality: 88}); console.log(n) };
  const start = async p => { await p.goto(URL_ + "/"); await p.waitForFunction(() => { try { return !!S && document.querySelector("#ldr").classList.contains("off") } catch(e){ return false } }, null, {timeout: 40000}); await ruhe(p) };
  /* Das Spiel: Büro 3085 hinter der Tür der ersten Etappe, ohne Einblendungen */
  const spiel = async p => { await p.locator("#zrsp").click(); await p.waitForFunction(() => window.SPIEL && SPIEL.offen(), null, {timeout: 20000}); await p.evaluate(() => { SPIEL.steht(true); SPIEL.start(0); const g = SPIEL.lauf(); g.dr = null; g.L.ei = g.L.eis.find(q => q.art === "weltall"); g.h.x = g.L.ei.x; SPIEL.betrete(g); let z = 4; for(let i = 0; i < 172; i++){ SPIEL.zeit(z += 1 / 60); SPIEL.schritt(g, 1 / 60, {r: 1, sprung: i === 60 || i === 142, halt: 1}) } g.unver = g.blende = 0; SPIEL.malen() }); await p.addStyleTag({content: "#sp #spt, #sp #spk{visibility:hidden}"}) };
  let p = await neu(); await start(p);
  for(const [n, [s, f, a]] of Object.entries(B)) if(will(n)){ if(s) await p.evaluate(x => go(x), s); await ruhe(p); if(f){ await p.evaluate(f, a); await ruhe(p) } if(n === "heute" || n === "bilanz") await p.waitForFunction(() => hvB(), null, {timeout: 60000}).then(() => p.waitForTimeout(400));
    if(n === "start"){ await start(p); await p.waitForFunction(() => hvB(), null, {timeout: 60000}); await foto(p, n); await p.evaluate(async () => { ACT.rgEnde(); await API("/api/v2/setup/beispiel/ende", {}); await load(true) }); continue }
    if(n === "datenbank") await p.waitForFunction(() => document.querySelectorAll("#v-einstellungen tbody tr").length > 3, null, {timeout: 20000}).catch(() => console.log("Datenbank ohne Zeilen"));
    const zr = {zeitreise: ["karten", 47], projektweg: [null, 46], playful: ["galaxie", 51, 1], spiel: ["karten", 34]}[n];
    if(zr){ await p.waitForFunction(() => window.ZR && ZR.stand().da, null, {timeout: 60000}); await p.evaluate(([v, u, map]) => { if(v) document.querySelector(`#zr [data-si=${v}]`).click(); const a = document.querySelector("#zrp"); if(ZR.stand().spielt) a.click(); ZR.fest(u, undefined, map) }, zr); await p.waitForTimeout(500) }
    if(n.startsWith("st-")){ const f = BEREIT[n.slice(3)]; if(f){ await p.evaluate(f, L === "de"); await ruhe(p) } await p.evaluate(NEUTRAL, L === "de") } if(n === "spiel") await spiel(p); await foto(p, n); if(zr) await p.evaluate(() => ZR.zu()); if(n === "status"){ await p.evaluate(() => ACT.aktClose()) } }
  if(SETS.some(t => will("design-" + t))){ await p.evaluate(() => go("heute"));
    for(const t of SETS) if(will("design-" + t)){ await p.evaluate(x => ACT.themeSet(x), t); await ruhe(p); await p.evaluate(() => dlgCloseNow()); await p.waitForTimeout(500); await foto(p, "design-" + t) }
    await p.evaluate(() => ACT.themeSet("klassisch")); await ruhe(p); await p.evaluate(() => dlgCloseNow()) }
  if(will("dokfenster")){ await p.goto(URL_ + "/?dok=" + encodeURIComponent(DOK)); await ruhe(p); await p.waitForTimeout(2000); await p.evaluate(() => ACT.dwGo("4")); await ruhe(p);
    await p.fill("#dwtx", L === "de" ? "Kürzer, Zahl fett" : "Shorter, number in bold"); await foto(p, "dokfenster") }
  if(will("projektplan")){ await p.goto(URL_ + "/project?name=Datenplattform"); await p.waitForFunction(() => { try { return !!V } catch(_){ return false } }); await p.evaluate(async de => { const save = async (table, data, id) => (await API("/api/v3/plan", {op: "save", project: name, table, data, id})).new, t = (a, b) => de ? a : b;
      if(!V.packages.length){ const m1 = await save("milestone", {name: t("Datenmodell abgestimmt", "Data model agreed"), due_on: "2026-12-11"}), m2 = await save("milestone", {name: t("Pilot läuft an zwei Standorten", "Pilot running at two sites"), due_on: "2027-02-26"}), who = V.people.map(x => x.name), A = [[t("Datenquellen erfassen", "Record data sources"), m1, "2026-11-16", "2026-11-27", 4, "done"], [t("Datenmodell entwerfen", "Design data model"), m1, "2026-11-30", "2026-12-11", 6, "done"], [t("Schnittstelle zur Lagersoftware bauen", "Build interface to warehouse software"), m2, "2026-12-14", "2027-01-22", 9, "active"], [t("Dashboard für die Standortleitung", "Dashboard for site managers"), m2, "2027-01-18", "2027-02-12", 7, "open"], [t("Pilot begleiten", "Support the pilot"), m2, "2027-02-15", "2027-02-26", 5, "open"]]; let i = 0, last = null;
        for(const [n, m, a, b, d, s] of A){ last = await save("work_package", {name: n, milestone_id: m, starts_on: a, ends_on: b, planned_days: d, status: s, responsible_id: who[i++ % who.length] || null, done_when: t("Abnahme liegt vor", "Accepted"), after: last ? [last] : []}) }
        const n = (await API("/api/v3/plan", {op: "view", project: name}));
        for(const x of n.loose.slice(0, 3)) await API("/api/v3/plan", {op: "link", project: name, tid: x.tid, package: n.packages[2].id}); if(n.meetings[0]) await API("/api/v3/plan", {op: "meeting", project: name, id: n.meetings[0].id, package: n.packages[2].id}) } }, L === "de"); await p.evaluate(() => projectOpen("Datenplattform", "")); await p.evaluate(() => chain); await ruhe(p); await foto(p, "projektplan") }
  if(will("praesentation")){ await p.goto(URL_ + "/?dok=" + encodeURIComponent(DOK)); await ruhe(p); await p.waitForTimeout(2000); await p.evaluate(() => { DW.cur = 4; return dwPraes(4) }); await p.waitForFunction(() => document.querySelector(".dwprb img"), null, {timeout: 30000}); await ruhe(p); await p.evaluate(() => dwPrWach(60000)); await foto(p, "praesentation"); await p.evaluate(() => dwPrEnde()) }
  if(will("spick")){ p = await neu({viewport: {width: 380, height: 560}, deviceScaleFactor: 2}); await p.goto(URL_ + "/float"); await ruhe(p); await foto(p, "spick") }
  await br.close();
})().catch(e => { console.error(e); process.exit(1) });
