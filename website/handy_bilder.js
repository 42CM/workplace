/* Bilder der Handy-App für die Website, nur mit erfundenen Beispieldaten.
   Aufruf: node website/handy_bilder.js   (braucht Playwright)
   Die echte App aus unterwegs/ läuft im Browser. Der Webspace wird durch ein lokal verschlüsseltes Paket ersetzt. */
const {chromium} = require("playwright");
const fs = require("fs"), path = require("path");
const APP = path.join(__dirname, "..", "unterwegs"), ZIEL = path.join(__dirname, "bilder");
const TYP = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".webmanifest": "application/json", ".jpg": "image/jpeg", ".woff2": "font/woff2"};
const T = (key, start, end, titel, kunde, mehr) => Object.assign({key, start: "2026-12-" + start, end: "2026-12-" + end, titel, kunde}, mehr || {});
const ref = n => ({path: "Beispiel.md", line: n, raw: ""});
const abst = T("a", "18T10:30", "18T11:30", "Abstimmung Datenplattform", "Muster Logistik GmbH", {
  vorbereitet: true, projekt: "Datenplattform", personen: ["Anna Weber", "Jan Hofmann"], punkte: ["Struktur des Datenkatalogs freigeben", "Zeitplan bis zur Vorstandssitzung"]});
/* Ein Projekt, wie project_card in unterwegs.py es schickt */
const P = (name, kunde, phase, favorit, zuletzt, gruende, termin, offen, personen, meilensteine, bisher, eigen = "") => {
  const vorbereitbar = gruende.some(([k]) => k === "prep"), geplant = [...(termin ? [{d: termin[0], k: "termin", t: termin[1], ...(vorbereitbar ? {warn: 1} : {})}] : []),
    ...offen.filter(x => x[1]).map(([t, d, warn]) => ({d, k: "aufgabe", t, ...(warn ? {warn: 1} : {})})), ...meilensteine.map(([d, t, k]) => ({d, k, t}))].sort((a, b) => a.d.localeCompare(b.d));
  return {id: name, name, kunde, eigen, phase, pausiert: false, favorit, zuletzt, gruende: gruende.map(([k, t]) => ({k, t, s: ""})),
    naechster: termin && {start: termin[0], titel: termin[1], key: name, vorbereitet: false, vorbereitbar, termin: {start: termin[0], title: termin[1]}},
    aufgaben: offen.length, offen: offen.map(([text, tag, warn], i) => ({text, tag, warn: !!warn, ref: {path: name + ".md", line: i, raw: text}})), personen: personen.map(n => ({name: n, org: kunde})),
    geplant, geplant_n: geplant.length, bisher: bisher.map(([d, t, k]) => ({d, k, t})), bisher_n: bisher.length};
};
const SPIEGEL = {
  v: 5, stand: "2026-12-18T10:25:00", vorname: "Alex", naechstes: abst,
  tage: [{datum: "2026-12-18", termine: [T("w", "18T09:00", "18T09:30", "Wochenplanung", ""), abst, T("t", "18T16:00", "18T16:30", "Telefonat Rahmenvertrag", "Beispiel Maschinenbau AG")]}],
  aufgaben: [{text: "Zahlen von Tom Schulz einarbeiten", projekt: "Rahmenvertrag", ref: ref(1)}],
  kunden: [
    {name: "Probe Handel KG", aktiv: true, year: [5, 7, 8, 8, 7, 6, 6, 4, 3, 2, 1, 0], tage: 34, zusagen: [{mine: true, person: "Petra Lang", text: "Ablauf Workshop senden", faellig: "2026-12-21"}], zusagen_n: 1, personen: ["Petra Lang"]},
    {name: "Muster Logistik GmbH", aktiv: true, year: [1, 2, 2, 4, 3, 5, 5, 4, 6, 7, 8, 9], tage: 1, zusagen: [{mine: false, person: "Jan Hofmann", text: "Liste der Datenquellen", faellig: "2026-12-18"}], zusagen_n: 1, personen: ["Anna Weber", "Jan Hofmann"]},
    {name: "Beispiel Maschinenbau AG", aktiv: true, year: [2, 2, 3, 3, 5, 4, 4, 6, 5, 7, 6, 8], tage: 2, zusagen: [], zusagen_n: 0, personen: ["Tom Schulz", "Lea Kraus"]}],
  projekte: [
    P("Datenplattform", "Muster Logistik GmbH", "Beauftragt", true, "2026-12-17", [["prep", "Termin in 3 Tagen ohne Vorbereitung"]], ["2026-12-21T10:00", "Lenkungskreis"],
      [["Folien an Anna Weber schicken", "2026-12-18", true], ["Zeitplan Phase 2 abstimmen", "2026-12-28"], ["Angebot für Workshop prüfen", ""]], ["Anna Weber", "Jan Hofmann"], [["2027-01-08", "Phase 1 abgeschlossen", "meilenstein"]],
      [["2026-12-17", "Workshop Datenquellen", "gespraech"], ["2026-12-15", "Entwurf Zielbild.docx", "dokument"], ["2026-12-14", "Umfrage ausgewertet", "erledigt"], ["2026-12-10", "Abstimmung Schnittstellen", "termin"]]),
    P("Rahmenvertrag", "Beispiel Maschinenbau AG", "Angebot", true, "2026-12-16", [["due", "2 Aufgaben mit Frist vorbei"]], ["2026-12-23T16:00", "Telefonat Rahmenvertrag"], [["Konditionen prüfen", "2026-12-15", true], ["Zahlen von Tom Schulz einarbeiten", "2026-12-16", true]], ["Tom Schulz"], [], [["2026-12-16", "Abstimmung Konditionen", "gespraech"]]),
    P("Fachbuch", "", "In Arbeit", true, "2026-12-17", [], null, [["Kapitel 3 gegenlesen", "2026-12-30"]], [], [], [["2026-12-17", "Kapitel 2 fertig", "erledigt"]], "Eigenes Projekt"),
    P("Onlineshop", "Probe Handel KG", "Beauftragt", false, "2026-11-24", [["still", "Seit drei Wochen still"]], null, [["Ablauf Workshop senden", "2026-12-29"]], ["Petra Lang"], [], [["2026-11-24", "Auftakt", "gespraech"]]),
    P("Ersatzteil-Portal", "Beispiel Maschinenbau AG", "Beauftragt", false, "2026-12-14", [], ["2027-01-12T09:00", "Auftakt"], [], ["Lea Kraus"], [], [["2026-12-14", "Vorgespräch", "gespraech"]]),
    P("Lagerbestand", "Muster Logistik GmbH", "Beauftragt", false, "2026-12-15", [], null, [], ["Jan Hofmann"], [], [["2026-12-15", "Datenmodell.xlsx", "dokument"]])],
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
  for (const tab of ["heute", "kunden", "projekte", "projekt", "personen", "horizont"]) {
    await p.click(`[data-tab=${{personen: "kunden", projekt: "projekte"}[tab] || tab}]`);
    if (tab === "personen") await p.click("[data-kt=personen]");
    if (tab === "projekt") await p.click('[data-art=projekt][data-id="Datenplattform"]');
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
