/* „Einsprechen“ oben rechts (ab 2.21.0): alles sagen, die KI sortiert, der Nutzer entscheidet. Geladen beim ersten Gebrauch, nach web/conversation.js.
   Karten, Übernehmen, Ablehnen und Ansagen kommen von dort. Hier steht nur das Fenster. Der Text selbst steht in der Daily Note, die Vorschläge in der Datenbank.
   dcShow(id) öffnet ein Diktat, dcShow("") alles, was aus Diktaten noch offen ist. */
"use strict";
const DC = {id: "", keep: new Set(), t: 0, n: 0};
(() => { const s = document.createElement("style"); s.textContent = `
#dlg:has(#dcw){width:min(94vw,860px)}#dcw>*{margin-top:0;margin-bottom:12px}#dcw .wa{display:flex;gap:10px;align-items:center;padding:14px 0}
#dcw .txt{color:var(--mut);font-size:13.5px;line-height:1.5;max-height:6em;overflow:auto;overflow-wrap:anywhere}#dcw .say{display:flex;gap:8px;align-items:center;flex-wrap:wrap}#dcw .say input{flex:1;min-width:200px}
#dcw .karten{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px}#dcw .karten .tks{display:flex;flex-direction:column;margin:0}#dcw .tks .kn{margin-top:auto}#dcw .dcart{display:flex;gap:8px;align-items:center}#dcw .dcart svg{width:16px;height:16px;flex:none}#dcw .dcart select{font-weight:700}
#dcw .frage{border:1px solid var(--line);border-radius:12px;padding:10px 12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}#dcw .frage span{flex:1 1 240px;min-width:0;overflow-wrap:anywhere}`; document.head.appendChild(s) })();

const dcOffen = () => !!$("#dcw") && $("#ovl").classList.contains("on");
async function dcShow(id){ await sugLoad().catch(() => {}); DC.id = id || ""; DC.keep = new Set(); TK.v = null; TK.hint = ""; return dcFrisch() }
/* Stand holen und das Fenster zeigen. still: nur nachsehen, ein geschlossenes Fenster bleibt zu. */
async function dcFrisch(still){ clearTimeout(DC.t); const n = ++DC.n, id = DC.id; let v; try { v = await API("/api/v2/dictation/view", {id, keep: [...DC.keep]}) } catch(e){ if(still) DC.t = setTimeout(() => dcOffen() && dcFrisch(true), 4000); else fail(e); return }
 if(n !== DC.n || still && !dcOffen()) return; const alt = TK.v; TK.v = v; v.suggestions.forEach(x => DC.keep.add(x.id));
 if(!still || !alt || alt.state !== v.state) dcMalen(); if(v.state === "waiting") DC.t = setTimeout(() => dcOffen() && dcFrisch(true), 1200); else if(typeof aktLoad === "function") aktLoad() }
function dcMalen(){ const v = TK.v, O = tkOffen(), D = v.suggestions.filter(x => x.status !== "open"), box = $("#ovl"), top = dcOffen() ? $("#dlg").scrollTop : 0, sagt = (document.activeElement || {}).id === "tksay";
 const note = v.rel ? `<a class="lnk small" data-act="path" data-arg="${esc(v.rel)}" style="margin-right:auto;align-self:center">Daily Note öffnen</a>` : "", zu = t => `<div class="bb">${note}<button class="hbtn" data-act="dlgClose">${t}</button>`;
 const text = v.text ? `<div class="txt" data-noi18n>„${esc(v.text)}“</div>` : "";
 const body = v.state === "waiting" ? `${text}<div class="wa" role="status"><div class="spin"></div><span>Die KI sortiert. Dein Text steht schon in der Daily Note. Du kannst das Fenster schließen, work/place meldet sich.</span></div>${zu("Schließen")}</div>`
  : v.state === "error" ? `${text}<p class="tkwarn">${esc(v.error)}</p><p class="small mute">Verloren ist nichts: Dein Text steht in der Daily Note.</p>${zu("Schließen")}<button class="bigbtn" data-act="dcNochmal">Noch einmal versuchen</button></div>`
  : v.state === "daily" ? `${text}<p>Das ist eine Notiz. Sie steht in der Daily Note, die KI ordnet sie dort ein.</p>${zu("Schließen")}</div>`
  : `${text}${v.ask ? `<div class="frage">${ic("search")}<span><b>Frage an work/place</b><br><span data-noi18n>${esc(v.ask)}</span></span><button class="hbtn p" data-act="dcFrage">Antwort suchen</button></div>` : ""}
   ${O.length ? `<p class="small mute">Gespeichert wird nur, was du übernimmst. Aufgaben kommen ins Board, Termine in den Kalender von work/place, Notizen zum gewählten Projekt. Ohne Projekt bleibt eine Notiz einfach in der Daily Note.</p>
   ${O.length > 1 ? `<div class="say">${micBtn("tksay")}<input type="text" id="tksay" class="wpin" autocomplete="off" placeholder="z. B. „Alles übernehmen außer Raum“"></div><div id="tkhint" class="small mute" aria-live="polite">${esc(TK.hint || "")}</div>` : ""}<div class="karten">${O.map(tkKarte).join("")}</div>`
   : v.ask && !D.length ? "" : `<p>${D.length ? "Alles beantwortet." : "Hier wartet nichts mehr auf dich."}</p>`}
   ${D.length ? `<div class="tksg">Beantwortet</div>${tkFertig(D)}` : ""}<datalist id="tkleute">${pwLeute().filter(p => p.status !== "ehemalig").map(p => `<option value="${esc(p.name)}">`).join("")}</datalist>
   ${zu(O.length ? "Später entscheiden" : "Schließen")}${O.length > 1 ? `<button class="bigbtn" data-act="tkAlle">Alle ${O.length} übernehmen</button>` : ""}</div>`;
 const html = `<div id="dcw"><h3>${ic("mic")} ${v.state === "waiting" ? "Einen Moment" : v.id ? "Das habe ich verstanden" : "Vorschläge aus Diktaten"}${O.length ? ` <span class="cnt">${O.length}</span>` : ""}</h3>${body}</div>`;
 if(dcOffen()) $("#dlg").innerHTML = html; else dlg(html); $("#dlg").scrollTop = top; micUI(); const t = $("#tksay"); if(t){ tkSagfeld(t); if(sagt) t.focus() } }
/* Die Art steht oben auf der Karte und lässt sich ändern. Text, Projekt, Person und Tag bleiben dabei. */
const DC_ART = [["task", "Aufgabe", "check"], ["meeting", "Termin", "cal"], ["document", "Dokument", "doc"], ["note:note", "Notiz", "pen"], ["note:decision", "Entscheidung", "pen"], ["note:question", "Offene Frage", "pen"], ["note:risk", "Risiko", "pen"]];
const dcArt = x => { const k = x.kind === "note" ? "note:" + x.data.kind : x.kind; return `<div class="dcart">${ic(DC_ART.find(a => a[0] === k)[2])}<select data-dcart="${x.id}" aria-label="Art">${DC_ART.map(([v, t]) => `<option value="${v}" ${v === k ? "selected" : ""}>${t}</option>`).join("")}</select></div>` };
document.addEventListener("change", async e => { const sid = (e.target.dataset || {}).dcart; if(!sid) return; await TK.edit; try { await tkS("kind", {ids: [sid], kind: e.target.value}) } catch(er){ fail(er) } return dcFrisch() });
/* Lieber tippen: derselbe Weg ohne Mikrofon */
function dcTippen(){ dlg(`<h3>${ic("pen")} Was steht an?</h3><p class="mute">Schreib alles in einem Zug: Notiz, Aufgabe, Termin, Auftrag für ein Dokument oder Hinweis zu einem Projekt. Die KI sortiert, du bestätigst.</p><textarea id="dctx" rows="6" style="width:100%;box-sizing:border-box" placeholder="z. B. Anna Weber bis Freitag die Liste schicken. Am Dienstag um 10 Uhr Auftakt in Raum 2."></textarea><div class="bb"><button class="hbtn" data-act="dlgClose">Abbrechen</button><button class="bigbtn" data-act="dcText">${ic("spark")}Sortieren</button></div>`) }
/* Ein Dokument entsteht im Fenster „Dokument erstellen“. Ist der Auftrag gestartet, gilt der Vorschlag als übernommen. */
async function dcDokument(x){ await TK.edit; const d = x.data, p = (TK.v.places || {})[d.project] || {}; docOrder({name: d.project || "", client: p.client || "", project: d.project || "", dir: p.dir || "", text: d.text, wide: false, back: "dcWieder",
 done: async () => { try { await tkS("ordered", {ids: [x.id]}) } catch(e){ return fail(e) } if(tkOffen().some(y => y.id !== x.id)) return dcFrisch(); if(typeof aktLoad === "function") aktLoad() }}) }
Object.assign(ACT, {
 dcWieder: () => dcFrisch(),
 dcNochmal: async () => { try { await API("/api/v2/dictation/retry", {id: TK.v.id}) } catch(e){ return fail(e) } return dcFrisch() },
 dcText: async () => { const t = $("#dctx").value.trim(); if(!t) return toast("Bitte erst etwas schreiben.", "err"); dlgSperre(1); let r; try { r = await API("/api/v2/dictation/text", {text: t, meta: PAGE === "wp" && WP.name ? {project: WP.name} : {}}) } catch(e){ dlgSperre(0); return fail(e) }
  dlgCloseNow(); if(r.id) return dcShow(r.id); toast(r.target === "lernen" ? "Gemerkt. Die Regel gilt ab jetzt für die KI." : "Steht in der Daily Note."); return load() },
 dcFrage: async () => { const q = TK.v.ask; dlgCloseNow(); go("radar"); for(let i = 0; i < 60 && !AN; i++) await new Promise(r => setTimeout(r, 300)); return zuAsk(q) }
});
