/* Feldtest „heute“, Teil 6: ungewohnte Abläufe. Schreiben im Notiz-Editor (Einfügen, Zeilenenden, Pfeiltasten), Datei während der Bearbeitung geändert, Verweiszeile abbrechen, zu langer Hinweis, weitere Aufgaben eines Kunden, englischer Kalender */
const fs = require("fs"), path = require("path");
(async () => {
const T = await require("./today-base.js")("today-6"), {page, ok, wait, click, part, act, post, until} = T, K = page.keyboard;
T.expect(/^409 \/api\/(v2\/note\/save|hint) /);   /* geänderte Datei, zu langer Hinweis */
const d0 = T.day(0), day = `Tage/${d0.slice(0, 4)}/${d0.slice(0, 7)}/${d0}.md`, PRJ = "Projekte/Stadt Musterstadt/Datenplattform/Datenplattform.md";
const START = "# Tag\n\nEins zwei drei\n- Punkt\n- [ ] Aufgabe\n1. erstens\n\n| A | B |\n|---|---|\n| 1 | 2 |\n```\ncode *a* [[x]]\n```\nLetzte **fett** [[A|B]] Ende";
const paste = t => page.evaluate(t => { const d = new DataTransfer(); d.setData("text/plain", t); document.activeElement.dispatchEvent(new ClipboardEvent("paste", {clipboardData: d, bubbles: true, cancelable: true})) }, t);
const open = async () => { await page.evaluate(() => { NV.edit = false; dlgCloseNow() }); T.write(day, START); await click(act("dnToday")); await until(() => T.sees("#nvwe")); await wait(200) };
const caret = (i, off) => page.evaluate(([i, off]) => { const c = document.querySelectorAll("#nvwe .wec")[i]; c.focus(); const r = document.createRange(); r.setStart(c.firstChild || c, off); r.collapse(true); const s = getSelection(); s.removeAllRanges(); s.addRange(r) }, [i, off]);
const save = () => click('#dlg .nvh ' + act("nvSave")), saved = async () => { await save(); await wait(400); return T.file(day) };
/* Eine Bearbeitung, danach muss genau dieser Text in der Datei stehen. Seit 2.7.0 bekommt die Aufgabe dabei ihre Nummer, sonst darf nichts dazukommen. */
const unnumbered = t => t.replace(/^(- \[ \] Aufgabe) 🆔 A-\d+$/m, "$1");
const edit = async (name, i, off, run, want) => { await open(); await caret(i, off); await run(); const t = await saved(); ok(name, unnumbered(t) === want, t) }, rep = (a, b) => START.replace(a, b);

await part("Notiz-Editor: Schreiben", async () => { await T.go("tage");
 await edit("Ein Zeichen: sonst bleibt alles gleich", 2, 5, () => K.type("X"), rep("Eins zwei", "Eins Xzwei"));
 await edit("Mehrere Zeilen mitten im Satz einfügen", 2, 5, () => paste("aa\nbb\ncc"), rep("Eins zwei drei", "Eins aa\nbb\ncczwei drei"));
 await edit("Enter in einer Tabelle beginnt eine neue Zeile", 7, 9, async () => { await K.press("End"); await K.press("Enter"); await K.type("| 3 | 4 |") }, rep("| A | B |\n", "| A | B |\n| 3 | 4 |\n"));
 await edit("Enter im Codeblock beginnt eine neue Zeile", 11, 3, async () => { await K.press("End"); await K.press("Enter"); await K.type("mehr") }, rep("[[x]]\n", "[[x]]\nmehr\n"));
 await edit("Rücktaste am Listenanfang: Zeichen weg, Schreibmarke bleibt vorn", 3, 0, async () => { await K.press("Backspace"); await K.type("Z") }, rep("- Punkt", "ZPunkt"));
 await edit("Pfeil nach unten führt in die nächste Zeile", 2, 0, async () => { await K.press("ArrowDown"); await K.press("End"); await K.type("!") }, rep("- Punkt", "- Punkt!"));
 await edit("Pfeil nach oben führt in die Zeile davor", 3, 0, async () => { await K.press("ArrowUp"); await K.press("End"); await K.type("!") }, rep("drei\n", "drei!\n")) });

await part("Notiz-Editor: Verweiszeile abbrechen", async () => { await open(); await caret(2, 4); await click(act("weLink", "nvwe")); ok("Verweiszeile offen", await T.sees("#weli")); await page.locator("#weli").fill("Anna"); await click(act("weLinkNo"));
 ok("Abbrechen schließt nur die Verweiszeile", !(await T.sees("#weli")) && await T.sees("#nvwe")); await K.type("Q"); const t = await saved(); ok("Weiterschreiben an derselben Stelle, kein Verweis", unnumbered(t) === rep("Eins zwei", "EinsQ zwei"), t) });

await part("Notiz-Editor: Datei zwischendurch geändert", async () => { const AUS = START + "\nvon außen", stoss = async () => { await open(); await caret(2, 4); await K.type("Q"); T.write(day, AUS); await save(); ok("Hinweis mit Auswahl", await until(() => T.sees(act("nvKonfMein")))); ok("Datei bleibt bis zur Entscheidung", T.file(day) === AUS, T.file(day)) };
 await stoss(); await T.shot("konflikt"); await click(act("nvKonfNeu")); await wait(500); ok("Neu laden zeigt den Text aus der Datei", (await T.txt("#dlg")).includes("von außen") && T.file(day) === AUS, await T.txt("#dlg"));
 await stoss(); await click(act("nvAskKeep")); ok("Weiter bearbeiten: Text ist noch da", /EinsQ zwei/.test(await page.evaluate(() => weText("nvwe")))); await save(); await until(() => T.sees(act("nvKonfMein"))); await click(act("nvKonfMein")); ok("Meinen Text speichern", await until(() => T.file(day) === rep("Eins zwei", "EinsQ zwei")), T.file(day));
 await page.evaluate(() => { NV.edit = false; dlgCloseNow() }); await page.evaluate(p => noteView(p), day); await until(() => T.sees("#dlg .nvb")); T.write(day, AUS); await click(act("nvEdit")); await until(() => T.sees("#nvwe")); ok("Bearbeiten nimmt den Stand der Datei", /von außen/.test(await page.evaluate(() => weText("nvwe")))); await page.evaluate(() => { NV.edit = false; dlgCloseNow() }) });

await part("Hinweis zum Termin", async () => { const tomorrow = new Date(Date.now() + 864e5), f = path.join(T.WORK, "vault/System/calendar.ics"), D = T.iso(tomorrow).replace(/-/g, "");
 fs.writeFileSync(f, fs.readFileSync(f, "utf8").replace("END:VCALENDAR", `BEGIN:VEVENT\r\nUID:hint1@example.org\r\nDTSTART:${D}T100000\r\nDTEND:${D}T110000\r\nSUMMARY:Gespräch Hinweisprobe\r\nEND:VEVENT\r\nEND:VCALENDAR`)); const key = async () => (Object.values((await T.ui()).weekev || {}).flat().find(e => e.title === "Gespräch Hinweisprobe") || {}).key; await T.reload(); await until(async () => !!(await key()), 20000); const k = await key(); await T.reload();
 const note = async () => JSON.stringify((await T.ui()).weekev).includes("Kurz und gut") || JSON.stringify(await T.ui()).includes("Kurz und gut");
 await page.evaluate(k => ACT.hint(k), k); await page.locator("#hintt").fill("x".repeat(4001)); await click(act("hintSave", k)); ok("Zu langer Hinweis: Meldung", await T.toast(/zu lang/), await T.toasts()); ok("Der Text bleibt im Fenster", (await page.inputValue("#hintt")).length === 4001);
 await page.locator("#hintt").fill("Kurz und gut"); await click(act("hintSave", k)); ok("Hinweis gespeichert, Fenster zu", await until(async () => !(await T.dlg()))); ok("Hinweis steht am Termin", await until(note, 9000)) });

await part("Kunde: weitere Aufgaben", async () => { T.write(PRJ, T.file(PRJ).trimEnd() + "\n\n## Mehr\n\n" + Array.from({length: 9}, (_, i) => `- [ ] Zusatzaufgabe ${i + 1}`).join("\n") + "\n"); await T.take(/^Zusatzaufgabe/, 9); await T.reload(); await until(async () => (await T.ui()).boardT.filter(t => /Zusatzaufgabe/.test(t.text)).length === 9, 15000);
 const n = (await T.ui()).boardT.filter(t => t.kunde === "Stadt Musterstadt").length;
 for(const v of ["kanban", "datum"]){ await T.go("board"); await click(act("bView", v)); await page.evaluate(() => { kSel = "Stadt Musterstadt"; go("kunden") }); await T.reload(); const b = page.locator(act("kuTasks", "Stadt Musterstadt")); ok(v + ": Knopf nennt den Rest", (await b.innerText().catch(() => "")) === `und ${n - 7} weitere`, [await b.innerText().catch(() => ""), n]); await click(act("kuTasks", "Stadt Musterstadt"));
  const cards = () => page.evaluate(() => [PAGE, document.querySelector("#bkunde").value, bSicht().length, [...document.querySelectorAll("#v-board .cnt")].reduce((a, e) => a + (parseInt(e.textContent) || 0), 0)]); ok(v + ": nur Aufgaben dieses Kunden", await until(async () => { const c = await cards(); return c[0] === "board" && c[1] === "Stadt Musterstadt" && c[2] === n }), await cards()); await T.shot("kunde-" + v); await page.goBack(); ok(v + ": Zurück führt zum Kunden", await until(() => page.evaluate(() => PAGE === "kunden" && kSel === "Stadt Musterstadt"))) } });

await part("Englische Oberfläche: Kalender", async () => { await post("/api/settings", {app: {lang: "en"}}); await T.load(); await T.go("woche"); await click(act("calN", "4")); await wait(400); const h = await T.txt("#head .pl2"), k = await T.txt("#v-woche .calkw"); ok("Kopf bei vier Wochen ist übersetzt", /CW \d+ to \d+/.test(h) && !/Termine|Vorbereitung/.test(h), h); ok("Wochen über dem Kalender", /^CW \d+–\d+$/.test(k.trim()), k); const L = await page.evaluate(() => ["Sa 02.01. 10:00 Gespräch", "(Mo 04.01.)"].map(x => t(x))); ok("Wochentage mit Datum", L.join("|") === "Sat 02.01. 10:00 Gespräch|(Mon 04.01.)", L); await post("/api/settings", {app: {lang: "de"}}) });
await T.end() })();
