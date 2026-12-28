/* Ausgangslage für analysis.js und analysis-2.js: Themen, ruhendes Projekt, alte Notizen für den Vergleich, Events, Beitrags-Ideen, LinkedIn-Export,
   voller Kalendertag, Antwort der KI auf Radar-Fragen. Alle Namen sind erfunden. */
const fs = require("fs"), path = require("path");
const iso = n => { const d = new Date(); d.setHours(12); d.setDate(d.getDate() + n); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0") };
const workday = n => { const d = new Date(); d.setDate(d.getDate() + n); while([0, 6].includes(d.getDay())){ d.setDate(d.getDate() + 1); n++ } return n };
const REST = "Altprojekt Beispiel", SPEC = {titel: "Testauswertung", antwort: "Zwei Kunden stehen vorn.", bild: {art: "balken", balken: [{name: "Stadt Musterstadt", wert: 10, ampel: "g", notiz: "nah"}, {name: "Gemeinde Probe", wert: 3, ampel: "y"}]},
 bloecke: [{ampel: "g", titel: "Nah dran", text: "10 Notizen", quellen: "Notizen"}, {ampel: "r", titel: "Zuerst handeln", text: "3 Notizen"}], folgefragen: ["Und im letzten Monat?", "Wer fehlt noch?"]};
module.exports = {iso, workday, REST, SPEC, async seed(T){ const V = path.join(T.WORK, "vault"), put = (rel, t) => { const f = path.join(V, rel); fs.mkdirSync(path.dirname(f), {recursive: true}); fs.writeFileSync(f, t) };
 const ki = path.join(T.WORK, "bin/claude"), src = fs.readFileSync(ki, "utf8"); if(!src.includes("<<<RADAR")) fs.writeFileSync(ki, src.replace('m = re.search("Ändere', `if "Du bist das Radar von" in auftrag:\n    print("<<<RADAR\\n" + json.dumps(json.loads(${JSON.stringify(JSON.stringify(SPEC))})) + "\\nRADAR>>>"); sys.exit(0)\nm = re.search("Ändere`));
 await T.post("/api/v2/wp/act", {op: "project_new", kunde: "Gemeinde Probe", name: REST, ziel: ""}); await T.load(); await T.until(() => T.post("/api/v2/wp/act", {op: "project_status", project: REST, status: "Beauftragt"}), 20000);
 const note = (p, n, t, tags, kind = "Notizen", typ = "notiz") => put(`Projekte/${p}/${kind}/${iso(n)} – ${t}.md`, `---\ntyp: ${typ}\ndatum: ${iso(n)}\ntags: [${tags}]\n---\n# ${t}\n\nErfundener Inhalt mit [[Lea Kraus]].\n`), LB = "Landkreis Beispiel/Strategie 2030", SM = "Stadt Musterstadt/Datenplattform", GP = "Gemeinde Probe/" + REST;
 [-75, -90, -100, -120].forEach((n, i) => note(GP, n, "Altnotiz " + (i + 1), "Papierakte"));
 [-2, -5, -9].forEach((n, i) => note(LB, n, "Datenkultur " + (i + 1), "Datenkultur")); [-3, -6].forEach((n, i) => note(SM, n, "Sensorik " + (i + 1), "Sensorik"));
 for(let n = -110; n > -330; n -= 14) note(n % 4 ? LB : SM, n, "Rückschau " + -n, "Rückschau", "Gespräche", "gespraech");
 fs.appendFileSync(path.join(V, `Projekte/${SM}/Datenplattform.md`), `\n- [x] Quellenliste geprüft ✅ ${iso(-1)}\n- [x] Raum gebucht ✅ ${iso(-8)}\n` + Array.from({length: 5}, (_, i) => `- [ ] Zählpunkt ${i + 1}\n`).join(""));
 fs.appendFileSync(path.join(V, "Projekte/Landkreis Beispiel/Förderantrag/Förderantrag.md"), "\n" + Array.from({length: 4}, (_, i) => `- [ ] Antragspunkt ${i + 1}\n`).join(""));
 const event = {place: "Musterstadt", organizer: "Verband Beispiel"};
 for(const [title, from, to, status] of [["Fachtag Datenkultur", 5, 5, ""], ["Forum Open Data", 20, 21, "dabei"], ["Spätes Treffen", 61, 61, ""]]) T.entry("veranstaltung", {...event, title, starts_on: iso(from), ends_on: iso(to), status});
 ["Datenkultur im Alltag", "Drei Fragen", "Ein Rückblick"].forEach((title, i) => T.entry("beitrag", {title, status: i ? "offen" : "gemerkt", topic: i ? "Allgemein" : "Datenkultur", format: "Text", text: `Erfundener Beitrag ${i + 1}.`}));
 const X = path.join(T.WORK, "linkedin"); fs.mkdirSync(X, {recursive: true}); fs.writeFileSync(path.join(X, "Connections.csv"), "Notes:\n\nFirst Name,Last Name,URL,Email Address,Company,Position,Connected On\nAnna,Weber,,,Stadt Musterstadt,Leitung,01 Dec 2025\nPaula,Probe,,,Stadt Musterstadt,Stabsstelle,02 Dec 2025\nOtto,Muster,,,Fremde Firma GmbH,Vertrieb,03 Dec 2025\n");
 const ics = path.join(V, "System/calendar.ics"), z = (n, h) => iso(n).replace(/-/g, "") + "T" + String(h).padStart(2, "0") + "0000", full = workday(16);
 fs.writeFileSync(ics, fs.readFileSync(ics, "utf8").replace("END:VCALENDAR", Array.from({length: 8}, (_, i) => `BEGIN:VEVENT\r\nUID:v${i}@example.org\r\nDTSTART:${z(full, 8 + i)}\r\nDTEND:${z(full, 9 + i)}\r\nSUMMARY:Volltermin ${i + 1}\r\nLOCATION:Raum 2\r\nEND:VEVENT\r\n`).join("") + "END:VCALENDAR"));
 await T.plan("Datenplattform", {op: "save", table: "milestone", data: {name: "Prüfstein Beispiel", due_on: iso(workday(4))}}).catch(e => console.log("Meilenstein:", e.message));
 await T.post("/api/v2/stand", {}); await T.wait(1500); await T.load(); return {linkedin: X, full} }};
