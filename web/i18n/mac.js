/* Workplace auf dem Mac: Tastenkürzel und Systemnamen in der Oberfläche anpassen (Strg+Alt → ⌃⌥, Strg → ⌘, Explorer → Finder).
   Wird nur auf dem Mac geladen (server.lang_page). Ändert nur die Anzeige, nie Daten. */
(function(){
 const R = [
  [/(Strg|Ctrl)\+Alt\+(Leertaste|Leer|Space)/g, "⌃⌥ Leertaste"], [/(Strg|Ctrl)\+Alt\+/g, "⌃⌥"],
  [/(Strg|Ctrl) K\b/g, "⌘K"], [/(Strg|Ctrl)\+/g, "⌘"], [/Windows-Explorer/g, "Finder"], [/im Explorer/g, "im Finder"],
  [/Mit Windows starten/g, "Mit macOS starten"], [/Start with Windows/g, "Start with macOS"],
  [/wie Windows\b/g, "wie macOS"], [/like Windows\b/g, "like macOS"], [/Taskleiste/g, "Menüleiste"], [/taskbar/g, "menu bar"]
 ];
 const fix = s => { let t = s; for(const [a, b] of R) t = t.replace(a, b); return t };
 const walk = root => {
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); let n;
  while((n = w.nextNode())){ const v = n.nodeValue; if(/Strg|Ctrl|Windows|Explorer|Taskleiste|taskbar/.test(v)){ const t = fix(v); if(t !== v) n.nodeValue = t } }
  (root.querySelectorAll ? root.querySelectorAll("[title],[placeholder]") : []).forEach(e => {
   for(const k of ["title", "placeholder"]){ const v = e.getAttribute(k); if(v && /Strg|Ctrl|Windows|Explorer/.test(v)){ const t = fix(v); if(t !== v) e.setAttribute(k, t) } } });
 };
 const go = () => { walk(document.body); new MutationObserver(ms => { for(const m of ms){ m.addedNodes.forEach(x => { if(x.nodeType === 1) walk(x); else if(x.nodeType === 3 && /Strg|Ctrl|Windows/.test(x.nodeValue)) x.nodeValue = fix(x.nodeValue) }); if(m.type === "characterData" && /Strg|Ctrl|Windows/.test(m.target.nodeValue)) m.target.nodeValue = fix(m.target.nodeValue) } }).observe(document.body, {childList: true, subtree: true, characterData: true}) };
 window.IS_MAC = true;
 if(document.body) go(); else document.addEventListener("DOMContentLoaded", go);
})();
