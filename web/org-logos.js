/* Logos von Kunden und Organisationen (ab 2.26.0). Ein Fenster für eine Organisation und für alle ohne Logo. work/place sucht auf der Website der
   Organisation, der Nutzer wählt, gespeichert wird erst mit „Übernehmen“. Gelesen vor dem Programm in cockpit.html, das logoPNG() mitbringt:
   Jedes fremde Bild wird dort neu gezeichnet, bevor es irgendwo ankommt. Der Server liegt in org_logos.py. */
"use strict";
let OL = null;       // das offene Fenster: {one, rows, waiting, asked}. Zeile: {id, name, website, guess, logo, state, found, pick, note}
const OL_AT_ONCE = 3, OL_ASK = 20;
const olAPI = b => API("/api/v3/org-logo", b);
const olHere = () => (S.app || {}).workplace;
/* Zeichen im Kopf einer Karte, ein Klick öffnet das Fenster */
const olSeal = n => !olHere() ? seal(n, true) : `<button class="olb" data-act="olOne" data-arg="${esc(n)}" title="${PICK.logo(n) ? "Logo ändern oder entfernen" : "Logo aus dem Internet holen"}" aria-label="${PICK.logo(n) ? "Logo ändern oder entfernen" : "Logo aus dem Internet holen"}">${seal(n, true)}<i>${ic(PICK.logo(n) ? "pen" : "search")}</i></button>`;
const olRow = id => OL && OL.rows.find(r => r.id === id);
const olChosen = () => OL.rows.filter(r => r.found && r.pick >= 0);
const olOpen = me => OL === me && !!$("#olbox");

function olRowHTML(r){ const busy = r.state === "search", asked = OL.waiting.includes(r.id);
 return `<section class="olr" data-ol="${esc(r.id)}">${OL.one ? "" : `<h4><span data-noi18n>${esc(r.name)}</span></h4>`}
  <div class="olw"><input id="ol-${esc(r.id)}" type="url" value="${esc(r.website || r.guess)}" placeholder="Adresse der Website" aria-label="Website von ${esc(r.name)}" autocomplete="off"${busy ? " disabled" : ""}>
   <button class="hbtn" data-act="olFind" data-arg="${esc(r.id)}"${busy ? " disabled" : ""}>${ic("search")}${r.state ? "Noch einmal suchen" : "Logo suchen"}</button><button class="hbtn" data-act="olFile" data-arg="${esc(r.id)}">${ic("import")}Eigene Datei</button></div>
  ${r.guess && !r.website ? '<p class="small mute">Diese Adresse hat die KI gefunden. Bitte kurz prüfen. Übernimmst du ein Logo, wird sie als Website eingetragen.</p>' : ""}
  ${busy ? '<p class="small mute" role="status">work/place sucht auf der Website …</p>' : r.note ? `<p class="small mute" role="status">${esc(r.note)}</p>` : asked ? '<p class="small mute" role="status">Die KI sucht die Website. Das dauert meist ein bis zwei Minuten, du kannst das Fenster schließen.</p>' : ""}
  ${(r.found || []).length ? `<div class="olp" role="radiogroup" aria-label="Logo wählen">${r.found.map((f, i) => `<button role="radio" aria-checked="${r.pick === i}" data-act="olPick" data-arg="${esc(r.id)}|${i}" title="${esc(f.from)}" aria-label="${esc(f.from)}"><img src="${f.png}" alt=""></button>`).join("")}</div>` : ""}</section>` }
/* Nur diese Zeile neu zeichnen: Eingaben und Rollstand der anderen bleiben */
function olPaint(r){ const el = r && $(`#olbox [data-ol="${r.id}"]`); if(el) el.outerHTML = olRowHTML(r); const n = olChosen().length, b = $("#olgo"); if(!b) return; b.disabled = !n; b.textContent = OL.one || !n ? "Übernehmen" : n === 1 ? "1 Logo übernehmen" : `${n} Logos übernehmen` }
const olBlank = () => OL.rows.filter(r => !r.website && !r.guess && !OL.waiting.includes(r.id));

async function olWin(name){ let d; try { d = await olAPI({op: "list", name: name || ""}) } catch(e){ return fail(e) }
 const me = OL = {one: !!name, rows: d.rows.map(r => ({...r, pick: -1})), waiting: d.waiting}; me.rows.sort((a, b) => !(a.website || a.guess) - !(b.website || b.guess) || a.name.localeCompare(b.name, "de"));
 const has = me.one && me.rows[0].logo, blank = olBlank().length;
 dlg(`<h3>${me.one ? `<span>Logo:</span> <span data-noi18n>${esc(me.rows[0].name)}</span>` : "Logos holen"}</h3>
  <p class="small mute">work/place öffnet die Website der Organisation und sucht dort das Logo. Gespeichert wird erst, was du übernimmst. Logos gehören der jeweiligen Organisation: In work/place dienen sie dir zur Übersicht, für Dokumente nach außen brauchst du deren Erlaubnis.</p>
  ${blank ? `<p id="olask"><button class="hbtn" data-act="olAsk">${ic("spark")}${me.one ? "KI sucht die Website" : "KI sucht fehlende Websites"}</button>${me.one ? "" : ` <span class="small mute">${blank === 1 ? "Bei 1 Organisation fehlt die Website." : `Bei ${blank} Organisationen fehlt die Website.`}</span>`}</p>` : ""}
  <div id="olbox">${me.rows.map(olRowHTML).join("") || '<div class="empty">Alle Organisationen haben schon ein Logo.</div>'}</div>
  <div class="bb">${has ? `<button class="hbtn" data-act="olDrop" data-arg="${esc(me.rows[0].id)}" style="margin-right:auto">${ic("trash")}Logo entfernen</button>` : ""}<button class="hbtn" data-act="dlgClose">Abbrechen</button><button class="bigbtn" id="olgo" data-act="olGo" disabled>Übernehmen</button></div>`);
 $("#dlg").classList.add("wide"); if(me.waiting.length) olWatch(me);
 olQueue(me, me.rows.filter(r => r.website)) }
/* Mehrere Websites zugleich, aber nie alle auf einmal */
async function olQueue(me, L){ const todo = [...L]; await Promise.all(Array.from({length: OL_AT_ONCE}, async () => { while(todo.length && olOpen(me)) await olFind(me, todo.shift()) })) }
async function olFind(me, r){ const site = (($("#ol-" + r.id) || {}).value || "").trim(); if(!site){ r.note = "Bitte zuerst die Adresse der Website eintragen."; return olPaint(r) }
 if(site !== r.website) r.guess = site; r.site = site; r.state = "search"; r.found = null; r.pick = -1; r.own = false; r.note = ""; olPaint(r); const found = [];
 try { const d = await olAPI({op: "find", website: site});
  for(const x of d.found){ try { const png = await logoPNG(await (await fetch(x.data)).blob()); if(!found.some(f => f.png === png)) found.push({png, from: x.from}) } catch(_){} }      // ein Bild, das sich nicht zeichnen lässt, fällt weg
  if(!found.length) r.note = "Auf dieser Website war kein Logo zu finden. Du kannst eine eigene Datei nehmen." } catch(e){ r.note = e.message }
 r.found = found; r.pick = found.length ? 0 : -1; r.state = "done"; if(olOpen(me)) olPaint(r) }
/* Solange die KI nach Websites sucht: nachsehen, ob eine da ist, und dort gleich weitersuchen */
async function olWatch(me){ if(me.watch) return; me.watch = true;
 while(olOpen(me) && me.waiting.length){ await new Promise(ok => setTimeout(ok, 5000)); if(!olOpen(me)) break; let d; try { d = await olAPI({op: "list", name: me.one ? me.rows[0].name : ""}) } catch(_){ continue }
  const was = me.waiting, now = []; me.waiting = d.waiting; for(const id of was){ const r = me.rows.find(x => x.id === id), n = d.rows.find(x => x.id === id); if(!r || d.waiting.includes(id)) continue;
   if(n && (n.website || n.guess) && !(($("#ol-" + id) || {}).value || "").trim()){ r.website = n.website; r.guess = n.guess; now.push(r) } else if(!r.state) r.note = "Die KI hat keine Website gefunden. Trag sie ein oder nimm eine eigene Datei."; olPaint(r) }
  await olQueue(me, now) }
 me.watch = false }
/* Die Adresse, auf der das Logo gefunden wurde, trägt der Server als Website ein, wenn das Feld noch leer ist */
async function olSave(me){ const L = olChosen(), bad = []; let n = 0; dlgLock(1);
 for(const r of L){ try { const d = await olAPI({op: "save", id: r.id, data: r.found[r.pick].png, website: r.website || r.own ? "" : r.site}); S.app.org_logos = d.names; n++; r.saved = true } catch(e){ bad.push(`${r.name}: ${e.message}`) } }
 if(bad.length){ dlgLock(0); me.rows = me.rows.filter(r => !r.saved); $("#olbox").innerHTML = me.rows.map(olRowHTML).join(""); olPaint(); toast(bad.join("\n"), "err") } else { dlgCloseNow(); OL = null }
 if(n){ toast(n === 1 ? "Logo gespeichert." : `${n} Logos gespeichert.`); olDone() } }
const olDone = () => { KT.d = KT.ov = null; load(true) };
const OLACT = {
 olOne: a => olWin(a), olAll: () => olWin(""),
 olFind: a => { const r = olRow(a); if(r) olFind(OL, r) },
 olPick: a => { const [id, i] = a.split("|"), r = olRow(id); if(!r) return; r.pick = r.pick === +i ? -1 : +i; olPaint(r); const b = $$(`#olbox [data-ol="${id}"] .olp button`)[+i]; if(b) b.focus() },
 olFile: a => { const me = OL; filePick(async L => { const r = me && me.rows.find(x => x.id === a); if(!r || !olOpen(me)) return; try { r.found = [{png: await logoPNG(L[0][1]), from: "Eigene Datei"}, ...(r.found || [])]; r.pick = 0; r.own = true; r.state = "done"; r.note = ""; olPaint(r) } catch(e){ fail(e) } }, "image/png,image/jpeg,image/svg+xml,.png,.jpg,.jpeg,.svg", true) },
 olAsk: async () => { const me = OL, L = olBlank().slice(0, OL_ASK); try { const r = await API("/api/v2/stamm", {nur: L.map(x => x.id)}); if(r.claude === false) return toast("Die KI ist gerade nicht verbunden.", "err"); if(!olOpen(me)) return;
   me.waiting = (await olAPI({op: "list", name: me.one ? me.rows[0].name : ""})).waiting; const p = $("#olask"); if(p) p.innerHTML = `<span class="small mute" role="status">${me.waiting.length ? "Die KI sucht. Funde erscheinen hier und unter Kontakte › Zu ergänzen." : "Für diese Organisationen läuft keine Suche. Bitte trag die Website selbst ein."}</span>`;
   L.forEach(olPaint); if(me.waiting.length) olWatch(me) } catch(e){ fail(e) } },
 olDrop: async a => { let r; dlgLock(1); try { r = await olAPI({op: "remove", id: a}) } catch(e){ dlgLock(0); return fail(e) } dlgCloseNow(); S.app.org_logos = r.names; undoable(r, "Logo entfernt.", olDone); olDone() },
 olGo: () => olSave(OL)
};
