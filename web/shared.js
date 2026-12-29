/* Fensterrahmen, Meldungen und Einsprechen (ab 2.22.0). Diese drei gibt es nur hier: web/cockpit.html, web/project-window.html und
   web/project-picture.html laden diese Datei und web/shared.css vor ihren eigenen. werkzeuge/tests/sharedtest.py prüft, dass keine zweite Umsetzung entsteht.
   Voraussetzung der Seite: API und ic("mic") sowie die Behälter #ovl > #dlg und #toast. */
"use strict";
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
/* What a page adds to the frame: behind = what rests while a window is open, ask = own question before closing (true: asked),
   closed = own cleanup, lost = dictated text whose field is gone went to the inbox, act = where data-act names are looked up */
const FRAME = {typed: false, then: null, behind: () => [], ask: () => false, closed: () => {}, lost: () => {}, act: () => null};
let lastClick = 0, lastBtn = null, DLG_FROM = null;
document.addEventListener("click", e => { lastClick = Date.now(); const b = e.target.closest && e.target.closest("button"); if(b && !b.closest("#ovl")) lastBtn = b }, true);

/* ---------- Meldungen ---------- */
/* Innerhalb der Projektseite erscheinen Meldungen in der App, also immer an derselben Stelle */
const outerPage = () => { try { return document.documentElement.classList.contains("embed") && parent !== window && parent.toast ? parent : null } catch(_){ return null } };
/* kind: "err" bleibt länger, "live" ist eine Anzeige, die sich beim Ziehen laufend ändert */
function toast(msg, kind){ const up = outerPage(); if(up) return up.toast(msg, kind); const box = $("#toast"); let t = kind === "live" && box.querySelector(".live");
 if(t){ t.textContent = msg; clearTimeout(t.tm) } else { t = document.createElement("div"); if(kind) t.className = kind; t.textContent = msg; [...box.children].forEach(e => { if(e.textContent === t.textContent && !e.querySelector("button")) e.remove() }); box.appendChild(t) }
 t.tm = setTimeout(() => t.remove(), kind === "err" ? 8000 : kind === "live" ? 2000 : 4500) }
const fail = e => e.quiet ? undefined : toast(e.message || String(e), "err");
/* Meldung mit „Rückgängig“. fn liefert false, wenn es selbst schon gemeldet hat. Mit key löst eine neue Meldung die vorige ab. */
function undoToast(msg, fn, tip, key){ const up = outerPage(); if(up) return up.undoToast(msg, fn, tip, key); const box = $("#toast"), el = document.createElement("div"); if(key){ box.querySelectorAll("[data-key]").forEach(e => e.dataset.key === key && e.remove()); el.dataset.key = key }
 el.innerHTML = `${esc(msg)} <button class="undo"${tip ? ` title="${esc(tip)}"` : ""}>Rückgängig</button>`; box.appendChild(el); setTimeout(() => el.remove(), 9000);
 el.querySelector("button").onclick = async () => { el.remove(); try { if(await fn() !== false) toast("Zurückgenommen.") } catch(e){ fail(e) } } }

/* ---------- Größe der Oberfläche ---------- */
/* Strg + und Strg −, auf dem Mac Cmd, dazu Strg mit dem Mausrad. Strg+0 stellt zurück. Das Fenster vergrößert die Hülle (app.py, app_mac.py), die Größe
   steht nur in der Einstellung ui_zoom. Ohne Hülle bleibt es beim Zoom des Browsers. how: "in", "out", "reset" oder eine Zahl in Prozent. */
const inShell = () => { try { return !!(window.pywebview || parent.pywebview) } catch(_){ return false } };
let zoomRun = Promise.resolve(), zoomAt = 0;
const uiZoom = how => zoomRun = zoomRun.then(async () => { try { const r = await API("/api/app", {action: "zoom", arg: how}); toast(`Größe ${r.zoom} %`, "live"); (outerPage() || window).dispatchEvent(new CustomEvent("uizoom", {detail: r.zoom})) } catch(e){ fail(e) } });
const zoomKey = e => !(e.ctrlKey || e.metaKey) || e.altKey ? "" : e.key === "+" || (e.key === "=" && e.code === "Equal") ? "in" : e.key === "-" ? "out" : e.key === "0" ? "reset" : "";
document.addEventListener("keydown", e => { const how = zoomKey(e); if(!how || e.defaultPrevented || !inShell()) return; e.preventDefault(); uiZoom(how) });
/* Kleine Schritte kommen vom Touchpad (zwei Finger spreizen) und bleiben dem Fenster überlassen */
document.addEventListener("wheel", e => { if(!(e.ctrlKey || e.metaKey) || e.defaultPrevented || Math.abs(e.deltaY) < 40 || !inShell()) return; e.preventDefault(); if(Date.now() - zoomAt < 120) return; zoomAt = Date.now(); uiZoom(e.deltaY < 0 ? "in" : "out") }, {passive: false});

/* ---------- Fenster ---------- */
/* html beginnt mit <h3> und endet mit <div class="bb">: links Abbrechen, rechts der Hauptknopf */
function dlg(html){ const box = $("#dlg"); if(!$("#ovl").classList.contains("on")) DLG_FROM = document.activeElement !== document.body ? document.activeElement : Date.now() - lastClick < 10000 ? lastBtn : null;
 FRAME.typed = false; FRAME.then = null; box.innerHTML = html; $("#ovl").classList.add("on"); dlgLock(0); const h = box.querySelector("h3"); h ? box.setAttribute("aria-label", h.textContent) : box.removeAttribute("aria-label");
 const f = $("#dlg .wec") || $$("#dlg textarea, #dlg input:not([type=hidden]), #dlg .bigbtn").find(x => x.offsetParent && !x.disabled);
 if(f && f.classList.contains("bigbtn") && /Papierkorb|löschen|leeren|entfernen|Verwerfen/i.test(f.textContent)){ const no = $('#dlg [data-act="dlgClose"]'); if(no){ no.focus(); return } }   /* Rückfrage vor dem Entfernen: Enter bricht ab */
 if(f){ box.scrollTop = 0; f.focus({preventScroll: f.getBoundingClientRect().top > innerHeight}) } }
document.addEventListener("input", e => { if(e.isTrusted && e.target.closest && e.target.closest("#dlg") && !e.target.closest(".vsvoice")) FRAME.typed = true });
/* Esc, Klick daneben und „Zurück“: Getipptes und eine laufende Aufnahme gehen nicht still verloren, work/place fragt nach. „Abbrechen“ schließt sofort. */
function dlgAsk(txt, btns){ const old = $("#nvask"); if(old) return old.remove(); const d = document.createElement("div"); d.id = "nvask"; d.className = "nvask"; d.innerHTML = `<b>${txt}</b> ${btns}`; $("#dlg").prepend(d); d.scrollIntoView({block: "nearest"}) }
const dlgFilled = () => [...$$("#dlg textarea, #dlg input")].some(i => /^(textarea|text|email|url|tel)$/.test(i.type) && !i.closest(".vsvoice") && i.value.trim() && i.value !== i.defaultValue) || $$("#dlg .pw input[type=hidden]").some(i => i.value !== i.dataset.alt);
const dlgOn = () => $("#ovl").classList.contains("on");
/* Esc und Klick daneben. Die App ruft dlgEsc selbst auf, weil dort vorher Menüs an der Reihe sind. */
function frameKeys(){ let from = null; document.addEventListener("mousedown", e => from = e.target, true); document.addEventListener("click", e => { if(e.target === $("#ovl") && from === e.target) dlgEsc() }); document.addEventListener("keydown", e => { if(e.key === "Escape" && dlgOn()){ e.preventDefault(); dlgEsc() } }) }
function dlgEsc(){ if(FRAME.ask()) return; const w = VOICE.who;
 if(w && w.inside() && !VOICE.drop && (VOICE.st === 1 || !w.keep)) return dlgAsk(VOICE.st === 1 ? "Die Aufnahme läuft noch." : "Dein Text wird gerade geschrieben.", `${VOICE.st === 1 ? '<button class="bigbtn" data-act="recStop">Fertig</button> ' : ""}<button class="hbtn" data-act="nvAskKeep">${VOICE.st === 1 ? "Weiter sprechen" : "Warten"}</button> <button class="hbtn" data-act="dlgWeg">Verwerfen</button>`);
 if(FRAME.typed && dlgFilled()) return dlgAsk("Dein Text ist noch nicht gespeichert.", `<button class="bigbtn" data-act="nvAskKeep">Weiter schreiben</button> <button class="hbtn" data-act="dlgWeg">Verwerfen</button>`);
 dlgCloseNow() }
function dlgCloseNow(){ if(SAME.stop) SAME.stop(); const then = FRAME.then; FRAME.then = null; dlgLock(0); $("#ovl").classList.remove("on"); $("#dlg").classList.remove("nvw", "wide"); FRAME.typed = false; voiceLeave(); FRAME.closed(); if(then) then() }
const dlgClose = () => { if(!FRAME.ask()) dlgCloseNow() };
/* Während des Speicherns nimmt der Dialog nichts an, sonst ginge Nachgetipptes verloren */
function dlgLock(on){ $("#dlg").inert = !!on; $("#dlg").classList.toggle("wartet", !!on) }
/* Speichern aus einem Dialog: Er bleibt mit allem Getippten stehen, bis der Server ja gesagt hat. run liefert bei einem Fehler nichts zurück. */
async function dlgSave(run){ dlgLock(1); const r = await run(); if(r) dlgCloseNow(); else dlgLock(0); return r }
/* Offener Dialog: Tab und Tastenkürzel bleiben darin; danach steht der Fokus wieder auf dem Knopf, der ihn geöffnet hat */
new MutationObserver(() => { const on = $("#ovl").classList.contains("on"), wiz = $("#wiz"), rest = FRAME.behind().filter(Boolean); if(!on && wiz && wiz.classList.contains("on")) return; if(!rest.length || rest[0].inert === on) return;
 if(on && document.activeElement !== document.body && !$("#ovl").contains(document.activeElement)) DLG_FROM = document.activeElement; rest.forEach(e => e.inert = on); if(on) return;
 const same = f => $$(`button[data-act],button[data-do]`).find(b => b.dataset.act === f.dataset.act && b.dataset.do === f.dataset.do && b.dataset.arg === f.dataset.arg && b.dataset.a === f.dataset.a && b.offsetParent) || null;
 if(DLG_FROM && !DLG_FROM.isConnected && DLG_FROM.dataset && (DLG_FROM.dataset.act || DLG_FROM.dataset.do)) DLG_FROM = same(DLG_FROM);   /* Seite inzwischen neu gezeichnet */
 if(DLG_FROM && DLG_FROM.isConnected && DLG_FROM.tagName === "BUTTON" && (document.activeElement === document.body || $("#ovl").contains(document.activeElement))) DLG_FROM.focus({preventScroll: true}) }).observe(document.getElementById("ovl"), {attributes: true, attributeFilter: ["class"]});
document.addEventListener("keydown", e => { const i = e.target; if(e.key !== "Enter" || e.defaultPrevented || e.isComposing || !i.closest || !i.closest("#dlg") || i.form || i.tagName !== "INPUT" || !/^(text|email|tel|url)$/.test(i.type) || i.list || i.onkeydown) return;
 const B = $$("#dlg .bigbtn").filter(b => b.offsetParent && !b.disabled); if(B.length === 1 && /Save|Go$|Create|Anlegen/i.test(B[0].dataset.act || B[0].dataset.do || "")){ e.preventDefault(); B[0].click() } });

/* ---------- Einsprechen ---------- */
/* Eine Aufnahme zur selben Zeit. Whisper läuft auf dem Rechner. who bekommt sie: show(st, stand) bei jeder Änderung (1 Aufnahme, 2 Verschriften, 0 zu Ende),
   done(text, stand), wahlweise failed(meldung); inside() sagt, ob sie zum offenen Fenster gehört, keep lässt das Verschriften nach dem Schließen weiterlaufen. */
const VOICE = {st: 0, who: null, secs: 0, drop: false, poll: 0}, clock = s => Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
async function voiceStart(who, target = "auto", meta = {}){ if(VOICE.st){ toast(VOICE.st === 1 ? "Es läuft schon eine Aufnahme für ein anderes Feld." : "Die letzte Aufnahme wird noch beendet. Bitte einen Moment warten."); return false }
 const w = {inside: () => false, failed: m => toast(m, "err"), ...who}; Object.assign(VOICE, {st: 1, who: w, secs: 0, drop: false});
 try { await API("/api/rec/start", {target, meta}) } catch(e){ if(VOICE.who === w){ voiceEnd(); w.show(0) } w.failed(e.message); return false }
 if(VOICE.who !== w){ voiceReset(true); return false }   /* inzwischen verworfen */
 w.show(1, {secs: 0}); clearInterval(VOICE.poll); VOICE.poll = steadyPoll(voicePoll, 180); return true }
const voiceEnd = () => { clearInterval(VOICE.poll); Object.assign(VOICE, {st: 0, who: null, drop: false}) };
const voiceReset = cancel => (cancel ? API("/api/rec/stop", {cancel: true}).catch(() => {}) : Promise.resolve()).then(() => API("/api/rec/reset", {})).catch(() => {});
async function voicePoll(){ const w = VOICE.who; let s; try { s = await API("/api/rec") } catch(_){ return } if(!w || VOICE.who !== w) return;
 if(s.state === "recording"){ if(VOICE.st === 1){ VOICE.secs = s.secs; w.show(1, s) } return }
 if(s.state === "transcribing" || s.state === "loading"){ VOICE.st = 2; return w.show(2, s) }
 const drop = VOICE.drop; voiceEnd(); await voiceReset(); w.show(0, s); if(drop) return;
 if(s.state === "error") return w.failed(s.error || "Die Aufnahme hat nicht geklappt."); if(s.state === "done") return w.done((s.text || "").trim(), s) }
async function voiceStop(){ if(VOICE.st !== 1) return; const w = VOICE.who; VOICE.st = 2; w.show(2, {state: "transcribing"}); try { await API("/api/rec/stop", {}) } catch(e){ if(VOICE.who === w) VOICE.st = 1; fail(e) } }
/* Wird schon verschriftet, läuft es zu Ende und der Text entfällt */
function voiceCancel(){ const w = VOICE.who; if(!w) return Promise.resolve(); if(VOICE.st === 2){ VOICE.drop = true; return Promise.resolve() } voiceEnd(); w.show(0); return voiceReset(true) }
/* Das Fenster schließt: Seine Aufnahme endet mit ihm, eine Aufnahme aus der Seite dahinter läuft weiter */
function voiceLeave(){ const w = VOICE.who; if(w && w.inside() && (VOICE.st === 1 || !w.keep)) voiceCancel() }

/* Einsprechen in ein beliebiges Feld: ein Aussehen, ein Wort. Der Text wird angehängt, mit data-voicenew ersetzt er den alten; data-voice nennt, was danach geschieht. */
const MIC = {id: null, after: null, get st(){ return VOICE.who && VOICE.who.id ? VOICE.st : 0 }};
const micBtn = (id, o = {}) => `<button type="button" class="hbtn micb${o.big ? " big" : ""}" data-act="micInto" data-arg="${id}" title="${o.tip || "Einsprechen (Whisper auf deinem Rechner)"}">${ic("mic")}<span>Einsprechen</span>${o.sub ? `<small>${o.sub}</small>` : ""}</button>`;
const micOf = id => $$(".micb").find(x => x.dataset.arg === id), micVisible = () => { const b = MIC.id && micOf(MIC.id); return !!b && b.offsetParent !== null };
const micInside = () => { const f = MIC.id && document.getElementById(MIC.id); return !!f && $("#dlg").contains(f) };
function micUI(){ $$(".micb").forEach(b => { const st = b.dataset.arg === MIC.id ? MIC.st : 0, t = st === 2 ? "Schreibe mit …" : st ? "Fertig" + (VOICE.secs ? " · " + clock(VOICE.secs) : "") : "Einsprechen"; b.classList.toggle("live", !!st); const s = b.querySelector("span"); if(s && (s.dataset.t || "Einsprechen") !== t){ s.dataset.t = t; s.textContent = t } }); micBar() }
/* Läuft eine Aufnahme und ihr Knopf ist nicht mehr zu sehen (Seite gewechselt, neu geladen), bleibt eine Leiste zum Beenden stehen. */
function micBar(){ let el = $("#micbar"); if(!MIC.st || VOICE.drop || micVisible()){ if(el) el.remove(); return }
 if(el && el.dataset.st === String(MIC.st)) return; if(!el){ el = document.createElement("div"); el.id = "micbar"; el.setAttribute("role", "status"); document.body.appendChild(el) }
 el.dataset.st = MIC.st; el.innerHTML = MIC.st === 1 ? `<i></i><b>Aufnahme läuft</b><button class="bigbtn" data-act="recStop">Fertig</button><button class="hbtn" data-act="micDiscard">Verwerfen</button>` : `<b>Schreibe mit …</b>` }
setInterval(() => { if(MIC.st || $("#micbar")) micBar() }, 400);
/* Wer während der Aufnahme schon auf den Hauptknopf klickt, meint: fertig, und dann weiter */
const micThen = fn => { if(!MIC.st || VOICE.drop) return false; MIC.after = fn; voiceStop(); return true };
async function micPut(id, text){ const after = MIC.after; MIC.after = null; if(!text) return toast("Es war nichts zu hören. Bitte noch einmal einsprechen."); const f = document.getElementById(id);
 if(!f || !micVisible()){ try { const x = await API("/api/capture", {text}); toast("Das Feld ist nicht mehr offen. Dein Text liegt in der Inbox."); FRAME.lost(x) } catch(e){ fail(e) } return }
 const was = "voicenew" in f.dataset ? "" : f.value.trim(); f.value = (/^(ktsay|gapsay)$/.test(id) && was ? was.replace(/[\s.;]+$/, "") + "; " + text : was + (f.tagName === "TEXTAREA" && "lines" in f.dataset && was ? "\n" : " ") + text).trim();      /* Satzfeld: ein zweites Diktat ist ein neuer Satz */
 f.dispatchEvent(new Event("input", {bubbles: true})); FRAME.typed = true; f.focus(); if(f.dataset.voice) FRAME.act(f.dataset.voice)(); if(f.isConnected) f.dispatchEvent(new Event("change", {bubbles: true})); if(after) after() }
/* Knöpfe des Rahmens, jede Seite nimmt sie in ihre Liste auf */
const FRAME_ACT = {
 dlgClose: () => dlgClose(), dlgWeg: () => dlgCloseNow(), nvAskKeep: () => { const d = $("#nvask"); if(d) d.remove() },
 recStop: () => { FRAME_ACT.nvAskKeep(); return voiceStop() }, recCancel: () => { voiceCancel(); dlgClose() }, micDiscard: () => { if(MIC.st === 1){ voiceCancel(); toast("Aufnahme verworfen.") } },
 micInto: id => { if(MIC.id === id && MIC.st === 1) return FRAME_ACT.recStop(); if(MIC.id === id && MIC.st === 2 && !VOICE.drop) return; if(VOICE.st) return voiceStart(); MIC.id = id; MIC.after = null; return voiceStart({id, show: micUI, done: t => micPut(id, t), inside: micInside}) }};

/* Meldung nach dem Löschen und Ändern, immer mit „Rückgängig“. r ist die Antwort des Servers und sagt, wie es zurückgeht:
   undo = Einträge im Protokoll der Aufgaben (Liste) oder der Datenbank (Nummer), log = mehrere Einträge im Protokoll der Datenbank, kern = Datensatz im Papierkorb, trash = Ordner im Papierkorb */
function undoable(r, msg, after){ r = r || {}; const back = r.undo && r.undo.length ? () => API("/api/todo/undo", {undo: r.undo}) : typeof r.undo === "number" ? () => API("/api/v3/kern/do", {op: "undo", nr: r.undo})
  : r.log && r.log.length ? () => API("/api/v3/kern/do", {op: "undo", nr: r.log})
  : r.kern ? () => API("/api/v3/kern/do", {op: "restore", typ: r.typ, id: r.id}) : r.trash ? () => API("/api/v2/undo", {id: r.trash}) : null;
 if(!back) return toast(msg); undoToast(msg, async () => { await back(); if(after) await after() }) }

/* ---------- Liste in einem Zug abarbeiten ---------- */
/* Für Listen, deren Neuladen lange dauert (Prüfung der Datenbank, Board › „Zu ordnen“). Ein Klick nimmt die Zeile sofort weg, der Schritt läuft im
   Hintergrund, einer nach dem anderen. Neu geladen wird erst, wenn eine Weile nichts mehr geklickt wurde, und die Liste bleibt dabei stehen.
   Scheitert ein Schritt, steht die Zeile wieder da. d ist die Antwort des Servers, gone merkt nur, was seit ihrem Beginn erledigt wurde.
   o: fetch() holt die Liste, take(d, first) übernimmt sie, draw() zeichnet, here() ist sie zu sehen, hold() gerade nicht neu zeichnen, after() nach jedem Schritt
   run: wartende Schritte, t: Beginn des letzten Ladens (0 = veraltet), tm: nächstes Laden */
const PTR = {t: 0};      // letzte Bewegung der Maus
function workList(o){ const W = {d: null, gone: {}, run: 0, queue: Promise.resolve(), tm: 0, t: 0, busy: 0,
  open: k => !W.gone[k] || !!W.gone[k].wait, waits: k => !!(W.gone[k] || {}).wait,
  mark: (keys, wait) => keys.forEach(k => { W.gone[k] = {t: Date.now(), wait} }),
  back: keys => { keys.forEach(k => { delete W.gone[k] }); if(o.here()) o.draw(); W.later() },
  load: async () => { if(W.busy) return; W.busy = 1; clearTimeout(W.tm); W.tm = 0; const start = W.t = Date.now(), old = W.d; if(o.start) o.start(); let d, err;
   try { d = await o.fetch() } catch(e){ err = e } W.busy = 0;
   if(err && old && W.d) fail(err);      // die Liste bleibt stehen
   else if(old && o.hold && o.hold()) return W.later();
   else { W.d = err ? {err: err.message} : d; for(const k in W.gone) if(W.gone[k].t < start) delete W.gone[k]; if(o.take) o.take(W.d, !old) }
   if(o.here()) o.draw() },
  later: () => { W.t = 0; clearTimeout(W.tm); W.tm = setTimeout(() => { W.tm = 0; if(!o.here()) return; if(W.run || W.busy || o.hold && o.hold() || Date.now() - PTR.t < 700) return W.later(); W.load() }, 2500) },
  step: (keys, run) => { const g = {t: Infinity}; keys.forEach(k => { W.gone[k] = g }); W.run++; o.draw();
   W.queue = W.queue.then(run).then(() => { g.t = Date.now() }, e => { keys.forEach(k => { if(W.gone[k] === g) delete W.gone[k] }); fail(e) }).then(() => { W.run--; if(o.here()) o.draw(); if(o.after) o.after(); W.later() }) }};
 return W }

/* ---------- Fast gleiche Namen ---------- */
/* Der Server lehnt eine neue Person ab, wenn jemand fast genauso heißt (entries.py). Die Frage steht im offenen Fenster, sonst in einem eigenen. Jede Seite
   ruft das in ihrer Funktion API auf, deshalb gilt es für jeden Weg, auf dem eine Person entsteht. again schickt die Anfrage mit der Antwort noch einmal. */
const SAME = {stop: null};
async function sameNames(L, body, again){ for(const x of L){ const who = await sameAsk(x); if(!who) throw Object.assign(new Error("Nichts gespeichert."), {quiet: true}); if(who === x.name) body = {...body, names_ok: [...(body.names_ok || []), x.name]}; else body = {...renamed(body, x.name, who), names_ok: body.names_ok, same_as: {...body.same_as, [x.name]: who}} } return again(body) }
/* The person asked for somebody known: put that name wherever the typed one stood. Texts stay as they are. */
function renamed(v, from, to, key){ if(/^(notiz|notiz_alt|text|raw|vorher|note)$/.test(key || "")) return v; if(Array.isArray(v)) return key === "neu" ? v.filter(x => x !== from) : [...new Set(v.map(x => renamed(x, from, to)))];
 if(v && typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, renamed(x, from, to, k)])); if(typeof v !== "string" || !v.includes(from)) return v; const P = v.split(/;\s*/); return P.includes(from) ? [...new Set(P.map(x => x === from ? to : x))].join("; ") : v }
function sameAsk(x){ return new Promise(done => { const inside = dlgOn(), box = $("#dlg"), locked = box.inert; const org = x.typ === "organisation", head = org ? "Gibt es diese Organisation schon?" : "Gibt es diese Person schon?"; if(!inside) dlg(`<h3>${head}</h3><div class="bb"></div>`); dlgLock(0); const bb = $("#dlg .bb"), d = document.createElement("div"); d.id = "same"; d.className = "same"; d.setAttribute("role", "group");
 d.innerHTML = `${inside ? `<h4>${head}</h4>` : ""}<p><b data-noi18n>${esc(x.name)}</b> <span>${org ? "steht noch nicht in deinen Organisationen. Vermutlich gemeint:" : "steht noch nicht in deinen Kontakten. Ähnlich heißt:"}</span></p><ul>${x.like.map((n, i) => `<li><b data-noi18n>${esc(n)}</b><button type="button" class="hbtn" data-same="${i}">${org ? "Diese Organisation nehmen" : "Diese Person nehmen"}</button></li>`).join("")}<li><span>${org ? "Nein, das ist eine andere Organisation." : "Nein, das ist jemand anderes."}</span><button type="button" class="hbtn" data-same="new">Trotzdem neu anlegen</button></li></ul><button type="button" class="hbtn" data-same="">Zurück</button>`;
 bb.insertAdjacentElement("beforebegin", d); bb.hidden = true; const end = who => { SAME.stop = null; d.remove(); bb.hidden = false; if(!inside) dlgCloseNow(); else if(who && locked) dlgLock(1); done(who) }; SAME.stop = () => { SAME.stop = null; d.remove(); bb.hidden = false; done(null) };
 d.onclick = e => { const b = e.target.closest("[data-same]"); if(b) end(b.dataset.same === "new" ? x.name : b.dataset.same === "" ? null : x.like[+b.dataset.same]) }; d.querySelector("button").focus(); d.scrollIntoView({block: "nearest"}) }) }
