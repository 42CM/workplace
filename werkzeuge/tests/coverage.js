/* Prüfliste aller Bedienelemente (ab 2.5.0): Welche Knöpfe und Felder der App hat ein Testlauf wirklich benutzt, welche fehlen noch?

   In einem Test:   const {track} = require("./coverage.js"); await track(context, "<ordner>/<bereich>.json");
   Danach liegt je Bereich eine Datei mit allem, was mit Maus oder Tastatur bedient wurde. Aufrufe aus dem Test heraus (evaluate) zählen nicht.

   Bericht:         node werkzeuge/tests/coverage.js <ordner> [--all] [--json]
   Vergleicht die Dateien mit allen Elementen im Quelltext. exempt.json im Ordner nennt Elemente, die sich im Teststand nicht bedienen
   lassen, mit Begründung: {"act:kiInstall": "installiert ein Programm"}. Ohne Begründung gilt ein Element als offen.

   Ein Element heißt nach seiner Kennung: act:<data-act>, do:<data-do>, sonst id:<id> oder data:<name>. Zusammengesetzte Teile stehen als * . */
const fs = require("fs"), path = require("path");
const WEB = path.resolve(__dirname, "../../web"), SKIP = /^(data-(arg|a|tip|noi18n|sc|k|v|i|n|src|rel|project)|class|type|title|style)$/;
const norm = s => { let o = "", d = 0; for(let i = 0; i < s.length; i++){ if(s[i] === "$" && s[i + 1] === "{"){ if(!d) o += "*"; d++; i++ } else if(d){ if(s[i] === "{") d++; else if(s[i] === "}") d-- } else o += s[i] } return o.replace(/\*+/g, "*") };
/* Ein Element aus seinen Attributen benennen: im Quelltext und im Browser dieselbe Regel */
const nameOf = A => A["data-act"] ? "act:" + A["data-act"] : A["data-do"] ? "do:" + A["data-do"] : A.id ? "id:" + A.id : (() => { const k = Object.keys(A).find(k => k.startsWith("data-") && !SKIP.test(k)); return k ? "data:" + k.slice(5) : A["data-a"] || A.onclick ? "data:a" : "" })();
function inventory(){ const out = {}; for(const f of fs.readdirSync(WEB).filter(f => /\.(js|html)$/.test(f))){ const s = fs.readFileSync(path.join(WEB, f), "utf8"); let line = 1, last = 0;
  for(const m of s.matchAll(/<(button|a|input|select|textarea|summary|label|div|span|tr|td|li|g|circle|article|h5|p|b|i|em)\b/g)){ let i = m.index + m[0].length, q = "", d = 0; const from = i;   /* bis zum > am Ende des Tags, ${…} und Anführungszeichen überspringen */
   for(; i < s.length && i - from < 2500; i++){ const c = s[i]; if(c === "$" && s[i + 1] === "{"){ d++; i++ } else if(d){ if(c === "{") d++; else if(c === "}") d-- } else if(q){ if(c === q) q = "" } else if(c === '"') q = c; else if(c === ">") break }
   const body = norm(s.slice(from, i)), A = {}; for(const a of body.matchAll(/([a-zA-Z-]+)="([^"]*)"/g)) A[a[1]] = a[2]; const field = /^(input|select|textarea)$/.test(m[1]); if(!field && !A["data-act"] && !A["data-do"] && !/^(button|summary)$/.test(m[1])) continue; if(A.type === "hidden") continue;
   const n = nameOf(A); line += s.slice(last, m.index).split("\n").length - 1; last = m.index; if(!n || n === "act:*" || n === "do:*" || n === "id:*") continue; (out[n] = out[n] || {name: n, tag: m[1], at: []}).at.push(f + ":" + line) } }
 return out }
async function track(context, file){ fs.mkdirSync(path.dirname(file), {recursive: true}); const seen = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, "utf8")) : {};
 await context.exposeBinding("__cover", (_, L) => { for(const [n, how] of L) (seen[n] = seen[n] || {n: 0, how: {}}), seen[n].n++, seen[n].how[how] = (seen[n].how[how] || 0) + 1; fs.writeFileSync(file, JSON.stringify(seen, null, 1)) });
 await context.addInitScript(([nm, sk]) => { const SKIP = new RegExp(sk), nameOf = (0, eval)("(SKIP => " + nm + ")")(SKIP), attrs = e => Object.fromEntries([...e.attributes].map(a => [a.name, a.value]));
  const send = (e, how) => { const L = []; for(let x = e; x && x.getAttribute; x = x.parentElement){ if(x.hasAttribute("data-act") || x.hasAttribute("data-do") || /^(BUTTON|INPUT|SELECT|TEXTAREA|SUMMARY)$/.test(x.tagName)){ const n = nameOf(attrs(x)); if(n) L.push([n, how]); break } } L.length && window.__cover && window.__cover(L) };
  addEventListener("click", e => e.isTrusted && send(e.target, "click"), true); addEventListener("change", e => send(e.target, "change"), true); addEventListener("input", e => e.isTrusted && send(e.target, "input"), true); addEventListener("contextmenu", e => e.isTrusted && send(e.target, "menu"), true);
  addEventListener("keydown", e => e.isTrusted && (e.key === "Enter" || e.key === " ") && send(e.target, "key"), true) }, [nameOf.toString(), SKIP.source]) }
const rx = n => new RegExp("^" + n.split("*").map(x => x.replace(/[.+?^${}()|[\]\\]/g, "\\$&")).join(".*") + "$");
function report(dir){ const inv = inventory(), used = {}; let exempt = {}; for(const f of fs.readdirSync(dir).filter(f => f.endsWith(".json"))){ const j = JSON.parse(fs.readFileSync(path.join(dir, f), "utf8")); if(/^exempt/.test(f)) Object.assign(exempt, j); else for(const [n, v] of Object.entries(j)) (used[n] = used[n] || []).push([f.replace(".json", ""), v.how]) }
 const names = Object.keys(used), rows = Object.values(inv).map(x => { const r = rx(x.name), hit = names.filter(n => r.test(n)); return {...x, by: hit.flatMap(n => used[n]), exempt: exempt[x.name] || ""} }); return {rows, open: rows.filter(r => !r.by.length && !r.exempt), exempt: rows.filter(r => !r.by.length && r.exempt)} }
module.exports = {track, inventory, report};
if(require.main === module){ const dir = process.argv[2], R = report(dir); if(process.argv.includes("--json")) console.log(JSON.stringify(R.rows, null, 1)); else { console.log(`${R.rows.length} Elemente, ${R.rows.filter(r => r.by.length).length} bedient, ${R.exempt.length} begründet ausgenommen, ${R.open.length} offen`); for(const r of R.open) console.log("offen  " + r.name + "  " + r.tag + "  " + r.at.slice(0, 3).join(" ")); if(process.argv.includes("--all")) for(const r of R.exempt) console.log("ausgenommen  " + r.name + "  " + r.exempt) } }
