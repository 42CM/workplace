/* Vorlagen auswählen: Das gibt es hier genau einmal, alle Stellen („Dokument erstellen“, Projekte) benutzen diese Funktionen. Gelesen vor dem Programm in cockpit.html. */
"use strict";
const TPL_OWN = () => (S.app || {}).company || "Eigene Vorlage";

/* ---------- Auswahl ---------- */
/* Files for a format. The own organisation has only the own templates, so they are not offered twice. */
function tplFiles(T, src, fmt){ T = T || {}; if(src === "kunde" && T.kunde && T.own && T.kunde.dir === T.own.dir) return [];
 return ((src === "kunde" ? T.kunde : T.own) || {files: []}).files.filter(f => f.kind === (fmt === "pptx" ? "ppt" : "word")) }
/* set: what the person clicked ({src, tpl}), said: what the text asks for („kunde“, „eigene“, „ohne“). src "" means: both exist, the person has to choose. */
function tplChoice(T, fmt, kind, set, said){ const k = tplFiles(T, "kunde", fmt), o = tplFiles(T, "eigene", fmt);
 let src = set.src || said || (k.length && o.length ? "" : k.length ? "kunde" : o.length ? "eigene" : "ohne");
 if((src === "kunde" && !k.length) || (src === "eigene" && !o.length)) src = k.length ? "kunde" : o.length ? "eigene" : "ohne";
 const L = src === "kunde" ? k : src === "eigene" ? o : [];
 return {src, tpl: L.some(f => f.rel === set.tpl) ? set.tpl : (tplBest(L, kind) || {}).rel || "", k, o, L} }
const tplChip = (on, act, arg, label, tip) => `<button class="aufc${on ? " on" : ""}" aria-pressed="${!!on}" data-act="${act}" data-arg="${esc(arg)}"${tip ? ` title="${esc(tip)}"` : ""}>${label}</button>`;
/* st: result of tplChoice, act: click handler for „src|…“, id: id of the select */
function tplRowHTML(st, fmt, client, act, id){
 if(!st.k.length && !st.o.length) return `<span class="mute small">Keine Vorlagen für ${fmt === "pptx" ? "Präsentationen" : "Textdokumente"} gefunden. Die KI baut ein schlichtes Layout.</span>`;
 return `${st.o.length ? tplChip(st.src === "eigene", act, "src|eigene", esc(TPL_OWN())) : ""}${st.k.length ? tplChip(st.src === "kunde", act, "src|kunde", "Vorlage " + esc(kShort(client || "Kunde"))) : ""}${tplChip(st.src === "ohne", act, "src|ohne", "Ohne Vorlage")}
  ${st.L.length > 1 ? `<select id="${id}" aria-label="Vorlage">${st.L.map(f => `<option value="${esc(f.rel)}"${f.rel === st.tpl ? " selected" : ""}>${esc(f.name)}</option>`).join("")}</select>` : st.tpl ? `<span class="mute small" data-noi18n>${esc(st.tpl.split("/").pop())}</span>` : ""}
  ${st.src === "" ? '<span class="aufwarn">Bitte wählen: Kundenvorlage oder eigene?</span>' : ""}` }
