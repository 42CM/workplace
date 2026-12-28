/* Bilder der Handy-App für die Website, nur mit erfundenen Beispieldaten.
   Aufruf: node website/handy_bilder.js   (braucht Playwright)
   Die echte App aus unterwegs/ läuft im Browser. Der Webspace wird durch ein lokal verschlüsseltes Paket ersetzt. */
const {chromium} = require("playwright");
const fs = require("fs"), path = require("path");
const APP = path.join(__dirname, "..", "unterwegs"), ZIEL = path.join(__dirname, "bilder");
const TYP = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".webmanifest": "application/json"};
const T = (key, start, end, titel, kunde, mehr) => Object.assign({key, start: "2026-12-" + start, end: "2026-12-" + end, titel, kunde}, mehr || {});
const ref = n => ({path: "Beispiel.md", line: n, raw: ""});
const abst = T("a", "18T10:30", "18T11:30", "Abstimmung Datenplattform", "Muster Logistik GmbH", {
  vorbereitet: true, projekt: "Datenplattform", personen: ["Anna Weber", "Jan Hofmann"], punkte: ["Struktur des Datenkatalogs freigeben", "Zeitplan bis zur Vorstandssitzung"]});
const SPIEGEL = {
  v: 4, stand: "2026-12-18T10:25:00", vorname: "Alex", naechstes: abst,
  tage: [{datum: "2026-12-18", termine: [T("w", "18T09:00", "18T09:30", "Wochenplanung", ""), abst, T("t", "18T16:00", "18T16:30", "Telefonat Rahmenvertrag", "Beispiel Maschinenbau AG")]}],
  aufgaben: [{text: "Zahlen von Tom Schulz einarbeiten", projekt: "Rahmenvertrag", ref: ref(1)}],
  kunden: [
    {name: "Probe Handel KG", ampel: "y", tage: 24, projekte: 1, naechster: {start: "2026-12-23T13:00", titel: "Workshop Onlineshop"}, zusagen: [{mine: true, person: "Petra Lang", text: "Ablauf Workshop senden", faellig: "2026-12-21"}], personen: ["Petra Lang"]},
    {name: "Muster Logistik GmbH", ampel: "g", tage: 1, projekte: 2, naechster: {start: "2026-12-18T10:30", titel: "Abstimmung Datenplattform"}, zusagen: [{mine: false, person: "Jan Hofmann", text: "Liste der Datenquellen", faellig: "2026-12-18"}], personen: ["Anna Weber", "Jan Hofmann"]},
    {name: "Beispiel Maschinenbau AG", ampel: "g", tage: 1, projekte: 2, naechster: {start: "2026-12-18T16:00", titel: "Telefonat Rahmenvertrag"}, zusagen: [], personen: ["Tom Schulz", "Lea Kraus"]}],
  projekte: [
    {id: "Datenplattform", name: "Datenplattform", kunde: "Muster Logistik GmbH", phase: "Beauftragt", ampel: "g", aufgaben: 3, naechster: {start: "2026-12-18T10:30", titel: "Abstimmung Datenplattform"}, gespraech: {datum: "2026-12-17", titel: "Workshop Datenquellen"}},
    {id: "Rahmenvertrag", name: "Rahmenvertrag", kunde: "Beispiel Maschinenbau AG", phase: "Angebot", ampel: "g", aufgaben: 2, naechster: {start: "2026-12-18T16:00", titel: "Telefonat Rahmenvertrag"}, gespraech: {datum: "2026-12-16", titel: "Abstimmung Konditionen"}},
    {id: "Onlineshop", name: "Onlineshop", kunde: "Probe Handel KG", phase: "Beauftragt", ampel: "y", aufgaben: 4, naechster: {start: "2026-12-23T13:00", titel: "Workshop Onlineshop"}, gespraech: {datum: "2026-11-24", titel: "Auftakt"}}],
  personen_an: true, personen: [
    ["Anna Weber", "Leitung Digitalisierung", "Muster Logistik GmbH"], ["Jan Hofmann", "IT-Leitung", "Muster Logistik GmbH"], ["Lea Kraus", "Einkauf", "Beispiel Maschinenbau AG"],
    ["Petra Lang", "Geschäftsführung", "Probe Handel KG"], ["Tom Schulz", "Vertrieb", "Beispiel Maschinenbau AG"]
  ].map(([name, funktion, org]) => ({name, funktion, orgs: [org], tel: "000 000", mail: "kontakt@example.org", zuletzt: "2026-12-17", projekte: [], zusagen: []})),
  horizont: {tage: 14, news_mehr: 0, events_mehr: 0,
    news: [
      ["18", "Neue Förderung für digitale Lieferketten im Mittelstand", "Wirtschaft Beispielland", ["Muster Logistik GmbH"], ["Förderung"]],
      ["17", "Einheitliche Produktdaten: Was sich 2027 im Handel ändert", "Handelsmagazin Musterstadt", ["Probe Handel KG"], ["Daten"]],
      ["16", "Maschinenbau setzt stärker auf Wartung aus der Ferne", "Technik Beispiel", ["Beispiel Maschinenbau AG"], ["Digitalisierung"]],
      ["15", "Leitfaden zu Datenkatalogen in Unternehmen erschienen", "Verband Beispiel", [], ["Daten"]],
      ["13", "Fachkräfte: Studie zu Weiterbildung in kleinen Betrieben", "Wirtschaft Beispielland", [], ["Weiterbildung"]]
    ].map(([t, titel, quelle, kunden, themen], i) => ({id: "n" + i, datum: "2026-12-" + t, titel, quelle, kunden, themen, text: "Kurztext zur Meldung.", link: "https://www.example.org/" + i})), events: []},
  fristen: [], vorschlaege: [], wichtig: [], laeuft: [], fertig: [], log: []
};
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({viewport: {width: 390, height: 800}, deviceScaleFactor: 2, isMobile: true, hasTouch: true, locale: "de-DE", timezoneId: "Europe/Berlin", serviceWorkers: "block"});
  const p = await ctx.newPage();
  await p.clock.setFixedTime(new Date("2026-12-18T10:26:00+01:00"));
  let paket = null;
  await p.route("http://localhost/**", r => {
    const u = new URL(r.request().url());
    if (u.pathname === "/api.php") return r.fulfill({json: {ok: true, wartet: 0, paket}});
    const f = path.join(APP, path.basename(u.pathname) || "index.html");
    return fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: TYP[path.extname(f)] || "text/plain"}) : r.fulfill({status: 404, body: ""});
  });
  await p.goto("http://localhost/index.html");
  await p.waitForSelector("[data-act=koppeln]");
  paket = await p.evaluate(async sp => {          // Schlüssel anlegen, Gerät eintragen, Tag verschlüsseln (Format wie zu() in app.js)
    const key = await crypto.subtle.generateKey({name: "AES-GCM", length: 256}, false, ["encrypt", "decrypt"]);
    const d = await new Promise((ok, no) => { const r = indexedDB.open("workplace-unterwegs", 1); r.onsuccess = () => ok(r.result); r.onerror = no; });
    await new Promise(ok => { const t = d.transaction("kv", "readwrite"); t.objectStore("kv").put(key, "schluessel"); t.objectStore("kv").put({id: "demo", name: "Handy"}, "geraet"); t.oncomplete = ok; });
    d.close();
    const iv = crypto.getRandomValues(new Uint8Array(12)), enc = new TextEncoder();
    const ct = new Uint8Array(await crypto.subtle.encrypt({name: "AES-GCM", iv, additionalData: enc.encode("workplace-unterwegs/v1/spiegel/demo")}, key, enc.encode(JSON.stringify(sp))));
    let s = String.fromCharCode(1, ...iv); ct.forEach(x => { s += String.fromCharCode(x); });
    return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }, SPIEGEL);
  await p.reload();
  const bild = {};
  for (const tab of ["heute", "kunden", "projekte", "personen", "horizont"]) {
    await p.click(`[data-tab=${tab === "personen" ? "kunden" : tab}]`);
    if (tab === "personen") await p.click("[data-kt=personen]");
    await p.waitForTimeout(300);
    bild[tab] = await p.screenshot({type: "jpeg", quality: 88});
    for (const l of ["de", "en"]) fs.writeFileSync(path.join(ZIEL, l, `handy-${tab}.jpg`), bild[tab]);
  }
  /* Querformat fürs Handbuch: drei Ansichten nebeneinander, gleiche Größe wie die anderen Bilder */
  const q = await b.newPage({viewport: {width: 1800, height: 1125}});
  const src = t => "data:image/jpeg;base64," + bild[t].toString("base64");
  await q.setContent(`<body style="margin:0;height:1125px;display:flex;gap:70px;align-items:center;justify-content:center;background:linear-gradient(120deg,#dfe9ff,#f3f7ff)">
    ${["heute", "projekte", "personen"].map(t => `<img src="${src(t)}" style="height:985px;border:12px solid #0f1b33;border-radius:52px;box-shadow:0 40px 80px -30px rgba(15,27,51,.5)">`).join("")}</body>`);
  await q.waitForTimeout(200);
  for (const l of ["de", "en"]) await q.screenshot({path: path.join(ZIEL, l, "handy.jpg"), type: "jpeg", quality: 85});
  await b.close();
})();
