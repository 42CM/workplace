/* Termin vorbereiten: sagen, worum es geht, dann entsteht ein Briefing, eine Präsentation oder ein Textdokument. Das Fenster ist „Dokument erstellen“
   (document-order.js), hier kommen nur die Zeilen des Termins dazu. Der gesprochene Text steht danach genau einmal als Hinweis am Termin,
   Briefing und Dokument lesen ihn von dort. Gelesen vor dem Programm in cockpit.html. */
"use strict";
const MP = {info: null, briefing: true};

async function mpOpen(key){ let I; try { I = await API("/api/prep/info", {key}) } catch(e){ return fail(e) }
 if(!I.claude) return toast("Das KI-Programm ist nicht installiert. Einrichten unter Einstellungen › KI & Aufnahme.");
 Object.assign(MP, {info: I, briefing: true}); const e = I.event, p = I.projects.find(x => x.name === I.project);
 docOrder({title: "Termin vorbereiten", name: e.title, client: I.kunde, project: I.project, dir: p ? p.dir : "", names: [e.title, I.project, I.kunde], none: "Nur Briefing", empty: true, wide: false, lines: mpLines, go: mpGo,
  hint: "Erklär kurz, worum es geht, was du brauchst und was am Ende herauskommen soll. Die KI bereitet den Termin auf dieser Grundlage vor.",
  example: "z. B. „Wir stellen den Zwischenstand vor. Ich brauche eine Präsentation mit höchstens acht Folien, Ziel ist die Entscheidung über Phase 2.“"}) }
/* Rows of the meeting above those of the document */
function mpLines(st){ const I = MP.info, e = I.event, x = aufCtx(), now = x.project ? "p:" + x.project : x.client ? "k:" + x.client : "", opt = (v, t) => `<option value="${esc(v)}"${v === now ? " selected" : ""}>${esc(t)}</option>`;
 const by = {}; I.projects.forEach(p => (by[p.kunde || ""] = by[p.kunde || ""] || []).push(p)); [...I.clients, x.client].filter(Boolean).forEach(k => by[k] = by[k] || []); if(x.project && !I.projects.some(p => p.name === x.project)) (by[x.client || ""] = by[x.client || ""] || []).push({name: x.project});
 const groups = Object.keys(by).sort((a, b) => !a - !b || a.localeCompare(b)).map(k => `<optgroup label="${esc(k || "Ohne Kunde")}">${by[k].map(p => opt("p:" + p.name, p.name)).join("")}${k ? opt("k:" + k, k + ", ohne Projekt") : ""}</optgroup>`).join("");
 return `<label>Termin</label><div class="mpwhen"><span>${DL[d0(e.start).getDay()]}</span><span>${dm(e.start)}, ${hm(e.start)} Uhr</span>${(e.persons || []).length ? `<span data-noi18n>${esc(e.persons.join(", "))}</span>` : ""}</div>
  ${I.hints.length ? `<label>Schon notiert</label><div><ul class="mphints">${I.hints.map(h => `<li data-noi18n>${esc(h)}</li>`).join("")}</ul></div>` : ""}
  <label for="mpP">Projekt</label><div><select id="mpP">${opt("", "ohne Projekt")}${groups}</select>${AUF.hit ? '<span class="mute small">aus deinem Text erkannt</span>' : ""}</div>
  <label>Briefing</label><div>${tplChip(st.none || MP.briefing, "mpBrief", "", ic("note") + "Briefing zum Termin", "Ziel, Stand, Beteiligte und Fragen zum Termin")}${I.prep ? '<span class="mute small">Es gibt schon ein Briefing. Das neue kommt als weitere Fassung dazu.</span>' : ""}</div>` }
/* A choice in the list counts from now on, also „ohne Projekt“. Templates and folder follow, the text stays. */
document.addEventListener("change", ev => { if(ev.target.id !== "mpP") return; const v = ev.target.value, p = v.startsWith("p:") ? MP.info.projects.find(x => x.name === v.slice(2)) : null, client = p ? p.kunde : v.slice(2);
 docOrderSet({project: p ? p.name : "", client, dir: p ? p.dir : "", names: [MP.info.event.title, p && p.name, client], fixed: true}); if($("#mpP")) $("#mpP").focus() });
async function mpGo(body, st){ const x = aufCtx(), r = await API("/api/prep/start", {key: MP.info.event.key, text: AUF.text.trim(), briefing: st.none || MP.briefing, project: x.project || "", kunde: x.client || "", doc: st.none ? null : body});
 if(r.out && x.project && WP.v && WP.v.name === x.project) wpJobAdd(r.out);
 toast(!r.out ? "Die KI bereitet das Briefing vor. Es steht danach am Termin." : MP.briefing ? `Die KI bereitet Briefing und Dokument vor. Ablage: ${r.out}` : `Die KI erstellt das Dokument. Ablage: ${r.out}`); softReload() }
const MPACT = {
 prep: a => mpOpen(a),
 mpBrief: () => { if(aufState().none) return toast("Ohne Dokument entsteht immer das Briefing."); MP.briefing = !MP.briefing; aufRender() }
};
