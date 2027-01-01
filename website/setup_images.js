/* Nimmt die Bilder des Einrichtungsassistenten für die Website auf (setup-*.jpg), mit erfundenen Angaben und neutralen Ordnern.

   python werkzeuge/tests/teststand.py <arbeitsordner> --neu --port 8801
   node website/setup_images.js http://127.0.0.1:8801 <de|en> <zielordner>       # je Sprache ein frischer Teststand */
const {chromium} = require("playwright"), path = require("path"), fs = require("fs");
const [URL_, L, OUT] = process.argv.slice(2), de = L === "de";
if(!URL_ || !L || !OUT){ console.error("Aufruf: node setup_images.js <adresse> <de|en> <zielordner>"); process.exit(2) }
fs.mkdirSync(OUT, {recursive: true});
(async () => {
  const br = await chromium.launch(), p = await br.newPage({viewport: {width: 1100, height: 780}, deviceScaleFactor: 2, locale: de ? "de-DE" : "en-GB"}); p.setDefaultTimeout(15000);
  p.on("pageerror", e => { console.error(e); process.exitCode = 1 });
  const at = n => p.waitForFunction(n => WSTEPS[W.step][0] === n && !W.busyLoad, n), next = () => p.click('#wiz .wfoot [data-act="wizNext"]');
  const shot = async n => { await p.waitForTimeout(500); await p.evaluate(folder => { document.activeElement.blur(); document.querySelector("#toast").innerHTML = "";
      const w = document.createTreeWalker(document.querySelector("#wiz"), NodeFilter.SHOW_TEXT); while(w.nextNode()) if(/^\/(tmp|home)\//.test(w.currentNode.data)) w.currentNode.data = folder;
      document.querySelectorAll("#wiz input").forEach(i => { if(/^\/(tmp|home)\//.test(i.value)) i.value = folder }) }, de ? "C:\\…\\Dokumente\\Meine Notizen" : "C:\\…\\Documents\\My Notes");
    await p.locator("#wiz .wbox").screenshot({path: path.join(OUT, "setup-" + n + ".jpg"), type: "jpeg", quality: 86, style: ".wbox{border-radius:0!important}"}); console.log(n) };
  await p.goto(URL_); await p.waitForSelector("#wiz.on");
  if(!de){ await p.evaluate(() => ACT.langSet("en")); await p.waitForFunction(() => window.LANG === "en"); await p.waitForTimeout(600) }
  if(await p.evaluate(() => W.step === 0)) await next();
  await at("start"); await p.locator('#wiz [data-act="wizNext"]').first().click(); await at("vault"); const folder = await p.inputValue("#wvp"); await shot("folder"); await p.fill("#wvp", folder); await next(); await p.waitForSelector(".wmap"); await p.click('[data-act="wizApply"]'); await p.waitForSelector("#wiz .wok"); await next();
  await at("du"); await p.waitForSelector("#wnm"); await p.fill("#wnm", "Alex Beispiel"); await p.fill("#wrl", de ? "Berät Unternehmen bei der Digitalisierung" : "Advises companies on digitalisation"); await shot("profile"); await next();
  await at("claude"); await p.evaluate(() => { wizKeep(); W.claude = Object.assign({}, W.claude, {status: "ok", checking: false, waiting: "", version: "", message: ""}); W.set.claude = W.claude; wizR() }); await shot("ai"); await p.click('[data-act="wizPass"]'); await p.evaluate(() => { W.skip[5] = false });
  await at("look");
  for(const [f, t] of Object.entries(de ? {"Kontakte/Erika Musterfrau.md": "---\nfirma: Stadt Musterstadt\nrolle: Leitung Digitales\n---\n", "Kontakte/Jonas Beispiel.md": "---\nfirma: Muster Logistik GmbH\n---\n", "Kunden/Muster Logistik GmbH.md": "", "Projekte/Stadt Musterstadt/Datenplattform/Datenplattform.md": "---\nstatus: aktiv\n---\n", "Projekte/Neue Website.md": "---\nstatus: aktiv\n---\n"}
    : {"Contacts/Erika Example.md": "---\ncompany: Sample City\nrole: Head of Digital\n---\n", "Contacts/Jonas Example.md": "---\ncompany: Sample Logistics Ltd\n---\n", "Clients/Sample Logistics Ltd.md": "", "Projekte/Sample City/Data platform/Data platform.md": "---\nstatus: active\n---\n", "Projekte/New website.md": "---\nstatus: active\n---\n"})){ fs.mkdirSync(path.dirname(path.join(folder, f)), {recursive: true}); fs.writeFileSync(path.join(folder, f), t) }
  await p.evaluate(() => ACT.wizGo("6")); await at("import"); await p.click('[data-act="viLook"]'); await p.waitForSelector(".vigo"); await p.click('[data-act="viFold"][data-arg="projekt"]'); await shot("import"); await p.evaluate(() => { W.skip[6] = false; ACT.wizGo("7") });
  await at("look"); await p.waitForSelector(".lkb"); await shot("look"); await next();
  await at("rhythm"); await p.click('[data-act="wizEnergyPreset"]'); await p.fill("#wlu", "12:00-13:00"); await shot("rhythm"); await next();
  await at("kalender"); await p.waitForSelector(".calg"); await shot("calendar"); await p.click('[data-act="wizPass"]');
  await at("quellen"); await p.waitForSelector("#tp_say"); await p.fill("#tp_say", de ? "Ich leite eine Kita in Hannover" : "I run a nursery in Hannover"); await p.click('[data-act="tpRead"]'); await p.waitForSelector(".tpf"); await shot("news"); await next(); await p.waitForSelector("#tp_map"); await next(); await p.waitForSelector("[data-tpsrc]"); await next();
  await at("backup"); await p.waitForSelector("#wbd"); await p.fill("#wbd", de ? "D:\\Sicherungen" : "D:\\Backups"); await shot("backup"); await p.click('[data-act="wizPass"]'); await p.evaluate(() => { W.skip[11] = false });
  await at("more"); await p.waitForSelector(".wgrp"); await p.evaluate(() => { W.set.claude = Object.assign({}, W.set.claude, {status: "ok"}); W.set.app.prep_auto = true; S.app.prep_auto = true; wizR() }); await shot("background"); await next();
  await at("fertig"); await p.waitForSelector(".wsum>div"); await p.evaluate(() => { W.sum.find(z => z[0] === "claude")[2] = true; W.sum.find(z => z[0] === "backup")[2] = true; wizR() }); await shot("overview");
  await br.close();
})().catch(e => { console.error(e); process.exit(1) });
