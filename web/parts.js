/* Gemeinsame Bauteile (ab 2.24.0): Notizfeld, kleines Menü, Dateizeile mit ihrem Menü, Hochladen, Knöpfe an Vorschlägen. Jedes gibt es nur hier,
   web/cockpit.html und web/project-window.html laden diese Datei nach shared.js. werkzeuge/tests/sharedtest.py meldet eine zweite Umsetzung. */
"use strict";

/* ---------- Notizfeld ----------
   Beschriftung links, „Einsprechen“ immer rechts darüber, das Textfeld darunter. o: value, rows, ph (Beispiel), max, voice (Aktion nach dem Einsprechen), hide (Beschriftung nur für Vorleseprogramme) */
const noteField = (id, label, o = {}) => `<div class="notef"><div class="micl"><label for="${id}"${o.hide ? ' class="hid"' : ""}>${label}</label>${micBtn(id)}</div><textarea id="${id}" rows="${o.rows || 5}"${o.max ? ` maxlength="${o.max}"` : ""}${o.voice ? ` data-voice="${o.voice}"` : ""} placeholder="${esc(o.ph || "")}">${esc(o.value || "")}</textarea></div>`;
/* Fenster für eine Notiz. o: id des Textfelds, title, hint, sub (worum es geht, ein Name), fields (HTML über dem Text), label, ph, rows, max, act (Aktion zum Speichern), save (Wort auf dem Knopf). Strg+Enter speichert. */
function noteWin(o){ dlg(`<h3>${o.title}</h3>${o.hint ? `<p class="mute small">${o.hint}</p>` : ""}${o.sub ? `<p class="fnh" data-noi18n>${esc(o.sub)}</p>` : ""}${o.fields || ""}${noteField(o.id, o.label || "Text", o)}
  <div class="bb"><button class="hbtn" data-act="dlgClose">Abbrechen</button><button class="bigbtn" data-act="${o.act}">${o.save || "Speichern"}</button></div>`); const t = document.getElementById(o.id); t.addEventListener("keydown", e => { if(e.key === "Enter" && (e.ctrlKey || e.metaKey)){ e.preventDefault(); $("#dlg .bigbtn").click() } }); t.focus() }

/* ---------- Kleines Menü neben einem Knopf, schließt beim nächsten Klick ---------- */
function wpPopup(el, html){ if(window.event) window.event.stopPropagation(); document.querySelectorAll(".wppm").forEach(x => x.remove());
 const m = document.createElement("div"); m.className = "wppm"; m.innerHTML = html; document.body.appendChild(m); m.setAttribute("role", "menu"); m._von = el; const MI = [...m.querySelectorAll("a[data-act], button[data-act]")]; MI.forEach(a => { a.setAttribute("role", "menuitem"); a.tabIndex = 0 });
 m.addEventListener("keydown", e => { const i = MI.indexOf(document.activeElement); if(e.key === "ArrowDown" || e.key === "ArrowUp"){ e.preventDefault(); const n = MI[(i + (e.key === "ArrowDown" ? 1 : -1) + MI.length) % MI.length]; n && n.focus() } else if((e.key === "Enter" || e.key === " ") && i >= 0 && MI[i].tagName === "A"){ e.preventDefault(); MI[i].click() } });
 if(el && el.matches && el.matches(":focus-visible") && MI[0]) setTimeout(() => MI[0].focus(), 0);
 const r = (el || document.body).getBoundingClientRect(), left = r.right + 6 + m.offsetWidth > innerWidth ? r.right - m.offsetWidth : r.right + 6, top = r.right + 6 + m.offsetWidth > innerWidth ? r.bottom + 4 : r.top - 8;
 m.style.left = Math.max(8, left) + "px"; m.style.top = Math.max(8, Math.min(top, innerHeight - m.offsetHeight - 10)) + "px";
 setTimeout(() => document.addEventListener("click", function off(e){ if(!m.contains(e.target) || e.target.closest("[data-act]")){ setTimeout(() => m.remove(), 0); document.removeEventListener("click", off) } }), 0) }
document.addEventListener("keydown", e => { if(e.key !== "Escape") return; const M = document.querySelectorAll(".wppm"); if(M.length){ e.preventDefault(); e.stopImmediatePropagation(); M.forEach(m => { const v = m._von, drin = m.contains(document.activeElement); m.remove(); if(drin && v && v.isConnected && v.focus) v.focus() }) } }, true);

/* Der Stern für Favoriten: Umriss im Menü und am Knopf, gefüllt (.starred) hinter dem Namen einer Datei oder eines Ordners */
const STAR = `<svg class="stari" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8L3.6 9.7l5.8-.8z"/></svg>`;
const starred = on => on ? `<i class="starred" role="img" title="Favorit" aria-label="Favorit">${STAR}</i>` : "";

/* ---------- Dateizeile ----------
   x: rel, name, ext, note (HTML unter dem Namen), time, tag (HTML hinter dem Namen). o: act (Klick auf die Zeile), on (gewählt), menu (false: ohne „Mehr“), cls, attr (weitere Angaben am Element).
   Ziehen: Die Seite macht die Zeile mit data-rel beweglich. */
const fileExt = n => ((n || "").match(/\.([^./]+)$/) || ["", ""])[1].toLowerCase();
const extB = ext => `<b class="ext ${esc(ext)}">${esc(({md: "MD", daily: "TAG", jpeg: "JPG", pptx: "PPT", potx: "PPT", docx: "DOC", dotx: "DOC", dotm: "DOC", xlsx: "XLS"}[ext] || ext || "?").slice(0, 4).toUpperCase())}</b>`;
const fileRow = (x, o = {}) => `<a class="wpd${o.cls ? " " + o.cls : ""}${o.on ? " on" : ""}" role="button" tabindex="0" data-act="${o.act || "fileOpen"}" data-arg="${esc(x.rel)}"${x.daily ? "" : ` data-rel="${esc(x.rel)}"`}${o.on ? ' aria-current="true"' : ""} title="${esc(x.rel)}"${o.attr || ""}>${extB(x.ext || fileExt(x.rel))}<span><b data-noi18n>${esc(x.name)}</b>${x.note ? `<small>${x.note}</small>` : ""}</span>${x.tag || ""}${x.time ? `<time>${x.time}</time>` : ""}${x.daily || o.menu === false ? "" : fileMore(x.rel)}</a>`;
const fileMore = rel => `<i class="mm" role="button" tabindex="0" data-act="fileMenu" data-arg="${esc(rel)}" title="Mehr: öffnen, im Ordner zeigen, Favorit, umbenennen, verschieben, Papierkorb. Auch mit der rechten Maustaste" aria-label="Mehr">⋯</i>`;
document.addEventListener("keydown", e => { const a = e.target; if((e.key !== "Enter" && e.key !== " ") || e.defaultPrevented || !a.matches || !a.matches("a.wpd, .wpd .mm")) return; e.preventDefault(); e.stopPropagation(); a.click() });
/* Rechte Maustaste auf einer Datei: dasselbe Menü wie „⋯“, neben dem Zeiger. Mit der Menütaste der Tastatur neben der Zeile. */
const menuAt = (e, el) => ({focus: () => el.focus && el.focus({preventScroll: true}), get isConnected(){ return el.isConnected }, getBoundingClientRect: () => { if(!e.clientX && !e.clientY) return el.getBoundingClientRect(); const x = e.clientX, y = e.clientY; return {left: x, right: x - 6, top: y + 8, bottom: y - 4} }});
document.addEventListener("contextmenu", e => { const a = e.target.closest && e.target.closest(".wpd[data-rel]"); if(!a || !a.querySelector(".mm") && !a.closest("#fp")) return; e.preventDefault(); FILEACT.fileMenu(a.dataset.rel, menuAt(e, a)) });
/* In die Zwischenablage, auch wo der Browser sie sperrt */
function copyText(t){ const old = () => { const x = document.createElement("textarea"); x.value = t; document.body.appendChild(x); x.select(); const ok = document.execCommand("copy"); x.remove(); if(!ok) throw new Error() }, yes = () => toast("Kopiert."), no = () => { try { old(); yes() } catch(_){ toast("Kopieren ging nicht.", "err") } };
 return navigator.clipboard && navigator.clipboard.writeText ? navigator.clipboard.writeText(t).then(yes, no) : no() }
/* Was nur die Seite weiß: fav (ist die Datei ein Favorit), favSet (merken oder herausnehmen), path (der ganze Weg auf diesem Rechner), rename (umbenennen), open (im Editor öffnen), make (Dokument daraus), move (anderer Ort), trash, more (weitere Zeilen im Menü), made (eine Datei ist dazugekommen). Eine eingebettete Projektseite nimmt die Wege des Hauptfensters. */
const FILE = {open: null, make: null, move: null, trash: null, fav: null, favSet: null, path: null, rename: null, more: () => "", made: () => {}};
const fileWay = k => { const up = outerPage(); return FILE[k] || up && up.fileWay && up.fileWay(k) || null }, FILE_EDIT = /\.(docx?|pptx?|odt|odp|rtf|md|txt)$/i;
const FILEACT = {
 fileMenu: (a, el) => { const L = (act, i, t, cls) => `<a${cls ? ` class="${cls}"` : ""} data-act="${act}" data-arg="${esc(a)}">${ic(i)}${t}</a>`, W = fileWay;
  return wpPopup(el, `<b data-noi18n>${esc(a.split("/").pop())}</b>${FILE_EDIT.test(a) ? L("fileOpen", "pen", "Im Editor öffnen") : ""}${L("fileProgram", "open", "Im Programm öffnen")}${L("fileShow", "folder", "Im Ordner zeigen")}${W("path") ? L("filePath", "link", "Pfad kopieren") : ""}${W("fav") ? `<hr><a data-act="fileFav" data-arg="${esc(a)}">${STAR}${W("fav")(a) ? "Aus Favoriten nehmen" : "Zu Favoriten"}</a>` : ""}${W("make") ? L("fileMake", "spark", "Dokument daraus erstellen") : ""}${W("move") ? L("fileMove", "folder", "An anderen Ort legen") : ""}${W("rename") ? L("fileRename", "pen", "Umbenennen") : ""}${/\.(docx|pptx)$/i.test(a) ? L("filePdf", "doc", "Als PDF ablegen") : ""}${FILE.more(a)}${W("trash") ? "<hr>" + L("fileTrash", "trash", "In den Papierkorb", "dan") : ""}`) },
 fileOpen: a => FILE_EDIT.test(a) ? fileWay("open")(a) : FILEACT.fileProgram(a),
 fileProgram: a => API("/api/v2/office/oeffnen", {path: a}).then(() => toast(a.split("/").pop() + " öffnet im passenden Programm.")).catch(fail),
 fileShow: a => API("/api/v2/office/zeigen", {path: a}).catch(fail),
 filePath: a => copyText(fileWay("path")(a)), fileFav: a => fileWay("favSet")(a, !fileWay("fav")(a)), fileRename: a => fileWay("rename")(a),
 fileMake: a => fileWay("make")(a), fileMove: a => fileWay("move")(a), fileTrash: a => fileWay("trash")(a),
 filePdf: async a => { toast("Das PDF entsteht …"); try { const r = await API("/api/v2/pdf", {path: a}); toast("PDF erstellt: " + r.pdf.split("/").pop(), "ok"); FILE.made(); return r } catch(e){ fail(e) } }
};

/* ---------- Hochladen ----------
   list: [[Name oder Weg mit Unterordnern, Datei]]. to: kind (tpl, owntpl, contract, shared, evidence, folder: genau in dir, leer = Inbox oder Projekt), dir (Ordner), org (Organisation bei tpl), step(i, n, name).
   Ergebnis: {rels, bad}. Nichts wird überschrieben, das regelt der Server. */
const UP_MAX = 300e6;
async function uploadFiles(list, to = {}){ const rels = [], bad = [], H = {"X-Cockpit": "1", "Content-Type": "application/octet-stream"}; if(to.kind) H["X-Kind"] = to.kind; if(to.dir) H["X-Dir"] = encodeURIComponent(to.dir); if(to.org) H["X-Org"] = encodeURIComponent(to.org); let i = 0;
 for(const [name, f] of list){ if(to.step) to.step(++i, list.length, name); if(f.size > UP_MAX){ bad.push(name + " (größer als 300 MB)"); continue }
  try { const r = await fetch("/api/v2/inbox/upload", {method: "POST", headers: {...H, "X-Rel": encodeURIComponent(name)}, body: f}), j = await r.json().catch(() => ({})); if(!r.ok) throw new Error(j.error || r.status); rels.push(j.rel) } catch(e){ bad.push(name + " (" + e.message + ")") } }
 return {rels, bad} }
/* Der Satz danach: „3 Dateien liegen jetzt in …“ und was nicht ging. where endet ohne Punkt. one, many: anderes Wort als Datei, Dateien. */
function uploadSaid(r, where, one = "Datei", many = "Dateien"){ const n = r.rels.length; toast([n ? `${n} ${n === 1 ? one + " liegt" : many + " liegen"} jetzt ${where}.` : "", r.bad.length ? "Nicht abgelegt: " + r.bad.join(", ") : ""].filter(Boolean).join(" "), n ? r.bad.length ? undefined : "ok" : "err") }
/* Dateien wählen. go bekommt die Liste für uploadFiles. */
function filePick(go, accept, single){ const i = document.createElement("input"); i.type = "file"; i.multiple = !single; if(accept) i.accept = accept; i.onchange = () => i.files.length && go([...i.files].map(f => [f.name, f])); i.click() }

/* ---------- Knöpfe an Vorschlägen: überall dieselben drei, in derselben Reihenfolge ----------
   yes, edit, no: Name der Aktion. arg: worum es geht. at: „act“ oder „do“. word: anderes Wort als „Übernehmen“, zum Beispiel wenn erst ein Fenster aufgeht. noWord: anderes Wort als „Ablehnen“. n: Zahl der Vorschläge, wenn der Knopf für mehrere gilt. */
const suggestBtns = ({yes, edit, no, arg = "", at = "act", word, noWord, icon, n = 1, off}) => { const a = at === "do" ? "a" : "arg", B = (act, cls, t, x = "") => `<button class="hbtn${cls}" data-${at}="${act}" data-${a}="${esc(arg)}"${x}>${t}</button>`;
 return `<span class="sgb">${B(yes, " p", `${ic(icon || "check")}<span>${n > 1 ? "Alle übernehmen" : word || "Übernehmen"}</span>`, off ? " disabled" : "")}${edit ? B(edit, "", "Ändern") : ""}${no ? B(no, "", n > 1 ? "Alle ablehnen" : noWord || "Ablehnen") : ""}</span>` };

/* ---------- Karten in zwei Spalten (Kundenseite, Überblick im Projekt) ----------
   Jede Karte hat einen festen Platz und zeigt zugeklappt zwei Einträge. foldRows: L Einträge, row zeichnet einen; o.tail (HTML nach den Einträgen, nur aufgeklappt), o.more (Wort auf dem Knopf), o.max (so viele stehen aufgeklappt da, weitere hinter „und n weitere“).
   Was aufgeklappt ist, merkt sich FOLD, solange die App offen ist. */
const FOLD = new Set(), FOLD_N = 2;
function foldRows(key, L, row, o = {}){ const rest = L.slice(FOLD_N), on = FOLD.has(key), more = o.more || rest.length + " mehr";
 return L.slice(0, FOLD_N).map(row).join("") + (rest.length || o.tail ? `<div class="fdr"${on ? "" : " hidden"}>${moreList(rest, o.max || 12, row)}${o.tail || ""}</div><button class="lnk fdb" data-act="fold" data-arg="${esc(key)}" data-more="${esc(more)}" aria-expanded="${on}">${on ? "Weniger zeigen" : more}</button>` : "") }
function foldToggle(key, el){ const on = !FOLD.has(key); FOLD[on ? "add" : "delete"](key); el.previousElementSibling.hidden = !on; el.setAttribute("aria-expanded", on); el.textContent = on ? "Weniger zeigen" : el.dataset.more }
/* Die letzte Karte der längeren Spalte rückt hinüber, solange es dadurch gleichmäßiger wird. Gerechnet wird zugeklappt, damit beim Aufklappen nichts springt. */
function balanceCols(A, B){ if(!A || !B || A.offsetTop !== B.offsetTop) return; const h = e => e.offsetHeight - [...e.querySelectorAll(".fdr:not([hidden])")].reduce((n, x) => n + x.offsetHeight, 0) + 14, sum = C => [...C.children].reduce((n, e) => n + h(e), 0);
 for(let i = 0; i < 4; i++){ const [l, s] = sum(A) > sum(B) ? [A, B] : [B, A], e = l.lastElementChild; if(l.children.length < 2 || h(e) >= sum(l) - sum(s)) return; s.append(e) } }
/* Leere Bereiche stehen in einer Zeile. L: [Name, Hinweis, Knöpfe als HTML, weitere Angaben am Element] */
const emptyLine = (cls, L) => L.length ? `<section class="${cls} emptl"><span class="mute">Noch leer:</span>${L.map(([t, tip, btn, attr]) => `<span class="emptc" ${attr || ""}${tip ? ` title="${esc(tip)}"` : ""}><span>${t}</span>${btn || ""}</span>`).join("")}</section>` : "";
