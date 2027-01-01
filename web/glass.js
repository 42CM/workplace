"use strict";
/* Aussehen „Morgenlicht“: Hintergrundbild, Glas und Helligkeit. Gemeinsam für alle Fenster, im Kopf der Seite geladen, damit vom ersten Bild an alles stimmt.
   Die Wahl kommt vom Server im Merkmal data-look (appearance.py). Hier wird nur angewendet, gespeichert wird über /api/settings. */
const Glass = (() => {
 const root = document.documentElement, own = "ck5.picture";
 const BACKGROUNDS = [["morning", "Morgenlicht"], ["side", "Seitenlicht"], ["gold", "Goldstunde"], ["clear", "Klarer Tag"], ["milk", "Milch"], ["mountains", "Nebelberge"], ["forest", "Waldlicht"], ["dusk", "Abendrot"], ["night", "Nacht"]];
 const look = {glass_background: "morning", glass_strength: 45, glass_mode: "auto", icon_set: "fine", picture: 0};
 try { Object.assign(look, JSON.parse(root.dataset.look || "{}")) } catch(e){}
 const src = id => id === "own" ? "/api/v3/background?v=" + look.picture : "/glass/" + id + ".jpg";
 const current = () => look.glass_background === "own" && !look.picture ? "morning" : look.glass_background;
 /* Ob das eigene Bild dunkel ist, misst das Fenster einmal je Bild und merkt es sich nur als Zwischenspeicher */
 const pictureDark = () => { const b = current(); if(b !== "own") return b === "night"; let m = ""; try { m = localStorage.getItem(own) || "" } catch(e){} const [v, d] = m.split(":"); if(v !== String(look.picture)) measure(look.picture); return d === "1" };
 let busy = 0;
 function measure(v){ if(busy === v) return; busy = v; const img = new Image(); img.onload = () => { const t = document.createElement("canvas"); t.width = t.height = 16; const q = t.getContext("2d"); q.drawImage(img, 0, 0, 16, 16);
  const d = q.getImageData(0, 0, 16, 16).data; let sum = 0; for(let i = 0; i < d.length; i += 4) sum += .3 * d[i] + .59 * d[i + 1] + .11 * d[i + 2];
  try { localStorage.setItem(own, v + ":" + (sum / 256 < 105 ? 1 : 0)) } catch(e){ return } apply() }; img.src = src("own") }
 const isDark = () => look.glass_mode === "dark" || look.glass_mode === "auto" && pictureDark();
 function apply(change){
  Object.assign(look, change || {});
  const s = Math.max(0, Math.min(100, +look.glass_strength || 0)) / 100;
  root.classList.toggle("dark", isDark()); root.classList.toggle("dim", isDark() && !pictureDark());
  root.style.setProperty("--picture", `url("${src(current())}")`);
  root.style.setProperty("--glass", (.3 + .6 * s).toFixed(3));
  root.style.setProperty("--blur", Math.round(6 + 26 * s) + "px");
 }
 /* Eigenes Bild: auf höchstens 2560 Punkte verkleinern. Das Original bleibt, wo es ist. */
 function prepare(file){ return new Promise((done, fail) => {
  const url = URL.createObjectURL(file), img = new Image();
  img.onerror = () => { URL.revokeObjectURL(url); fail(new Error("Das Bild lässt sich nicht lesen")) };
  img.onload = () => {
   const k = Math.min(1, 2560 / Math.max(img.width, img.height)), c = document.createElement("canvas"), g = c.getContext("2d");
   c.width = Math.max(1, Math.round(img.width * k)); c.height = Math.max(1, Math.round(img.height * k)); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
   done(c.toDataURL("image/jpeg", .88)) };
  img.src = url }) }
 apply();
 return {look, apply, prepare, src, isDark, BACKGROUNDS};
})();
window.Glass = Glass;
