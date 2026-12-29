/* Namen, Organisationen und Personen eingeben (ab 2.24.0): Vorschläge ab dem ersten Buchstaben, die Auswahl vieler Personen und das Verstehen
   gesprochener Angaben. Es gibt sie nur hier, web/cockpit.html und web/project-window.html laden diese Datei nach shared.js.
   Die Seite gibt API und ic() vor. PICK.more liefert weitere bekannte Personen, die eine Seite schon geladen hat,
   PICK.logo das Logo einer Organisation als [Nummer, Kennung, Breite durch Höhe]. */
"use strict";
const PICK = {more: () => [], orgs: () => null, made: () => {}, logo: () => null};
/* ---------- Namen vergleichen und zeigen ---------- */
const kShort = n => (n || "").replace(/\s*\(.*\)/, "");
const SEALC = {};   // feste Farben je Name, z. B. {"musterstadt": "#0e7490"}; sonst Farbe aus dem Namen
const PAL = ["#0e7490", "#3b5bdb", "#b45309", "#7c3aed", "#0f766e", "#be185d", "#4d7c0f", "#9a3412", "#1d4ed8", "#6d28d9"];
function sealColor(n){ const k = (n || "").toLowerCase(); for(const x in SEALC) if(k.includes(x)) return SEALC[x]; let h = 0; for(const ch of k) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return PAL[h % PAL.length] }
/* Zeichen einer Organisation: ihr Logo, sonst der Anfangsbuchstabe. Klein passt nur ein kompaktes Logo, ein breiter Schriftzug steht nur groß (big). */
const sealLogo = (n, big) => { const l = PICK.logo(n); return l && (big || l[2] <= 1.7) ? `<img src="/api/v3/org-logo?id=${esc(l[0])}&v=${l[1]}" alt="">` : "" };
const seal = (n, big) => n ? sealLogo(n, big) ? `<span class="seal slogo${big && PICK.logo(n)[2] > 1.7 ? " wide" : ""}" title="${esc(n)}">${sealLogo(n, big)}</span>` : `<span class="seal" style="background:${sealColor(n)}" title="${esc(n)}">${esc(kShort(n).replace(/^(Stadt|Landkreis|Kreis|Region|Gemeinde|LK)\s+/i, "").slice(0, 1).toUpperCase())}</span>` : "";
const wpCol = n => PAL[[...(n || "?")].reduce((a, ch) => (a * 31 + ch.charCodeAt(0)) >>> 0, 7) % PAL.length];
const ktIni = n => esc(n.split(/\s+/).filter(Boolean).map(w => w[0]).slice(0, 2).join("").toUpperCase());
const ORG_ART = [["kunde", "Kunde"], ["interessent", "Interessent"], ["partner", "Partner"], ["netzwerk", "Netzwerk"], ["kontakt", "Kontakt"], ["intern", "Eigene Organisation"]];
const orgArt = a => (ORG_ART.find(x => x[0] === (a || "").toLowerCase()) || [a, a || "ohne Art"])[1];
/* ł, ø und ähnliche lassen sich nicht in Buchstabe und Zeichen zerlegen: sonst stünde „Łuk“ unter U */
const KL_BU = {ß: "ss", ł: "l", ø: "o", đ: "d", ð: "d", æ: "ae", œ: "oe", ı: "i", þ: "th", ħ: "h"};
const klNorm = s => String(s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[ßłøđðæœıþħ]/g, c => KL_BU[c]);
const KL_ZUS = /^(von|van|vom|zu|zum|zur|de|der|den|dem|del|della|di|da|la|le|ten|ter)$/i, KL_TIT = /^((dr|prof)\.?|(dipl|ing|mag|med|jur|phil|rer|nat|pd|h\.c)\.(-ing\.)?)$/i;
/* Name zerlegen: „Dr. Erika von Muster“ steht als „Muster, Dr. Erika von“ unter M */
function klName(n){ const kl = (n.match(/\s*\([^)]*\)\s*$/) || [""])[0], kern = n.slice(0, n.length - kl.length).trim();
 if(kern.includes(",")){ const [a, ...b] = kern.split(","); return {nach: a.trim(), vor: b.join(",").trim(), kl} }
 const w = kern.split(/\s+/), tit = []; while(w.length > 1 && KL_TIT.test(w[0])) tit.push(w.shift());
 if(w.length < 2) return {nach: w[0] || n, vor: tit.join(" "), kl};
 const nach = w.pop(), zus = []; while(w.length > 1 && KL_ZUS.test(w[w.length - 1])) zus.unshift(w.pop());
 return {nach, vor: [...tit, ...w, ...zus].join(" "), kl, ruf: [...w, ...zus].join(" ")} }
const klOpt = (v, t, cur) => `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(t)}</option>`;
/* ---------- Einsprechen: Sätze zu Kontakten verstehen ---------- */
/* „alex punkt beispiel ät example punkt org“ wird zu alex.beispiel@example.org */
function satzMail(s){ const z = "[a-z0-9äöüß]+", v = "(?:\\s*(?:\\.|-|_|\\bpunkt\\b|\\bminus\\b|\\bbindestrich\\b|\\bunterstrich\\b)\\s*" + z + ")", m = String(s).match(new RegExp("(?<![a-z0-9äöüß])(" + z + v + "*)\\s*(?:@|(?<=\\s)(?:ät|at|klammeraffe)(?=\\s))\\s*(" + z + v + "+)", "i")); if(!m) return null;
 const r = x => x.toLowerCase().replace(/\s*\bpunkt\b\s*/g, ".").replace(/\s*\b(minus|bindestrich)\b\s*/g, "-").replace(/\s*\bunterstrich\b\s*/g, "_").replace(/\s+/g, "").replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss"); return {mail: r(m[1]) + "@" + r(m[2]), von: m.index, bis: m.index + m[0].length} }
const wortAb = (a, b) => { if(a === b) return 0; const m = a.length, n = b.length; if(Math.abs(m - n) > 3) return 9; let p = [...Array(n + 1).keys()]; for(let i = 1; i <= m; i++){ const c = [i]; for(let j = 1; j <= n; j++) c.push(Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] !== b[j - 1]))); p = c } return p[n] };
const wortGl = (a, b) => wortAb(a, b) <= (b.length >= 7 ? 2 : b.length >= 5 ? 1 : 0);
function satzOrg(s, orgs){ const n = klNorm(s).trim(); if(!n) return ""; const L = orgs || PICK.orgs() || (SUG.d || {}).orgs || [], nm = o => [o.name, o.kurz, ...(Array.isArray(o.alias) ? o.alias : String(o.alias || "").split(";"))].map(x => klNorm(x).trim()).filter(Boolean);
 return (L.find(o => nm(o).includes(n)) || (x => x.length === 1 ? x[0] : null)(L.filter(o => nm(o).some(y => (" " + y + " ").includes(" " + n + " ")))) || L.find(o => nm(o).some(y => y.length > 6 && wortAb(y, n) <= 2)) || {name: s.trim()}).name }
/* Funktion, Organisation und E-Mail aus einem Satz. orgs: bekannte Organisationen, damit die Schreibweise stimmt. */
function satzAngaben(text, orgs){ let s = " " + String(text || "").replace(/\s+/g, " ").trim() + " ", d = {}; const m = satzMail(s); if(m){ d.email = m.mail; s = s.slice(0, m.von) + " " + s.slice(m.bis) }
 s = s.replace(/[,;]?\s*(?:und\s+)?(?:(?:die|seine|ihre|mit der)\s+)?(?:e-?\s?mail(?:-?\s?adresse)?|mailadresse|mail|adresse)\s*(?:ist|lautet|:)?\s*(?=$|[,.;]|\s$)/gi, " ").replace(/[\s,.;!]+$/, "").trim();
 const org = x => { const y = x.replace(/^(?:dem|den|der|die|das)\s+/i, "").replace(/\s+(?:tätig|beschäftigt|angestellt)$/i, "").replace(/[\s,.;]+$/, ""); if(y) d.organisation = satzOrg(y, orgs) };
 s = s.replace(/^(?:und\s+)?(?:(?:er|sie)\s+)?(?:ist|war|arbeitet(?=\s+als\b))\s+/i, "").replace(/^(?:jetzt|nun|dort)\s+/i, "").replace(/^(?:als|die|der)\s+/i, "");
 let g = s.match(/^(?:gehört\s+zu(?:r|m)?|arbeitet\s+(?:bei|beim|für)|bei(?:m)?|für|zu(?:r|m)?)\s+(?:(?:der|dem|den|die)\s+)?(.+)$/i); if(g){ const als = g[1].match(/^(.+?)\s+als\s+(.+)$/i); org(als ? als[1] : g[1]); if(als) d.funktion = als[2] }
 else { g = s.match(/^(.*?)[,\s]+(?:bei|beim|von der|vom)\s+(?!.*\s(?:bei|beim)\s)(.+)$/i); if(g){ d.funktion = g[1]; org(g[2]) } else if(s) d.funktion = s }
 if(d.funktion){ d.funktion = d.funktion.replace(/^(?:funktion|rolle)\s*(?:ist|:)?\s*/i, "").replace(/[\s,.;]+$/, "").trim(); d.funktion = d.funktion ? d.funktion[0].toUpperCase() + d.funktion.slice(1) : ""; if(d.funktion.length < 2) delete d.funktion } return d }
/* Wer ist gemeint? Nachname muss passen (kleine Hörfehler sind erlaubt), der Vorname entscheidet bei mehreren. */
function satzWer(satz, L){ satz = String(satz).replace(/\S+@\S+/g, x => " ".repeat(x.length));      /* ein Name in einer E-Mail-Adresse nennt niemanden */
 const W = [...satz.matchAll(/[\p{L}\p{N}]+/gu)].map(m => ({w: klNorm(m[0]), von: m.index, bis: m.index + m[0].length})); let best = [], hoch = 0;
 L.forEach(r => { const T = klNorm(r.name).replace(/\b(dr|prof|ing|dipl|med)\b\.?/g, " ").split(/[^a-z0-9]+/).filter(x => x.length > 1); if(!T.length) return; let z = 0, bis = 0, von = 1e9, naht = false; T.forEach((t, i) => { const h = W.find(x => x.w === t) || W.find(x => t.length > 3 && wortGl(x.w, t)); if(h){ z += h.w === t ? 1 : .8; bis = Math.max(bis, h.bis); von = Math.min(von, h.von); if(i === T.length - 1) naht = true } });
  if(!naht || (r.org && !T.filter(t => !VS_STOP.has(t) && t.length > 3).some(t => W.some(x => x.w === t || wortGl(x.w, t))))) return; const p = z / T.length + z / 10; if(p > hoch + .001){ hoch = p; best = [{r, von, bis, z, n: T.length}] } else if(Math.abs(p - hoch) <= .001) best.push({r, von, bis, z, n: T.length}) }); return best }
const VS_STOP = new Set("stadt landkreis kreis gemeinde samtgemeinde region verband verein gmbh mbh und der die das für von zur zum mit landeshauptstadt hansestadt".split(" "));
const VS_LAND = ["Baden-Württemberg", "Bayern", "Berlin", "Brandenburg", "Bremen", "Hamburg", "Hessen", "Mecklenburg-Vorpommern", "Niedersachsen", "Nordrhein-Westfalen", "Rheinland-Pfalz", "Saarland", "Sachsen", "Sachsen-Anhalt", "Schleswig-Holstein", "Thüringen", "Bundesweit", "Ausland"];
/* ---------- Vorschläge ab dem ersten Buchstaben: jedes Feld mit data-sug="person" oder "organisation" ---------- */
const SUG = {el: null, i: -1, L: [], t: 0, d: null, p: null};
function sugLoad(){ if(SUG.d && Date.now() - SUG.t < 5000) return Promise.resolve(SUG.d); return SUG.p = SUG.p || API("/api/v3/kontakte", {}).then(r => { SUG.d = r; SUG.t = Date.now(); return r }).finally(() => { SUG.p = null }) }
const sugTeil = el => el.value.trim();
function sugFind(typ, q, max){ const D = SUG.d || {}, n = klNorm(q), W = n.split(/\s+/).filter(Boolean); if(!W.length) return [];
 const L = typ === "person" ? D.people || [] : D.orgs || [], wa = (s, z) => (" " + klNorm(s).replace(/[-.,(/]/g, " ")).includes(" " + z);
 return L.map(x => { const al = [x.name, x.kurz, ...(x.alias || [])].filter(Boolean); let r = 9;
   if(klNorm(x.name).startsWith(n)) r = 0; else if(typ === "person" && klNorm(klName(x.name).nach).startsWith(n)) r = 1; else if(W.every(z => wa(x.name, z))) r = 2; else if(W.every(z => al.some(s => wa(s, z)))) r = 3; else if(n.length > 1 && W.every(z => al.some(s => klNorm(s).includes(z)))) r = 4;
   return {x, r} }).filter(z => z.r < 9).sort((a, b) => a.r - b.r || (b.x.letzter || "").localeCompare(a.x.letzter || "") || a.x.name.localeCompare(b.x.name, "de")).slice(0, max || 8).map(z => z.x) }
const sugOrgs = p => (p.orgs || []).map(o => kShort(o.name) + (o.funktion ? " (" + o.funktion + ")" : "")).join(", ");
function sugZu(){ const p = $("#sug"); if(p) p.remove(); if(SUG.el) SUG.el.removeAttribute("aria-expanded"); SUG.el = null; SUG.i = -1 }
function sugAuf(el){ if(el.dataset.pw) return pwAuf(el); const typ = el.dataset.sug, q = sugTeil(el); if(!q && el.dataset.all){ const L = (SUG.d || {})[typ === "person" ? "people" : "orgs"] || []; return L.length ? sugZeige(el, [...L].sort((a, b) => (b.art === el.dataset.art) - (a.art === el.dataset.art) || a.name.localeCompare(b.name, "de")).slice(0, 300), false, typ, "") : sugZu() } if(!q){ sugZu(); return } const L = sugFind(typ, q), ganz = L.some(x => klNorm(x.name) === klNorm(q)), neu = !ganz && q.length > 1;
 if((!L.length && !neu) || (ganz && L.length === 1 && el.value === L[0].name)){ sugZu(); return }
 sugZeige(el, L, neu, typ, q) }
function sugZeige(el, L, neu, typ, q, leise, sub){ const da = SUG.el === el; SUG.el = el; SUG.L = L; if(SUG.i >= L.length + (neu ? 1 : 0)) SUG.i = -1; let p = $("#sug"); const y = p && da ? p.scrollTop : 0;
 if(!p){ p = document.createElement("div"); p.id = "sug"; p.setAttribute("role", "listbox"); document.body.appendChild(p); p.addEventListener("mousedown", e => { e.preventDefault(); const b = e.target.closest("button"); if(b) sugNimm(+b.dataset.i) }) }
 p.classList.toggle("gross", !!el.dataset.pw);
 p.innerHTML = L.map((x, i) => `<button type="button" role="option" data-i="${i}" class="${i === SUG.i ? "on" : ""}">${typ === "person" ? `<span class="kav" style="background:${wpCol(x.name)}">${ktIni(x.name)}</span>` : seal(x.name)}<span><b>${sugMark(x.name, q)}</b><small>${esc((sub && sub(x) ? sub(x) + " · " : "") + (typ === "person" ? sugOrgs(x) || x.funktion || "ohne Organisation" : [orgArt(x.art), x.ort || x.region].filter(Boolean).join(" · ")))}</small></span></button>`).join("")
  + (neu ? `<button type="button" role="option" data-i="${L.length}" class="neu${SUG.i === L.length ? " on" : ""}">${ic("plus")}<span><b>„${esc(q)}“ neu anlegen</b><small>${typ === "person" ? "als neue Person" : "als neue Organisation"}</small></span></button>` : "") + (leise ? `<div class="leise">${leise}</div>` : "");
 p.scrollTop = y; sugLage(); el.setAttribute("aria-expanded", "true") }
/* Liste an das Feld legen, auch wenn das Feld gerade gewandert ist */
function sugLage(){ const el = SUG.el, p = $("#sug"); if(!el || !p) return; const r = el.getBoundingClientRect(), h = p.offsetHeight, u = innerHeight - r.bottom; p.style.width = Math.max(r.width, 280) + "px"; p.style.left = Math.min(r.left, innerWidth - Math.max(r.width, 280) - 8) + "px"; p.style.top = (u < h + 8 && r.top > h + 8 ? r.top - h - 4 : r.bottom + 4) + "px" }
const sugMark = (n, q) => { const i = klNorm(n).length === n.length ? klNorm(n).indexOf(klNorm(q)) : -1; return i < 0 ? esc(n) : esc(n.slice(0, i)) + "<mark>" + esc(n.slice(i, i + q.length)) + "</mark>" + esc(n.slice(i + q.length)) };
async function sugNimm(i){ const el = SUG.el, x = SUG.L[i], q = el && sugTeil(el); if(!el) return; if(el.dataset.pw) return pwNimm(el, x ? x.name : q); const typ = el.dataset.sug; sugZu(); let n = x ? x.name : q;
 if(!x && typ === "organisation"){ try { const r = await API("/api/v3/org/save", {name: q, create: true, art: el.dataset.art || "kontakt"}); n = r.kunde || q; SUG.t = 0; el.dataset.made = n; PICK.made(); toast(r.created === false ? n + " gibt es schon und ist eingetragen." : n + " als Organisation angelegt. Beziehung und Ort kannst du dort später ergänzen.") } catch(e){ return fail(e) } }
 el.value = n;
 el.focus(); el.dispatchEvent(new CustomEvent("sugpick", {bubbles: true, detail: x || null})) }
const sugIst = e => e.target && e.target.dataset && e.target.dataset.sug;
document.addEventListener("click", e => { const el = e.target; if(sugIst(e) && el.dataset.all && !el.value && SUG.el !== el) sugLoad().then(() => { if(document.activeElement === el) sugAuf(el) }).catch(() => {}) });
document.addEventListener("focusin", e => { if(sugIst(e)) sugLoad().catch(() => {}); else if(SUG.el && e.target !== SUG.el) sugZu() });
document.addEventListener("input", e => { if(!sugIst(e)) return; const el = e.target; SUG.i = -1; if(SUG.d) sugAuf(el); sugLoad().then(() => { if(document.activeElement === el) sugAuf(el) }).catch(() => {}) });
document.addEventListener("focusout", e => { if(sugIst(e)) setTimeout(() => { if(SUG.el === e.target && document.activeElement !== e.target) sugZu() }, 120) });
/* Rollt die Seite, geht die Liste zu. Ein Textfeld meldet aber auch „scroll“, sobald sein Text länger ist als das Feld: das zählt nicht,
   sonst ginge die Liste bei jedem Buchstaben auf und wieder zu. */
document.addEventListener("scroll", e => { const el = SUG.el; if(!el || e.target.id === "sug" || e.target === el) return; if(!el.dataset.pw) return sugZu(); const r = el.getBoundingClientRect(); if(r.bottom < 0 || r.top > innerHeight) sugZu(); else sugLage() }, true);
document.addEventListener("keydown", e => { if(!SUG.el || e.target !== SUG.el) return; const n = $$("#sug button").length;
 if(e.key === "ArrowDown" || e.key === "ArrowUp"){ e.preventDefault(); e.stopPropagation(); SUG.i = (SUG.i + (e.key === "ArrowDown" ? 1 : -1) + n + (SUG.i < 0 && e.key === "ArrowUp" ? 1 : 0)) % n; $$("#sug button").forEach((b, i) => b.classList.toggle("on", i === SUG.i)) }
 else if(e.key === "Enter"){ if(SUG.i >= 0 || SUG.L.length){ e.preventDefault(); e.stopImmediatePropagation(); sugNimm(Math.max(0, SUG.i)) } else sugZu() }
 else if(e.key === "Escape"){ e.preventDefault(); e.stopImmediatePropagation(); sugZu() } else if(e.key === "Tab") sugZu() }, true);
/* ---------- Personenauswahl: beliebig viele Personen als Chips ----------
   Der Wert („Name; Name“) steht in einem versteckten Feld mit der übergebenen id, damit Masken ihn lesen wie jedes andere Feld.
   Aussuchen aus der Liste, tippen, eine Namensliste einfügen oder einsprechen. Unbekannte Namen sind als „neu“ markiert und
   werden erst beim Speichern angelegt. PW[id] = Vorschläge [{name, grund}]. */
const PW = {}, pwBox = e => e.closest(".pw"), pwFeld = b => b.querySelector("input[type=hidden]"), pwTeile = s => String(s || "").split(";").map(x => x.trim()).filter(Boolean), pwNamen = b => pwTeile(pwFeld(b).value);
const pwLeute = () => (SUG.d || {}).people || [];
const pwBekannt = n => { const x = klNorm(n), L = [...pwLeute(), ...PICK.more()]; return L.find(p => klNorm(p.name) === x) || L.find(p => (p.alias || []).some(a => klNorm(a) === x)) };
const pwChips = L => L.map((n, i) => { const neu = pwLeute().length && !pwBekannt(n); return `<span class="pwp${neu ? " neu" : ""}" title="${esc(n)}"><span class="kav" style="background:${wpCol(n)}">${ktIni(n)}</span><span>${esc(n)}</span>${neu ? "<em>neu</em>" : ""}<button type="button" data-act="pwWeg" data-arg="${i}" title="Aus der Auswahl nehmen. Der Kontakt bleibt." aria-label="${esc(n)} aus der Auswahl nehmen">✕</button></span>` }).join("");
const pwZahl = L => L.length ? (L.length === 1 ? "1 Person" : L.length + " Personen") : "";
function pwVor(id, L){ const da = new Set(L.map(klNorm)), K = (PW[id] || []).filter(k => !da.has(klNorm(k.name))); if(!K.length) return ""; const n = 8;
 return `Vorschläge: ${K.slice(0, n).map(k => `<button type="button" data-act="pwDazu" data-arg="${esc(k.name)}" title="Hinzufügen">+ <span data-noi18n>${esc(k.name)}</span>${k.grund ? ` <small>${esc(k.grund)}</small>` : ""}</button>`).join("")}${K.length > 1 ? `<button type="button" class="alle" data-act="pwAlle" title="${esc(K.map(k => k.name).join(", "))}">Alle ${K.length} hinzufügen</button>` : ""}` }
function pwHTML(id, wert, kand, at){ const L = pwTeile(wert); if(kand) PW[id] = kand; else delete PW[id];
 return `<div class="pw"><input type="hidden" id="${id}" value="${esc(L.join("; "))}" data-alt="${esc(L.join("; "))}" ${at || ""}><div class="pwc">${pwChips(L)}</div><div class="pwr">${micBtn(id + "-t")}<input type="text" class="pwi" id="${id}-t" data-sug="person" data-pw="1" autocomplete="off" role="combobox" aria-label="Person hinzufügen" placeholder="Person hinzufügen"><span class="pwn">${pwZahl(L)}</span></div><div class="pwm" aria-live="polite"></div><div class="pwv">${pwVor(id, L)}</div></div>` }
/* Neue Auswahl zeigen. Das Eingabefeld bleibt dabei dasselbe, damit Schreibmarke und Liste stehen bleiben. */
function pwSetzen(b, L, still){ const f = pwFeld(b), D = []; L.forEach(n => { n = n.replace(/[\\/:*?"<>|#^\[\];\r\n]/g, "").replace(/\s+/g, " ").trim(); const p = pwBekannt(n); if(p) n = p.name; if(n && !D.some(x => klNorm(x) === klNorm(n))) D.push(n) });
 f.value = D.join("; "); const c = b.querySelector(".pwc"), mehr = D.length > c.children.length; c.innerHTML = pwChips(D); if(mehr) c.scrollTop = c.scrollHeight; b.querySelector(".pwn").textContent = pwZahl(D); b.querySelector(".pwv").innerHTML = pwVor(f.id, D);
 if(!still){ if(b.closest("#dlg")) FRAME.typed = true; f.dispatchEvent(new CustomEvent("sugpick", {bubbles: true})) } if(SUG.el && pwBox(SUG.el) === b) sugLage() }
const pwSaetze = T => T.map(x => `<span>${esc(x)}</span>`).join(" "), pwSag = (b, T, warn) => { const m = b.querySelector(".pwm"); m.innerHTML = pwSaetze(T || []); m.classList.toggle("warn", !!warn) };
function pwAuf(el){ const b = pwBox(el), q = sugTeil(el), da = new Set(pwNamen(b).map(klNorm)), K = PW[pwFeld(b).id] || [], gr = new Map(K.map(k => [k.name, k.grund])), frei = p => !da.has(klNorm(p.name));
 let L = q ? sugFind("person", q, 60).filter(frei) : [...K.map(k => pwBekannt(k.name)).filter(Boolean), ...pwLeute().filter(p => !gr.has(p.name) && p.status !== "ehemalig").sort((x, y) => x.name.localeCompare(y.name, "de"))].filter(frei).slice(0, 300);
 const gibt = q && pwBekannt(q), neu = q && !gibt && q.split(/\s+/).length > 1; if(!q && !L.length) return sugZu();
 sugZeige(el, L, neu, "person", q, !L.length && !neu ? (gibt ? "Schon ausgewählt." : "Niemand gefunden. Für eine neue Person Vor- und Nachnamen eintippen.") : "", x => gr.get(x.name)) }
function pwNimm(el, n){ if(/[,;]/.test(n)) return pwText(el, n); const b = pwBox(el), leer = !el.value.trim(); el.value = ""; pwSag(b); SUG.i = -1; pwSetzen(b, [...pwNamen(b), n]); el.focus(); if(leer) pwAuf(el); else sugZu() }
/* Namen in einem Text finden, getippt, eingefügt oder gesprochen: „Alex Beispiel, Kim Muster und Dr. Eva Probe“. Kleine Hörfehler sind
   nur bei Gesprochenem erlaubt (hoer) und werden genannt: Getippt sind Maier und Meier zwei Menschen. Ein Nachname allein genügt, wenn er eindeutig ist. Ergebnis: {da: [Namen], neu: [unbekannte volle Namen], offen: [nicht zugeordnet]} */
const PW_STOP = new Set("und sowie auch noch dazu hinzu bitte herr herrn frau dr prof ing dipl med der die das den dem mit von vom zu zum zur fuge fuege nimm trage trag ordne setze hinzufugen aufnehmen zuordnen beteiligt beteiligte beteiligten sind ist ein eine als person personen projekt im in auf an fur alle ausserdem kollege kollegen kollegin kolleginnen dann speichern ubernehmen".split(" "));
const pwWorte = s => [...String(s).matchAll(/[\p{L}\p{N}]+(?:['’][\p{L}]+)*/gu)].map(m => ({w: klNorm(m[0]), t: m[0], von: m.index, bis: m.index + m[0].length}));
function pwLesen(text, P, hoer){ const out = {da: [], neu: [], offen: [], gehoert: {}}, gl = (a, b) => hoer && wortGl(a, b), roh = String(text || "").replace(/<[^>]*>|\([^)]*\)|\S+@\S+/g, " "), liste = /[;\n\t]/.test(roh) || /</.test(String(text));
 const K = P.flatMap(p => [p.name, ...(p.alias || [])].map(a => ({p, W: pwWorte(a).map(x => x.w).filter(x => !/^(dr|prof|ing|dipl|med)$/.test(x))}))).filter(k => k.W.length > 1), rein = (L, n) => { if(!L.some(x => klNorm(x) === klNorm(n))) L.push(n) };
 for(let teil of roh.split(liste ? /[;\n\t]+/ : /[,;]+|\s+(?:und|sowie)\s+/i)){ const m = liste && teil.trim().match(/^([\p{L}'’ -]+),\s*([\p{L}.'’ -]+)$/u); if(m && m[1].trim().split(/\s+/).length < 3 && !pwBekannt(m[1].trim())) teil = m[2].trim() + " " + m[1].trim();      // „Nachname, Vorname“ aus dem Mailprogramm
  const W = pwWorte(teil); let rest = [], i = 0; const ab = () => { const R = rest; rest = []; if(!R.length) return; const n = R.map((x, j) => (j && teil.slice(R[j - 1].bis, x.von).trim() === "-" ? "-" : j ? " " : "") + x.t).join("");
    if(R.length === 1){ const N = [...new Set(K.filter(k => k.W[k.W.length - 1] === R[0].w).map(k => k.p.name))], M = N.length ? N : [...new Set(K.filter(k => gl(R[0].w, k.W[k.W.length - 1])).map(k => k.p.name))]; if(M.length === 1){ if(!N.length) out.gehoert[M[0]] = n; return rein(out.da, M[0]) } return rein(out.offen, M.length ? n + " (mehrere: " + M.slice(0, 3).join(", ") + ")" : n) }
    if(R.length < 5 && R.every(x => /^\p{Lu}|^(von|van|de|zu|der)$/u.test(x.t))) rein(out.neu, n); else rein(out.offen, n) };
  while(i < W.length){ let best = null; for(const k of K){ if(i + k.W.length > W.length) continue; let d = 0; if(!k.W.every((w, j) => { const x = W[i + j].w; if(x === w) return true; if(!gl(x, w)) return false; d += wortAb(x, w); return true })) continue; const z = k.W.length * 10 - d; if(!best || z > best.z) best = {z, d, n: [k.p.name], len: k.W.length}; else if(z === best.z && !best.n.includes(k.p.name)) best.n.push(k.p.name) }
   if(best){ ab(); if(best.n.length === 1){ rein(out.da, best.n[0]); if(best.d) out.gehoert[best.n[0]] = teil.slice(W[i].von, W[i + best.len - 1].bis) } else rein(out.offen, W.slice(i, i + best.len).map(x => x.t).join(" ") + " (mehrere: " + best.n.slice(0, 3).join(", ") + ")"); i += best.len }
   else { if(PW_STOP.has(W[i].w) && !(rest.length && /^(von|van|de|zu|der)$/.test(W[i].w))) ab(); else rest.push(W[i]); i++ } } ab() }
 return out }
const pwWegWort = /\b(entfernen|entferne|streichen|streiche|raus|heraus|loschen|weg|nicht mehr)\b/;
/* Text auf die Auswahl anwenden. Gibt in T die Sätze zurück, die sagen, was verstanden wurde. */
function pwSatz(namen, text, P, hoer){ const r = pwLesen(String(text).replace(/\b(entfernen?|streichen?|heraus|raus|löschen|weg|nicht mehr|gehört|gehören)\b/gi, " "), P, hoer), mit = n => n + (r.gehoert[n] ? " (gehört: „" + r.gehoert[n] + "“)" : ""), aus = pwWegWort.test(klNorm(text)), hat = n => namen.some(x => klNorm(x) === klNorm(n)), S_ = []; let L = namen.slice();
 if(aus){ const W = r.da.filter(hat); L = L.filter(x => !W.some(n => klNorm(n) === klNorm(x))); S_.push(W.length ? "Herausgenommen: " + W.map(mit).join(", ") : "Niemand davon ist ausgewählt"); return {L, T: S_.map(x => x + "."), ok: W.length, warn: !W.length, offen: r.offen} }
 const D = r.da.filter(n => !hat(n)), N = r.neu.filter(n => !hat(n)), schon = r.da.length + r.neu.length - D.length - N.length; L.push(...D, ...N);
 if(D.length) S_.push("Dazugekommen: " + D.map(mit).join(", ")); if(N.length) S_.push("Neu, wird beim Speichern angelegt: " + N.join(", ")); if(schon) S_.push(schon === 1 ? "1 Person war schon dabei" : schon + " Personen waren schon dabei"); if(r.offen.length) S_.push("Nicht zugeordnet: " + r.offen.join(", ")); if(!S_.length) S_.push("Keinen Namen erkannt");
 return {L, T: S_.map(x => x + "."), ok: D.length + N.length, warn: !!(N.length || r.offen.length || !(D.length + schon)), offen: r.offen} }
async function pwText(el, text, hoer){ el.value = ""; sugZu(); const b = pwBox(el); try { await sugLoad() } catch(e){ el.value = text; fail(e); return null } if(!b.isConnected) return null; const r = pwSatz(pwNamen(b), text, pwLeute(), hoer); pwSetzen(b, r.L); pwSag(b, r.T, r.warn); return r }
/* Getippten Namen übernehmen: ein voller Name gilt genau so, wie er dasteht */
const pwTipp = el => { const t = el.value.trim(), n = t.split(/\s+/).length; if(!/[,;]|\sund\s/.test(t) && (pwBekannt(t) || n > 1 && n < 4)){ pwNimm(el, t); sugZu(); return {offen: []} } return pwText(el, t) };
/* Vor dem Speichern: Steht noch ein Name im Eingabefeld, gehört er dazu. Ist er nicht eindeutig, wird nichts gespeichert. */
async function pwFertig(root){ for(const el of root.querySelectorAll(".pwi")){ const alt = el.value.trim(); if(!alt) continue; const r = await pwTipp(el); if(!r || r.offen.length){ if(r) el.value = r.offen.join("; ").replace(/ \(mehrere:[^)]*\)/g, ""); pwSag(pwBox(el), ["„" + (r ? r.offen.join(", ") : alt) + "“ ist nicht eindeutig. Es ist noch nichts gespeichert."], true); el.focus(); return false } } return true }
/* Namen, die beim Speichern als Person angelegt werden */
const pwNeue = L => L.filter(n => !pwBekannt(n));
document.addEventListener("click", e => { const el = e.target; if(el && el.dataset && el.dataset.pw && SUG.el !== el) sugLoad().then(() => { if(document.activeElement === el) pwAuf(el) }).catch(() => {}) });
document.addEventListener("paste", e => { const el = e.target; if(!el || !el.dataset || !el.dataset.pw) return; const t = (e.clipboardData || {getData: () => ""}).getData("text"); if(!/[;,\n\t]/.test(t.trim())) return; e.preventDefault(); pwText(el, el.value + " " + t) });
document.addEventListener("input", e => { const el = e.target; if(!el || !el.dataset || !el.dataset.pw) return; if(!e.isTrusted && MIC.id === el.id && !MIC.st){ e.stopImmediatePropagation(); return pwText(el, el.value, true) } if(/;\s*$/.test(el.value)){ e.stopImmediatePropagation(); pwText(el, el.value) } }, true);
document.addEventListener("keydown", e => { const el = e.target; if(!el || !el.dataset || !el.dataset.pw || SUG.el === el && (e.key !== "Enter" || SUG.i >= 0 || SUG.L.length || $("#sug .neu"))) return;
 if(e.key === "Enter"){ if(el.value.trim()){ e.preventDefault(); e.stopImmediatePropagation(); pwTipp(el) } else if(el.closest(".gapr")){ e.preventDefault(); ACT.gapSave("", el) } }
 else if(e.key === "ArrowDown"){ e.preventDefault(); sugLoad().then(() => pwAuf(el)).catch(() => {}) }
 else if(e.key === "Backspace" && !el.value){ const b = pwBox(el), L = pwNamen(b); if(L.length){ e.preventDefault(); pwSetzen(b, L.slice(0, -1)) } } }, true);
const PWACT = {
 pwWeg: (a, el) => { const b = pwBox(el), L = pwNamen(b); L.splice(+a, 1); pwSag(b); pwSetzen(b, L) },
 pwDazu: (a, el) => { const b = pwBox(el); pwSag(b); pwSetzen(b, [...pwNamen(b), a]) },
 pwAlle: (a, el) => { const b = pwBox(el); pwSag(b); pwSetzen(b, [...pwNamen(b), ...(PW[pwFeld(b).id] || []).map(k => k.name)]) } };
