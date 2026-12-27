/* Lebenszeichen eines Tests für watch.py: aktueller Prüfpunkt, Uhrzeit, Anzahl.

   const status = require("./status.js");
   if(status.skip(name)) return;     Prüfpunkt überspringen: schon erledigt oder zweimal hängen geblieben
   status.beat(name);                Prüfpunkt beginnt
   status.tick();                    Fortschritt innerhalb des Prüfpunkts
   status.done(name);                Prüfpunkt fertig, ein Neustart setzt dahinter fort

   Die Datei nennt watch.py über die Umgebungsvariable WP_STATUS. Ohne sie tut dieser Baustein nichts, der Test läuft wie sonst. */
const fs = require("fs"), FILE = process.env.WP_STATUS;
let S = {step: "", count: 0, done: [], skip: []}, last = 0;
if(FILE && fs.existsSync(FILE)) try { S = {...S, ...JSON.parse(fs.readFileSync(FILE, "utf8")), count: 0} } catch(e){}
/* Erst daneben schreiben, dann umbenennen: watch.py liest nie eine halbe Datei */
const save = () => { if(!FILE) return; last = Date.now(); S.time = new Date().toISOString(); fs.writeFileSync(FILE + ".tmp", JSON.stringify(S)); fs.renameSync(FILE + ".tmp", FILE) };
module.exports = {
 skip: n => S.skip.includes(n) || S.done.includes(n),
 beat: n => { S.step = n; S.count++; save() },
 tick: () => { S.count++; if(Date.now() - last > 2000) save() },
 done: n => { if(!S.done.includes(n)) S.done.push(n); save() }};
