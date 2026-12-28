/* Feldtest Kontakte, Teil 5: früheren Arbeitgeber entfernen, Daten einer Person endgültig löschen.
   node contacts-5.js <adresse> <arbeitsordner> <ergebnisordner>      (frischer Teststand) */
const kit = require("./kit.js"), fs = require("fs"), path = require("path"), {execFileSync} = require("child_process");
(async () => { const T = await kit("contacts-5"), {page, ok, click, fill, until, post, wait} = T;
const A = (a, g) => `[data-act="${a}"]` + (g === undefined ? "" : `[data-arg="${g}"]`), D = s => "#dlg " + s, K = "#v-kontakte ", NAME = "Fiona Probe", MAIL = "fiona.probe@example.org", note = path.join(T.WORK, "vault/Projekte/Stadt Musterstadt/Datenplattform/Gespräch Probe.md");
const text = s => page.locator(s).locator("visible=true").first().innerText({timeout: 2500}).catch(() => ""), person = async () => (await T.rows("person")).find(r => r.name === NAME), former = async () => (await post("/api/v3/person", {name: NAME})).former || [];
const save = (data, id) => post("/api/v3/kern/do", {op: "save", typ: "person", data, id}), show = async () => { await T.load(); await T.go("kontakte"); await page.evaluate(n => ktOpen(n), NAME); await until(async () => (await text(K)).includes(MAIL)); await wait(400) };

await T.part("Früherer Arbeitgeber", async () => {
 await save({name: NAME, organisation: "Stadt Musterstadt", funktion: "Leitung", email: MAIL, status: "aktiv"}); const p = await person();
 /* am selben Tag wäre der Wechsel eine Korrektur */
 execFileSync("python3", ["-c", "import sqlite3,sys;k=sqlite3.connect(sys.argv[1]);k.execute(\"UPDATE person SET erstellt = '2026-01-10' WHERE id = ?\", (sys.argv[2],));k.commit()", path.join(T.WORK, "vault/System/kern.db"), p.id]); await save({name: NAME, organisation: "Landkreis Beispiel", funktion: "Beratung", email: MAIL, status: "aktiv"}, p.id); ok("Der frühere Arbeitgeber bleibt mit seinem letzten Tag stehen", (await former()).length === 1, await former());
 await show(); ok("Die Person zeigt ihn unter Früher", /Früher[\s\S]*Stadt Musterstadt/.test(await text(K)), await text(K)); await click(K + A("ktFormer")); ok("Eintrag entfernt", await until(async () => !(await former()).length), await former()); ok("Er verschwindet aus der Ansicht", await until(async () => !await page.locator(K + A("ktFormer")).count())); ok("Der heutige Arbeitgeber bleibt", (await person()).organisation === "Landkreis Beispiel", await person());
});

await T.part("Daten endgültig löschen", async () => {
 fs.writeFileSync(note, `# Gespräch\n\nMit ${NAME} gesprochen.\n`); await show(); const id = (await person()).id;
 await click(K + A("ktEdit")); await click(D(A("ktForget"))); ok("Der Hinweis nennt Person und Folgen", await until(async () => /Daten von Fiona Probe endgültig löschen/.test(await text("#dlg")) && /lässt sich nicht zurücknehmen/.test(await text("#dlg"))), await text("#dlg")); await click(D(A("dlgClose"))); await wait(300); ok("Abbrechen löscht nichts", !!await person());
 await click(K + A("ktEdit")); await click(D(A("ktForget"))); await until(() => page.locator(D(A("ktForgetGo"))).count()); await click(D(A("ktForgetGo"))); ok("Das Ergebnis nennt den neuen Namen", await until(async () => /Daten gelöscht[\s\S]*Gelöschte Person/i.test(await text("#dlg")), 15000), await text("#dlg")); ok("Notizen mit dem Namen sind aufgeführt", /Gespräch Probe/.test(await text("#dlg")), await text("#dlg"));
 const all = JSON.stringify(await T.rows("person")); ok("Name und E-Mail stehen nicht mehr in der Datenbank", !all.includes(NAME) && !all.includes(MAIL), id); ok("Die Notiz bleibt unverändert", fs.readFileSync(note, "utf8").includes(NAME)); await click(D(A("dlgClose"))); await T.load(); await T.go("kontakte"); ok("Die Liste zeigt die Person nicht mehr", !(await text(K)).includes(NAME));
});
await T.end() })();
