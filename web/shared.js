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
const fail = e => toast(e.message || String(e), "err");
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
function dlgCloseNow(){ const then = FRAME.then; FRAME.then = null; dlgLock(0); $("#ovl").classList.remove("on"); $("#dlg").classList.remove("nvw", "wide"); FRAME.typed = false; voiceLeave(); FRAME.closed(); if(then) then() }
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
