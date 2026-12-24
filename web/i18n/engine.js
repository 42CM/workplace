/* Workplace: Übersetzung der Oberfläche zur Laufzeit.
   Die Oberfläche ist auf Deutsch geschrieben. Ist eine andere Sprache gewählt, ersetzt dieser Baustein
   sichtbare Texte (Textknoten, placeholder, title, aria-label) anhand des Wörterbuchs I18N[LANG]:
   - full: ganzer Text eines Knotens, exakt
   - Zahlen im Text werden zum Vergleich durch # ersetzt und danach wieder eingesetzt („3 offen“ → „3 open“)
   - rx:   Muster mit Gruppen für Texte mit Namen oder Daten
   - part: Wortgruppen, die in längeren Texten vorkommen (nur ab zwei Wörtern oder mit Satzzeichen)
   Inhalte aus dem Vault (Notizen, Namen, Titel) bleiben unverändert, weil sie nicht im Wörterbuch stehen.
   Elemente mit data-noi18n (und alles darin) werden nie übersetzt. */
(function(){
  const L = window.LANG || "de";
  const D = (window.I18N || {})[L];
  window.t = s => s;                       // Hilfsfunktion für Code, der Texte direkt braucht
  if(L === "de" || !D) return;
  const full = new Map(Object.entries(D.full || {}));
  const num = new Map();
  for(const [k, v] of full) if(/\d/.test(k)) num.set(k.replace(/\d+(?:[.,]\d+)?/g, "#"), v.replace(/\d+(?:[.,]\d+)?/g, "#"));
  for(const [k, v] of Object.entries(D.num || {})) num.set(k, v);
  const rx = (D.rx || []).map(([p, r]) => [new RegExp("^" + p + "$"), r]);
  const parts = Object.keys(D.part || {}).sort((a, b) => b.length - a.length);
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  // Wortgrenzen nur dort prüfen, wo der Schlüssel mit einem Buchstaben beginnt bzw. endet
  const wrap = k => (/^\p{L}/u.test(k) ? "(?<!\\p{L})" : "") + esc(k) + (/\p{L}$/u.test(k) ? "(?!\\p{L})" : "");
  const partRx = parts.length ? new RegExp("(" + parts.map(wrap).join("|") + ")", "gu") : null;
  const DE_REST = /(?<!\p{L})(der|die|das|den|dem|des|und|oder|nicht|kein|keine|keinen|mit|ist|sind|seit|noch|für|bei|auf|zu|zum|zur|von|vom|im|ins|am|beim|wird|werden|wurde|hat|haben|ein|eine|einen|einem|einer|dein|deine|deinen|dich|dir|du|sie|es|wenn|dann|aus|nach|über|unter|vor|hier|schon|nur|auch|alle|Tagen|Wochen|Monaten|Tage|Woche|z\. B\.)(?!\p{L})/u;
  const cache = new Map();
  function tr(raw){
    if(!raw) return raw;
    const m = raw.match(/^(\s*)([\s\S]*?)(\s*)$/), s = m[2].replace(/\s+/g, " ");
    if(L === "en" && /^\d+,\d+( ?(s|%|h|GB|MB))?$/.test(s)) return m[1] + s.replace(",", ".") + m[3];   // Dezimalkomma
    if(!s || !/\p{L}/u.test(s)) return raw;
    if(cache.has(s)) { const c = cache.get(s); return c === null ? raw : m[1] + c + m[3] }
    let out = full.get(s);
    if(out === undefined && /\d/.test(s)){
      const nums = s.match(/\d+(?:[.,]\d+)?/g), key = s.replace(/\d+(?:[.,]\d+)?/g, "#"), v = num.get(key);
      if(v !== undefined){ let i = 0; out = v.replace(/#/g, () => nums[i] !== undefined ? (L === "en" ? nums[i++].replace(/^(\d+),(\d+)$/, "$1.$2") : nums[i++]) : "#") }
    }
    if(out === undefined) for(const [r, rep] of rx){ if(r.test(s)){ out = s.replace(r, rep); out = out.replace(/\{\{(.+?)\}\}/g, (_, x) => tr(x)); break } }
    if(out === undefined && s.includes(" · ")){       // zusammengesetzte Zeilen: jeder Teil für sich, Namen bleiben stehen
      const o = s.split(" · ").map(x => tr(x)).join(" · "); if(o !== s) out = o;
    }
    if(out === undefined && partRx && s.length < 400){
      let hit = false;
      const o = s.replace(partRx, p => { hit = true; return D.part[p] });
      // Halb übersetzte Sätze („4 Zusagen sind past due“) wirken kaputt: bleibt außerhalb von Anführungszeichen
      // noch deutsches Satzgerüst stehen, gilt der Text als nicht übersetzt
      if(hit && !DE_REST.test(o.replace(/[„“”"«»][^„“”"«»]*[„“”"«»]/g, " "))) out = o;
    }
    cache.set(s, out === undefined ? null : out);
    if(cache.size > 20000) cache.clear();
    return out === undefined ? raw : m[1] + out + m[3];
  }
  window.t = tr;
  // Datum in der Schreibweise der Sprache: „24.12.“ → „24 Dec“. Nur in Texten der Oberfläche (übersetzt oder reine Zahlenangabe), nie in Sätzen aus Notizen.
  const MONTHS = L === "en" ? ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] : null;
  const DATE_RX = /(?<![\d.])(\d{2})\.(\d{2})\.(\d{4})?(?!\d)/g, DATE_ONLY_RX = /^(\s*)(\d{1,2})\.(\d{1,2})\.(\s*)$/;
  function localDate(o, changed){
    if(!MONTHS || (!changed && /\p{L}{3}/u.test(o))) return o;
    const f = (m, d, k, j) => +d && +d < 32 && MONTHS[k - 1] ? +d + " " + MONTHS[k - 1] + (j ? " " + j : "") : m;
    return DATE_ONLY_RX.test(o) ? o.replace(DATE_ONLY_RX, (m, a, d, k, z) => a + f(m, d, k) + z) : o.replace(DATE_RX, f);
  }
  const translate = v => { const o = tr(v); return localDate(o, o !== v) };
  const SKIP = new Set(["SCRIPT", "STYLE", "TEXTAREA", "CODE", "PRE", "NOSCRIPT"]);
  const ATTR = ["placeholder", "title", "aria-label", "data-tip"];
  const skip = el => !el || SKIP.has(el.nodeName) || (el.closest && !!el.closest("script,style,textarea,code,pre,noscript,[data-noi18n],[contenteditable=true]"));
  function doText(n){
    const p = n.parentElement; if(skip(p)) return;
    const v = n.nodeValue; if(n.__tr === v) return;
    const o = translate(v);
    if(o !== v && p.nodeName === "OPTION" && !p.hasAttribute("value")) p.setAttribute("value", p.value);   // ohne value gilt der Text als Wert: der gespeicherte Wert bleibt deutsch
    if(o !== v){ n.nodeValue = o } n.__tr = n.nodeValue;
  }
  const HARD = new Set(["SCRIPT", "STYLE", "NOSCRIPT"]);
  function doEl(el){                       // Attribute auch bei Textfeldern (placeholder), Inhalt nie
    if(!el || HARD.has(el.nodeName) || (el.closest && (el.closest("[data-noi18n]") || el.closest("[contenteditable=true]")))) return;
    for(const a of ATTR){ const v = el.getAttribute && el.getAttribute(a); if(v && el["__tr_" + a] !== v){ const o = translate(v); if(o !== v) el.setAttribute(a, o); el["__tr_" + a] = o } }
    if(el.nodeName === "INPUT" && (el.type === "button" || el.type === "submit") && el.value){ const o = tr(el.value); if(o !== el.value) el.value = o }
  }
  function walk(root){
    if(root.nodeType === 3) return doText(root);
    if(root.nodeType !== 1 || HARD.has(root.nodeName)) return;
    doEl(root);
    if(skip(root) && root.nodeName !== "TEXTAREA") return;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {acceptNode: n => n.nodeType === 1 && HARD.has(n.nodeName) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT});
    let n; while((n = w.nextNode())){ if(n.nodeType === 3) doText(n); else doEl(n) }
  }
  let queue = new Set(), sched = false;
  function flush(){ sched = false; const q = queue; queue = new Set(); for(const n of q) if(n.isConnected) walk(n) }
  const mo = new MutationObserver(ms => {
    for(const m of ms){
      if(m.type === "childList") m.addedNodes.forEach(n => queue.add(n));
      else if(m.type === "characterData") queue.add(m.target);
      else if(m.type === "attributes") queue.add(m.target);
    }
    if(!sched){ sched = true; queueMicrotask(flush) }
  });
  function start(){
    document.documentElement.lang = L;
    walk(document.body);
    mo.observe(document.body, {subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTR});
    const tt = document.title; if(tt) document.title = tr(tt);
  }
  if(document.body) start(); else document.addEventListener("DOMContentLoaded", start);
  const C = window.confirm, A = window.alert, P = window.prompt;
  window.confirm = m => C.call(window, tr(String(m)));
  window.alert = m => A.call(window, tr(String(m)));
  window.prompt = (m, d) => P.call(window, tr(String(m)), d);
  // Datumsangaben, die der Browser selbst formatiert
  const TLS = Date.prototype.toLocaleDateString, TLT = Date.prototype.toLocaleTimeString, TLX = Date.prototype.toLocaleString;
  const loc = L === "en" ? "en-GB" : L;
  Date.prototype.toLocaleDateString = function(l, o){ return TLS.call(this, l && /^de/i.test(l) ? loc : l, o) };
  Date.prototype.toLocaleTimeString = function(l, o){ return TLT.call(this, l && /^de/i.test(l) ? loc : l, o) };
  Date.prototype.toLocaleString = function(l, o){ return TLX.call(this, l && /^de/i.test(l) ? loc : l, o) };
})();
