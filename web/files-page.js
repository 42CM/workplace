/* Dateien ansehen, aufgebaut wie „Heute“: links die Ordner mit ihren Dateien, in der Mitte die Favoriten-Dateien und darunter die gewählte Datei, rechts was sich zuletzt geändert hat.
   Der Verlauf zeigt immer alle Ordner. Ein Klick auf einen Ordner klappt ihn nur auf. Nur „Verlauf nur für diesen Ordner“ im Menü eines Ordners grenzt ein (F.dir), das steht
   dann über dem Verlauf. Dieser Ordner zeigt zuerst alles, was in ihm liegt (F.in = 0), der Zeitraum für alle Ordner und die „neu“-Zahlen bleibt davon unberührt (F.days).
   Favoriten und Ordnerfarben stehen in der Datenbank (document.favorite, document.color), MARK hält nur, was der Server zuletzt genannt hat.
   Eine Ansicht für alle Stellen: die Seite „Dateien“ zeigt den ganzen Vault, Projekte › Dokumente dasselbe ab dem Projektordner.
   fpMount(id, key, o) zeichnet sie in das Element mit dieser id. key hält Auswahl und Zeitraum je Stelle auseinander.
   o: root   Ordner, ab dem die Ansicht beginnt, "" ist der ganze Vault
      days   Zeitraum am Anfang, 0 heißt alles
      hint   Beispiel im leeren Suchfeld
      group  true: Filter für Folien, Texte und Notizen
      tag    Ordner => HTML hinter dem Namen
      below  () => HTML unter den Ordnern
      tools  HTML neben der Suche
      text   Aktion, die im Text der Dateien sucht
   Der Baum zeigt auf der Seite „Dateien“ zuerst nur die Favoriten-Ordner (FP.main), „Ganzer Vault“ zeigt alle. Die Wahl merkt sich dieser Rechner, der Verlauf bleibt davon unberührt.
   Die Ansicht merkt sich nichts über Dateien. Ordner und Zeiten kommen bei jedem Aufruf aus dem Vault, was geschah aus dem Protokoll.
   Ändern läuft über „Dokument erstellen“ (docOrder), Verschieben über denselben Dialog wie im Editor (dwMove), der Baum ist folMount.
   Die rechte Maustaste öffnet auf einer Datei das Menü aller Dateizeilen (web/parts.js), auf einem Ordner fpDirMenu.
   Gelesen vor dem Programm in cockpit.html. */
"use strict";
const FPS = {}, fpState = key => FPS[key] = FPS[key] || {k: key, days: null, in: 0, dir: "", q: "", group: "z", sel: "", data: null, one: null, pre: null, n: 0, t: 0, tq: 0, open: new Set(), key: "", root: ""};
let FP = fpState("all");      // die Ansicht, die gerade zu sehen ist
const FP_DAYS = [[1, "Seit gestern"], [7, "7 Tage"], [30, "30 Tage"], [0, "Alle"]], FP_KIND = {pres: "Präsentationen", text: "Textdokumente", pdf: "PDF", table: "Tabellen", note: "Notizen", image: "Bilder"};
const fpWay = d => d ? d.replace(/^(\d+ )?Projekte\//, "").split("/").join(" › ") : "Vault";
const fpDay = iso => { const d = iso.slice(0, 10), n = Math.round((d0(TODAY) - d0(d)) / 864e5); return n <= 0 ? "Heute" : n === 1 ? "Gestern" : `${DL[d0(d).getDay()]}, ${dm(d)}${d.slice(0, 4) === TODAY.slice(0, 4) ? "" : d.slice(0, 4)}` };
const fpWhen = iso => { const d = fpDay(iso); return `<span>${d}</span> ${iso.slice(11, 16)}` };
const fpOn = () => { const e = $("#fp"); return !!e && e.offsetParent !== null };
const fpDays = () => FP.dir ? FP.in : FP.days, fpNews = () => FP.days || 1;
const fpDir = () => FP.dir || FP.root, fpIn = d => d === FP.root || !FP.root || (d + "/").startsWith(FP.root + "/");
/* Meldung mit einem Weg zur Datei. Im Fenster des Editors zeigt sie das Hauptfenster. */
function toastTo(msg, rel){ const el = document.createElement("div"); el.innerHTML = `<span>${esc(msg)}</span> <b data-noi18n>${esc(rel.split("/").pop())}</b><br><span>Liegt unter</span> <span data-noi18n>${esc(fpWay(folUp(rel)))}</span> <button class="undo">Zeigen</button>`; $("#toast").appendChild(el); setTimeout(() => el.remove(), 15000);
 el.querySelector("button").onclick = () => { el.remove(); fpShow(rel) } }
function fpShow(rel){ if(DW_SOLO){ API("/api/app", {action: "show_main", arg: "file:" + rel}).catch(() => {}); try { if(window.opener && !window.opener.closed){ window.opener.nav("file:" + rel); window.opener.focus() } } catch(_){} return }
 dlgClose(); return fpGoto(folUp(rel), rel) }
/* The page „Dateien“ with this folder open in the tree and this file chosen */
function fpGoto(dir, rel){ Object.assign(fpState("all"), {sel: rel || "", one: null, pre: null, q: "", dir: "", in: 0}); const i = $("#v-dateien #fpq"); if(i) i.value = ""; go("dateien"); if(dir) folShow("fpfol", dir); if(rel) return fpPick(rel) }

/* Schmale Zeile über der Seite, solange Dateien in der Inbox warten. Die Zahl ist dieselbe wie bei „Inbox Upload“. Hineinziehen geht auf der ganzen Seite. */
const fpInbox = () => { const n = S.eingang.upload.length; return n ? `<div class="fpin">${ic("inbox")}<button class="lnk" data-act="page" data-arg="eingang">${n === 1 ? "1 Datei wartet in der Inbox" : n + " Dateien warten in der Inbox"}</button><span class="mute">Weitere kannst du hierher ziehen.</span><button class="hbtn" data-act="eingang" data-arg="dateien" title="Die KI liest die Dateien und legt sie im passenden Projekt ab. Jede Ablage lässt sich zurücknehmen.">${ic("spark")}Aufräumen</button></div>` : "" };
const fpPage = () => { const v = $("#v-dateien"); if(!$("#fphost")) v.innerHTML = '<div id="fpin"></div><div id="fphost"></div>'; $("#fpin").innerHTML = fpInbox(); return fpMount("fphost", "all", {root: "", days: 1, hint: "Zum Beispiel: die Präsentation von gestern zur Datenplattform"}) };
function fpMount(id, key, o){ const host = document.getElementById(id), old = $("#fp"), F = fpState(key); if(!host) return; if(FP !== F){ clearTimeout(FP.t); clearTimeout(FP.tq) }
 FP = Object.assign(F, {group: F.group, root: "", hint: "", kinds: false, tag: null, below: null, tools: "", text: ""}, o, {days: F.days, group: F.group, kinds: !!o.group}); if(F.days == null) F.days = store.get("fp.days." + (o.root ? "project" : "all"), o.days);
 if(old && (!host.contains(old) || old.dataset.k !== key)) old.closest(".fpx").remove();
 if(!$("#fp")){ host.innerHTML = `<div class="fpx${FP.root ? " in" : ""}"><div class="fpt">${micBtn("fpq")}<label class="q2 fpq">${ic("search")}<input id="fpq" data-voice="fpGo" value="${esc(FP.q)}" placeholder="${esc(FP.hint)}" aria-label="Datei suchen" autocomplete="off"><button class="ibtn" id="fpx" data-act="fpClear" aria-label="Suche leeren" title="Suche leeren" hidden>✕</button></label>${FP.tools}</div>
  <div class="fp" id="fp" data-k="${esc(key)}"><section class="pnl fpl" aria-label="Ordner"><div class="ph">${ic("folder")}Ordner<em class="nw" id="fpnw" hidden></em>${FP.root ? `<button class="lnk" data-act="fpWhole" title="Auf der Seite „Dateien“ den ganzen Vault zeigen, dieser Ordner ist dort aufgeklappt">Alle Ordner</button>` : ""}</div>${FP.root ? "" : `<div class="fpsw" id="fpsw" role="group" aria-label="Welche Ordner"></div>`}<div class="folbox" id="fpfol"></div><div id="fpfd"></div><div id="fpbe"></div></section>
   <section class="pnl fpf" id="fpfv" aria-label="Favoriten-Dateien"></section><section class="pnl fpr" id="fpr" aria-label="Ausgewählte Datei"></section>
   <section class="pnl fpm" aria-label="Verlauf"><div class="fph" id="fph"></div><div class="fpi" id="fpi" aria-live="polite"></div></section></div></div>`;
  $("#fpq").addEventListener("input", e => { FP.q = e.target.value; clearTimeout(FP.tq); FP.tq = setTimeout(fpLoad, 350) });
  $("#fpq").addEventListener("keydown", e => { if(e.key === "Enter") ACT.fpGo(); if(e.key === "Escape" && FP.q){ e.stopPropagation(); ACT.fpClear() } });
  $("#fpi").addEventListener("dragstart", e => { const a = e.target.closest("[data-rel]"); if(a){ e.dataTransfer.setData("text/rel", a.dataset.rel); FOL.fpfol.drag = a.dataset.rel } }); $("#fpi").addEventListener("dragend", () => { FOL.fpfol.drag = "" });
  $("#fpi").addEventListener("dblclick", e => { if(e.target.closest(".fpd")) ACT.fpOpen() });
  $("#fpfol").addEventListener("dblclick", e => { if(e.target.closest(".folf")) ACT.fpOpen() });
  $("#fpfv").addEventListener("dblclick", e => { if(e.target.closest(".fpv")) ACT.fpOpen() });
  $("#fp").addEventListener("contextmenu", e => { const a = e.target.closest(".folr[data-dir]"); if(a){ e.preventDefault(); fpDirMenu(a.dataset.dir, menuAt(e, a)) } });
  FP.key = ""; delete FOL.fpfol; fpSwitch(); fpTree() }
 else folFresh("fpfol");
 fpHead(); fpList(); fpFavs(); fpSide(); return fpLoad() }
const fpMain = () => !FP.root && (FP.main ?? (FP.main = !!+store.get("fp.main", 1)));
const fpSwitch = () => { const el = $("#fpsw"); if(el) el.innerHTML = [[1, "Favoriten-Ordner", "Ordner mit Stern. Rechte Maustaste auf einen Ordner, dann „Zu Favoriten“"], [0, "Ganzer Vault", "Alle Ordner und Dateien deines Vaults"]].map(([k, t, tip]) => `<button class="aufc${fpMain() === !!k ? " on" : ""}" aria-pressed="${fpMain() === !!k}" data-act="fpMain" data-arg="${k}" title="${tip}">${t}</button>`).join(""); fpFavDirs() };
/* Which folders the tree starts with. What is unfolded stays unfolded. */
function fpWide(all){ FP.main = !all; fpSwitch(); const T = FOL.fpfol; if(T){ T.main = !all; delete T.at[T.root]; T.top = 0 } }
const fpTree = async () => { await folMount("fpfol", {root: FP.root, main: fpMain(), wide: () => fpWide(true), any: true, files: true, max: 200, row: fpLeaf, tag: FP.tag, more: fpDirMore, drop: dwMove, count: d => ((FP.data || {}).counts || {})[d] || 0, tip: () => FP_DAYS.find(x => x[0] === fpNews())[1]}); fpFavDirs() };
const fpDirMore = d => `<i class="mm" role="button" tabindex="0" data-act="fpDirMenu" data-arg="${esc(d)}" title="Mehr: Favorit, Farbe, neues Dokument, neuer Ordner, umbenennen. Auch mit der rechten Maustaste" aria-label="Mehr">⋯</i>`;
/* A file in the tree */
const fpIsNew = rel => !!FP.data && !!FP.data.ready && (FP.data.new || []).includes(rel), fpTag = `<em class="nw">neu</em>`;
const fpLeaf = f => fileRow({rel: f.rel, name: f.name, ext: f.ext, tag: starred((MARK[f.rel] || {}).fav) + (fpIsNew(f.rel) ? fpTag : "")}, {act: "fpPick", on: FP.sel === f.rel});
/* Reads the list. While the server still reads the disk, the page asks again and stays usable. */
async function fpLoad(){ clearTimeout(FP.t); if(!fpOn()) return; const F = FP, n = ++FP.n; let r;
 try { r = await API("/api/v2/files/recent", {days: fpDays(), news: fpNews(), dir: fpDir(), q: FP.q.trim(), group: FP.group}) } catch(e){ r = {ready: true, err: e.message, items: [], bulk: [], counts: {}} } if(F !== FP || n !== FP.n || !fpOn()) return;
 if(r.marks) marksTake(r.marks); if(r.ready || !FP.data){ const was = FP.data, same = JSON.stringify((was || {}).new) === JSON.stringify(r.new); FP.data = r; if(!same){ folPaint("fpfol"); if(was && was.ready) folFresh("fpfol") } fpHead(); fpList() } else fpList();
 FP.t = setTimeout(() => { if(fpOn()) fpLoad() }, !r.ready ? 700 : r.busy ? 2000 : 15000) }
function fpHead(){ const be = $("#fpbe"), B = FP.below ? FP.below() : ""; if(be && be.dataset.h !== B){ be.dataset.h = B; be.innerHTML = B } const D = FP.data || {}, x = $("#fpx"); if(x) x.hidden = !FP.q; const nw = $("#fpnw"), all = FP.root ? (D.counts || {})[FP.root] || 0 : D.all || 0; if(nw){ nw.hidden = !all; nw.textContent = all + " neu"; nw.title = FP_DAYS.find(x => x[0] === fpNews())[1] } const q = FP.q.trim(), a = q && D.asked, name = FP.dir ? FP.dir.split("/").pop() : "";
 const said = a ? [a.kind && `<span>${FP_KIND[a.kind]}</span>`, a.since && `<span>${a.since === a.until ? fpDay(a.since) : dm(a.since) + " bis " + dm(a.until)}</span>`, a.words.length && `<span data-noi18n>${esc(a.words.join(" "))}</span>`].filter(Boolean).join(" · ") : "";
 const h = $("#fph"); if(!h) return; const H = `<div class="fphl"><h2>${q ? "<span>Gefunden</span>" : `<span>${fpDays() ? "Zuletzt in" : "Dateien in"}</span> ${name ? `<span data-noi18n>${esc(name)}</span>` : FP.root ? `<span>diesem Projekt</span>` : "<span>allen Ordnern</span>"}`}</h2><small class="mute">${D.ready ? `<span>${(q ? D.total : (D.total || 0)) === 1 ? "1 Datei" : (D.total || 0) + " Dateien"}</span>${q && name ? ` · <span data-noi18n>${esc(name)}</span>` : ""}${said ? " · " + said : ""}` : ""}</small></div>
  ${fpDir() ? `<button class="ibtn" data-act="deskDirOpen" data-arg="${esc(fpDir())}" title="Diesen Ordner im Explorer oder Finder zeigen" aria-label="Ordner öffnen">${ic("open")}</button>` : ""}${FP.kinds ? docSeg(FP.group, "fpGroup", true) : ""}${q ? "" : `<div class="fpc" role="group" aria-label="Zeitraum">${FP_DAYS.map(([d, t]) => `<button class="aufc${fpDays() === d ? " on" : ""}" aria-pressed="${fpDays() === d}" data-act="fpDays" data-arg="${d}">${t}</button>`).join("")}</div>`}${name ? `<div class="fpon">${ic("folder")}<span><span>Nur Ordner</span> <b data-noi18n title="${esc(FP.dir)}">${esc(name)}</b></span><button class="hbtn" data-act="fpEvery">Wieder alle zeigen</button></div>` : ""}`; if(h.dataset.h !== H){ h.dataset.h = H; h.innerHTML = H } }
/* In a project the way starts at its folder */
const fpAt = rel => { const d = folUp(rel); return FP.root && d.startsWith(FP.root + "/") ? d.slice(FP.root.length + 1).split("/").join(" › ") : FP.root === d ? "" : fpWay(d) };
const fpRow = f => fileRow({rel: f.rel, name: f.name, ext: f.ext, note: `<span>${esc(f.what)}</span>${fpAt(f.rel) ? ` · <span data-noi18n>${esc(fpAt(f.rel))}</span>` : ""}`, tag: !fpDays() && !FP.q.trim() && fpIsNew(f.rel) ? fpTag : "", time: f.at.slice(11, 16)}, {act: "fpPick", on: FP.sel === f.rel, cls: "fpd", attr: ' draggable="true"'});
const fpBulk = (b, i) => { const id = b.at + "|" + b.dir, o = FP.open.has(id); return `<div class="fpb"><div><b>${b.n} Dateien auf einmal geändert</b><small><span>${b.from.slice(11, 16)} bis ${b.at.slice(11, 16)} Uhr</span> · <span data-noi18n>${esc(fpWay(b.dir))}</span></small><small>Das passiert zum Beispiel beim Abgleich mit einer Cloud oder beim Kopieren eines Ordners. Sie zählen nicht als neu.</small></div><button class="hbtn" data-act="fpBulk" data-arg="${esc(id)}" aria-expanded="${o}">${o ? "Zuklappen" : "Einzeln zeigen"}</button></div>${o ? b.items.map(fpRow).join("") + (b.n > b.items.length ? `<p class="mute small">Und ${b.n - b.items.length} weitere.</p>` : "") : ""}` };
function fpList(){ const el = $("#fpi"), D = FP.data; if(!el) return; let H = "";
 if(!D || !D.ready) H = `<div class="empty"><span class="aspin"></span> Lese die Ordner …</div>`; else if(D.err) H = `<p class="err">${esc(D.err)}</p>`;
 else { const L = [...D.items.map(f => [f.at, fpRow(f)]), ...(D.bulk || []).map(b => [b.at, fpBulk(b)])].sort((a, b) => b[0].localeCompare(a[0])); let day = "";
  if(D.asked && D.asked.part && L.length) H += `<p class="mute small fpn">Keine Datei enthält alle Wörter. Das hier passt am besten.</p>`;
  if(!D.asked) H += WP.jobs.filter(j => fpIn(folUp(j.out)) && (!FP.dir || (j.out).startsWith(FP.dir + "/"))).map(j => `<div class="wpd job"><div class="spin"></div><span><b data-noi18n>${esc(j.out.split("/").pop())}</b><small>Die KI erstellt das Dokument …</small></span></div>`).join("");
  const top = H; H += L.map(([at, h]) => { const d = fpDay(at), x = d === day ? "" : `<h3>${d}</h3>`; day = d; return x + h }).join("");
  if(D.total > D.items.length) H += `<p class="mute small fpn">Gezeigt sind die neuesten ${D.items.length}. Mit der Suche oder „Verlauf nur für diesen Ordner“ im Menü eines Ordners siehst du weniger.</p>`;
  if(!L.length) H = top + (D.asked ? `<div class="empty">Dazu gibt es ${fpDir() ? "in diesem Ordner " : ""}keine Datei. Versuche ein anderes Wort oder lass den Tag weg.</div>` : `<div class="empty"><span>${fpDays() ? "In diesem Zeitraum hat sich hier nichts geändert." : FP.group !== "z" ? "Dateien dieser Art gibt es hier nicht." : "Hier liegen keine Dateien."}</span>${fpDays() ? `<br><button class="hbtn" data-act="fpDays" data-arg="0">Alle Dateien zeigen</button>` : ""}</div>`);
  if(D.asked && FP.text) H += `<p class="fpn"><button class="hbtn" data-act="${FP.text}">Im Text der Dateien suchen</button></p>`;
  if(D.elsewhere) H += `<p class="fpn"><button class="hbtn" data-act="fpAll">${D.elsewhere === 1 ? "1 Treffer" : D.elsewhere + " Treffer"} in anderen Ordnern zeigen</button></p>` }
 const k = FP.sel + H; if(FP.key === k) return; FP.key = k; const s = el.scrollTop, f = document.activeElement, a = el.contains(f) && f.dataset.arg; el.innerHTML = H; el.scrollTop = s; if(a){ const y = [...el.querySelectorAll("[data-act]")].find(b => b.dataset.arg === a); if(y) y.focus({preventScroll: true}) } }

/* The chosen file. The picture and the history come one after the other, nothing waits for the other. */
async function fpPick(rel){ Object.assign(FP, {sel: rel, one: null, pre: null}); fpList(); fpFavs(); folPaint("fpfol"); fpSide(); fpPre(rel);
 try { const r = await API("/api/v2/files/one", {path: rel}); if(FP.sel !== rel) return; FP.one = r; if(r.run) fpWatch(rel) } catch(e){ if(FP.sel !== rel) return; FP.one = {err: e.message}; FP.pre = {err: ""} } fpSide() }
async function fpPre(rel){ const ext = wpExt(rel), done = p => { if(FP.sel === rel){ FP.pre = p; fpSide() } };
 if(/^(png|jpe?g|gif|webp|svg)$/.test(ext)) return done({h: `<img src="${wpFile(rel)}" alt="">`});
 if(ext === "md") try { const r = await API("/api/v2/note/read", {path: rel}); return done({h: `<div class="nvb" data-noi18n>${mdRender(r.text.slice(0, 4000), "fp")}</div>`, txt: true}) } catch(e){ return done({err: e.message}) }
 if(!/^(docx?|pptx?|odt|odp|rtf|pdf)$/.test(ext)) return done({err: "Für diese Art von Datei gibt es hier keine Vorschau."});
 try { const i = await API("/api/v2/office/info", {path: rel}); done(i.pages ? {h: `<img src="${dwImg(i, 1, 720)}" alt="">`, n: i.pages, art: i.art} : {err: i.error || "Eine Vorschau ist gerade nicht möglich."}) } catch(e){ done({err: e.message}) } }
/* A favourite that no longer lies where it was */
const fpGone = (r, i) => `<div class="wpd fpv gone" title="${esc(r)}">${i}<span><b data-noi18n>${esc(r.split("/").pop())}</b><small>liegt nicht mehr hier</small></span><button class="ibtn" data-act="fpUnfav" data-arg="${esc(r)}" title="Aus Favoriten nehmen" aria-label="Aus Favoriten nehmen">✕</button></div>`;
/* Below the favourite folders: those that are gone, or how to choose the first one */
function fpFavDirs(){ const el = $("#fpfd"); if(!el) return; const F = fpMain() ? Object.entries(MARK).filter(([, m]) => m.fav && m.dir) : [], T = (FOL.fpfol || {}).at, none = fpMain() && T && T[""] && !T[""].dirs.length, H = F.filter(([, m]) => !m.there).map(([r]) => fpGone(r, ic("folder"))).join("") + (none ? `<p class="mute small">Noch keine Favoriten-Ordner. Unter „Ganzer Vault“ rechte Maustaste auf einen Ordner, dann „Zu Favoriten“.</p>` : ""); if(el.dataset.h !== H){ el.dataset.h = H; el.innerHTML = H } }
/* The favourite files. Only those that lie in this view. */
function fpFavs(){ fpFavDirs(); const F = Object.entries(MARK).filter(([rel, m]) => m.fav && !m.dir && fpIn(folUp(rel))), name = r => r.split("/").pop(), put = (el, H) => { if(el && el.dataset.h !== H){ el.dataset.h = H; el.innerHTML = H } };
 put($("#fpfv"), `<div class="ph">${STAR}Favoriten-Dateien</div><div class="fpvs">${F.length ? F.map(([r, m]) => m.there ? fileRow({rel: r, name: name(r), note: `<span data-noi18n>${esc(fpAt(r) || name(folUp(r)))}</span>`, tag: starred(true)}, {act: "fpPick", on: FP.sel === r, cls: "fpv"}) : fpGone(r, extB(fileExt(r)))).join("") : `<p class="mute small">Noch keine Favoriten-Dateien. Rechte Maustaste auf eine Datei, dann „Zu Favoriten“.</p>`}</div>`) }
function fpSide(){ const el = $("#fpr"); if(!el) return; $("#fp").classList.toggle("sel", !!FP.sel); const rel = FP.sel, o = FP.one, p = FP.pre;
 const fav = !!(MARK[rel] || {}).fav, top = `<div class="ph">${ic("spark")}Ausgewählt${rel ? `<button class="act lite" data-act="fileFav" data-arg="${esc(rel)}" aria-pressed="${fav}">${STAR}${fav ? "Aus Favoriten nehmen" : "Zu Favoriten"}</button>` : ""}</div>`;
 if(!rel){ el.innerHTML = `${top}<div class="empty">${ic("note")}<br>Klick auf eine Datei. Hier siehst du dann Vorschau, Ort und Verlauf.</div>`; el.dataset.h = ""; return }
 const back = `${top}<button class="hbtn fpz" data-act="fpBack">‹ Zurück zum Verlauf</button>`, name = rel.split("/").pop();
 const pic = !p ? `<div class="fpp wait"><span class="aspin"></span></div>` : p.h ? `<button class="fpp${p.txt ? " txt" : ""}" data-act="fpOpen" title="Öffnen" aria-label="Öffnen">${p.h}</button>${p.n > 1 ? `<small class="mute fpnn">${p.art === "folie" ? p.n + " Folien" : p.n + " Seiten"}</small>` : ""}` : p.err ? `<div class="fpp none">${extB(wpExt(rel))}<span>${esc(p.err)}</span></div>` : "";
 const H = o && o.err ? `${back}<h2 data-noi18n>${esc(name)}</h2><p class="err">${esc(o.err)}</p>` : `${back}<div class="fpn2"><h2 data-noi18n>${esc(name)}</h2><button class="ibtn" data-act="fileMenu" data-arg="${esc(rel)}" title="Mehr" aria-label="Mehr">⋯</button></div><button class="fpo" data-act="fpFolder" title="Diesen Ordner links zeigen">${ic("folder")}<span data-noi18n>${esc(fpWay(folUp(rel)))}</span></button>
  <div class="fpa">${o && o.run ? `<div class="fpw"><span class="aspin"></span><span>Die KI arbeitet an dieser Datei.</span></div>` : `<button class="bigbtn" data-act="fpChange" ${o ? "" : "disabled"}>${ic("spark")}Mit KI ändern</button>`}<button class="hbtn" data-act="fpOpen">${ic("note")}Öffnen</button><button class="hbtn" data-act="fpMove" ${!o || o.hold || o.run ? "disabled" : ""}>${ic("folder")}An anderen Ort legen</button>${o && o.hold ? `<small class="mute">${esc(o.hold)}</small>` : ""}${o && o.frozen ? `<small class="mute">${esc(o.frozen)}</small>` : ""}</div>${pic}
  <h3>Verlauf dieser Datei</h3>${o ? `<ol class="fps">${o.story.map(e => `<li><b>${esc(e.what)}</b><small>${fpWhen(e.at)}</small>${e.note ? `<small class="nt">${e.what === "Verschoben" && e.note.startsWith("aus ") ? "<span>aus</span> " : ""}<span data-noi18n>${esc((n => n.length > 160 ? n.slice(0, 160) + "…" : n)(e.what === "Verschoben" ? e.note.replace(/^aus /, "") : e.note))}</span></small>` : ""}</li>`).join("")}</ol>${o.story.some(e => !/^(Verschoben|Umbenannt)$/.test(e.what)) && /^(md|txt|docx|pptx)$/.test(o.ext) ? `<p class="mute small">Frühere Stände holst du im Editor zurück.</p>` : ""}` : '<p class="mute small">Lade Verlauf …</p>'}`;
 if(el.dataset.h !== H){ el.dataset.h = H; el.innerHTML = H } }
/* The same window as everywhere. „Diese Datei ändern“ is an order for this file, „Neue Datei daraus“ a new document made from it. */
function fpChange(rel){ const o = FP.one; if(!o || o.rel !== rel) return; const ed = /^(docx|pptx|md|txt)$/.test(o.ext), stem = o.name.replace(/\.[^.]+$/, "");
 docOrder({title: "Dokument ändern", name: stem, client: o.client, project: o.project, dir: o.pdir, names: [stem, o.project, o.client], files: [rel], from: rel, folder: false,
  hint: "Sag oder schreib, was sich ändern soll. Vorher legt work/place eine Kopie an.", example: "z. B. Kürze die Einleitung auf drei Sätze und ergänze am Ende die nächsten Schritte.",
  result: {rel, why: o.frozen || (ed ? "" : "Diese Art von Datei kann die KI nicht selbst ändern. Sie legt eine neue Datei daneben.")},
  done: (out, change) => { if(change){ if(FP.sel === rel && FP.one) FP.one.run = true; fpSide(); fpWatch(rel) } else wpJobAdd(out) }}) }
const FPW = {};
function fpWatch(rel){ if(FPW[rel]) return; FPW[rel] = steadyPoll(async () => { let s; try { s = await API("/api/v2/office/ki/status", {path: rel}) } catch(e){ return }
  if(s.status === "wartet" || s.status === "läuft") return; clearInterval(FPW[rel]); delete FPW[rel]; const e = s.verlauf[s.verlauf.length - 1] || {};
  if(s.status === "fertig") toastTo("Geändert:", rel); else if(s.status === "fehler") toast(e.msg || "Die KI konnte die Datei nicht ändern.", "err"); fpNew(rel) }, 2500) }
/* Something changed: read again, also the chosen file */
function fpNew(rel){ if(!fpOn()) return; fpLoad(); folFresh("fpfol"); if(rel && FP.sel === rel) fpPick(rel) }
function fpMoved(a, b){ const to = x => x === a ? b : x.startsWith(a + "/") ? b + x.slice(a.length) : x, was = FP.sel, T = FOL.fpfol; Object.values(FPS).forEach(F => { F.sel = to(F.sel); F.dir = to(F.dir) });
 if(T) Object.keys(T.open).forEach(d => { if(to(d) !== d){ T.open[to(d)] = T.open[d]; delete T.open[d] } }); fpNew(FP.sel !== was ? FP.sel : "") }

/* ---------- Favoriten und Farben ---------- */
const MARK = {}; let markAt = 0;
function marksTake(L){ const N = JSON.stringify(L); if(marksTake.was === N) return; marksTake.was = N; Object.keys(MARK).forEach(k => delete MARK[k]); L.forEach(m => { MARK[m.rel] = m }); Object.keys(FOL).forEach(folPaint); if($("#fp")){ const D = L.filter(m => m.fav && m.dir && m.there).map(m => m.rel).join("|"); if(marksTake.dirs !== D && fpMain()) folFresh("fpfol").then(fpFavDirs); marksTake.dirs = D; fpFavs(); fpSide() } }
const marksLoad = () => { if(Date.now() - markAt < 5000) return; markAt = Date.now(); return API("/api/v2/files/marks", {}).then(r => marksTake(r.marks)).catch(() => {}) };
window.addEventListener("load", () => setTimeout(marksLoad, 1500)); window.addEventListener("focus", marksLoad);        // another window may have changed them
const markSet = (rel, o) => API("/api/v2/file/mark", {path: rel, ...o}).then(r => { marksTake(r.marks); if("fav" in o) toast(o.fav ? "Zu den Favoriten gelegt." : "Aus den Favoriten genommen.") }).catch(fail);
const fullPath = rel => { const v = String(S.vault_path || ""), w = v.includes("\\"); return v.replace(/[\\/]+$/, "") + (w ? "\\" + rel.split("/").join("\\") : "/" + rel) };

/* ---------- Menü eines Ordners ---------- */
const FP_COLOR = [["red", "Rot"], ["orange", "Orange"], ["yellow", "Gelb"], ["green", "Grün"], ["teal", "Türkis"], ["blue", "Blau"], ["purple", "Violett"]];
async function fpDirMenu(dir, el){ const up = folUp(dir), here = L => ((L || {}).dirs || []).find(x => x.rel === dir); let d = here(((FOL.fpfol || {}).at || {})[up]);
 if(!d) try { d = here(await API("/api/v2/place/level", {dir: up, files: true})) } catch(_){} if(!d) return toast("Diesen Ordner gibt es nicht mehr.", "err");
 const m = MARK[dir] || {}, L = (act, i, t, cls) => `<a${cls ? ` class="${cls}"` : ""} data-act="${act}" data-arg="${esc(dir)}">${ic(i)}${t}</a>`, C = (k, t) => `<button class="${k ? "fcs fc-" + k : "fcn"}${(m.color || "") === k ? " on" : ""}" aria-pressed="${(m.color || "") === k}" data-act="fpColor" data-arg="${k}|${esc(dir)}" title="${t}" aria-label="${t}">${k ? "" : "Keine"}</button>`;
 return wpPopup(el, `<b data-noi18n>${esc(d.name)}</b><a data-act="fileFav" data-arg="${esc(dir)}">${STAR}${m.fav ? "Aus Favoriten nehmen" : "Zu Favoriten"}</a><h6>Farbe</h6><div class="ph">${FP_COLOR.map(([k, t]) => C(k, t)).join("")}${C("", "Keine")}</div>${FP.dir === dir ? L("fpEvery", "clock", "Verlauf wieder für alle Ordner") : L("fpOnly", "clock", "Verlauf nur für diesen Ordner")}<hr>${d.no ? `<p>Hier legt work/place selbst ab.</p>` : L("fpDirDoc", "spark", "Dokument hier erstellen") + L("fpDirNew", "plus", "Neuer Unterordner") + L("fpDirUp", "upload", "Dateien hier ablegen")}<hr>${L("deskDirOpen", "open", "Im Explorer oder Finder zeigen")}${L("filePath", "link", "Pfad kopieren")}<hr>${d.keep ? `<p>${esc(d.keep)}</p>` : L("fpDirName", "pen", "Umbenennen") + (d.more ? `<p>In den Papierkorb kommt nur ein leerer Ordner.</p>` : L("fpDirTrash", "trash", "In den Papierkorb", "dan"))}`) }

/* ---------- Umbenennen und neuer Unterordner ----------
   o: dir (rel ist ein Ordner), inside (in rel entsteht ein neuer Ordner) */
const NM = {rel: "", o: {}};
function nameDlg(rel, o = {}){ Object.assign(NM, {rel, o}); const name = rel.split("/").pop(), ext = o.dir || o.inside ? "" : (name.match(/\.[^.]+$/) || [""])[0];
 dlg(`<h3>${ic(o.inside ? "folder" : "pen")} ${o.inside ? "Neuer Unterordner" : o.dir ? "Ordner umbenennen" : "Datei umbenennen"}</h3><p style="margin:0 0 8px">${o.inside ? "<span>In</span> " : ""}<b data-noi18n>${esc(name)}</b></p><div class="qform"><label style="grid-column:span 2"><span class="micl">${o.inside ? "Name" : "Neuer Name"} ${micBtn("fpnm")}</span><input id="fpnm" maxlength="120" autocomplete="off" value="${o.inside ? "" : esc(ext ? name.slice(0, -ext.length) : name)}"></label></div>${o.inside ? "" : `<p class="mute small" style="margin:8px 0 0">${ext ? `<span>Die Endung</span> <span data-noi18n>${esc(ext)}</span> <span>bleibt.</span> ` : ""}<span>Verweise in der Daily Note und im Projekt ziehen mit.</span></p>`}<div class="bb"><button class="hbtn" data-act="dlgClose">Abbrechen</button><button class="bigbtn" data-act="fpNameGo">${o.inside ? "Anlegen" : "Umbenennen"}</button></div>`);
 const i = $("#fpnm"); i.focus(); i.select(); i.addEventListener("keydown", e => { if(e.key === "Enter"){ e.preventDefault(); $("#dlg .bigbtn").click() } }) }
async function renameTo(rel, name, dir){ const open = DW.rel && (DW.rel === rel || dir && DW.rel.startsWith(rel + "/")) ? DW.rel : ""; if(open && !(await dwLeave())) return false;
 const r = await API("/api/v2/file/rename", {path: rel, name}), old = rel.split("/").pop(), to = r.rel.split("/").pop(); if(r.rel === rel) return true; if(open) await dokWechsel(r.rel + open.slice(rel.length)); else if(DW_SOLO) dwListe(); fpMoved(rel, r.rel); if(!$("#fp")) softReload();
 undoToast(uiT("Umbenannt in") + " " + to, () => renameTo(r.rel, dir ? old : old.replace(/\.[^.]+$/, ""), dir));
 API("/api/v2/files/linked", {old: rel, new: r.rel}).then(x => { const n = x.notes.length; if(n) toast(`${uiT(n === 1 ? "Eine Notiz verweist noch auf den alten Namen:" : "Diese Notizen verweisen noch auf den alten Namen:")} ${x.notes.slice(0, 3).map(y => y.split("/").pop().replace(/\.md$/, "")).join(", ")}${n > 3 ? ` (+${n - 3})` : ""}`) }).catch(() => {}); return true }
const FPACT = {
 fpPick: a => fpPick(a),
 fpBack: () => { Object.assign(FP, {sel: "", one: null, pre: null}); fpList(); fpFavs(); folPaint("fpfol"); fpSide() },
 fpDays: a => { FP.in = +a; if(+a || !FP.dir){ FP.days = +a; store.set("fp.days." + (FP.root ? "project" : "all"), FP.days) } fpHead(); return fpLoad() },
 fpGo: () => { clearTimeout(FP.tq); FP.q = $("#fpq").value; return fpLoad() },
 fpClear: () => { FP.q = ""; const i = $("#fpq"); i.value = ""; i.focus(); fpHead(); return fpLoad() },
 fpAll: () => { if(!FP.dir && FP.root){ const q = FP.q; fpGoto(""); FP.q = q; $("#fpq").value = q; return fpLoad() } return FPACT.fpEvery() },
 fpEvery: () => { FP.dir = ""; FP.key = ""; fpHead(); return fpLoad() },
 fpOnly: a => { FP.dir = a; FP.in = 0; FP.key = ""; fpHead(); return fpLoad() },
 fpDirMenu: (a, el) => fpDirMenu(a, el),
 fpUnfav: a => markSet(a, {fav: false}),
 fpColor: a => { const i = a.indexOf("|"); return markSet(a.slice(i + 1), {color: a.slice(0, i)}) },
 fpDirDoc: async a => { try { const g = await API("/api/v2/place/guess", {path: a + "/Neu"}), n = a.split("/").pop(); docOrder({name: n, project: g.project, client: g.client, dir: g.pdir, names: [n, g.project, g.client], place: a, done: wpJobAdd}) } catch(e){ fail(e) } },
 fpDirNew: a => nameDlg(a, {inside: true}), fpDirName: a => nameDlg(a, {dir: true}),
 fpDirUp: a => filePick(async L => { toast("Wird abgelegt …"); const r = await uploadFiles(L, {kind: "folder", dir: a}); uploadSaid(r, `in „${a.split("/").pop()}“`); fpNew() }),
 fpDirTrash: async a => { try { const n = a.split("/").pop(); undoable(await API("/api/v2/file/folder_trash", {path: a}), n + " liegt im Papierkorb.", () => fpNew()); if((FP.dir + "/").startsWith(a + "/")) FP.dir = ""; fpNew() } catch(e){ fail(e) } },
 fpNameGo: () => dlgSave(async () => { const {rel, o} = NM, v = $("#fpnm").value; try { if(!o.inside) return await renameTo(rel, v, o.dir); const r = await API("/api/v2/file/folder", {dir: rel, name: v}); await folLoad("fpfol", FP.root, true); folShow("fpfol", r.rel); return true } catch(e){ fail(e); return false } }),
 fpMain: a => { store.set("fp.main", +a); fpWide(!+a); return fpTree() },
 fpWhole: () => fpGoto(FP.root),
 fpGroup: a => { FP.group = a; fpHead(); return fpLoad() },
 fpBulk: a => { FP.open.has(a) ? FP.open.delete(a) : FP.open.add(a); fpList() },
 fpFolder: () => { const d = folUp(FP.sel); if(!fpIn(d)) return fpGoto(d, FP.sel); return folShow("fpfol", d) },
 fpOpen: () => { const r = FP.sel, o = FP.one; if(o && o.plan && o.project) return planOpen(o.project, "board"); return FILEACT.fileOpen(r) },
 fpMove: () => dwMove(FP.sel, ""),
 fpChange: () => fpChange(FP.sel)
};
