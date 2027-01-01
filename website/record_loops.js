/* Nimmt die kurzen Endlosschleifen der Website auf (Meilensteine, Flug durch die Wochen, Projektweg, Aufstieg, Spiel), jeweils mit Standbild.

   node website/record_loops.js <adresse> <de|en> <zielordner> [name,name …] [--stills schritt]

   Vorbereitung wie bei bilder_aufnehmen.js (Beispiel-Workplace, Uhr auf 18.12.2026). Die Uhr der Seite läuft Bild für Bild weiter,
   deshalb ruckelt die Aufnahme auch auf langsamen Rechnern nicht. Das Ende blendet in den Anfang über, damit die Wiederholung nicht springt.
   Ergebnis: loop-<name>.mp4 (stumm) und <name>.jpg als Standbild. Mit --stills entstehen nur einzelne Bilder zum Ansehen. Braucht ffmpeg. */
const {chromium} = require("playwright"), path = require("path"), fs = require("fs"), os = require("os"), {execFileSync} = require("child_process");
const args = process.argv.slice(2), si = args.indexOf("--stills"), STILLS = si < 0 ? 0 : +args.splice(si, 2)[1], [URL_, L, OUT, ONLY] = args;
if(!URL_ || !L || !OUT){ console.error("Aufruf: node record_loops.js <adresse> <de|en> <zielordner> [namen] [--stills schritt]"); process.exit(2) }
const FPS = 25, W = 1440, H = 900, FADE = 14;

/* In der Seite: eigene Bildfolge statt requestAnimationFrame, CSS-Bewegungen an dieselbe Uhr gebunden, sichtbarer Mauszeiger */
const inPage = () => {
  let queue = [], id = 0, film = 0; const raf = window.requestAnimationFrame.bind(window), caf = window.cancelAnimationFrame.bind(window), seen = new Map();
  window.requestAnimationFrame = f => film ? (queue.push([++id + 1e6, f]), id + 1e6) : raf(f);
  window.cancelAnimationFrame = i => { queue = queue.filter(q => q[0] !== i); if(i < 1e6) caf(i) };
  window.FILM = {on(){ film = 1; const c = document.createElement("div"); c.id = "filmc"; c.innerHTML = '<i></i><svg viewBox="0 0 24 24" width="34" height="34"><path d="M5 2.5v16.6l4.3-3.9 2.9 6.6 3-1.3-2.9-6.5 6-.4z" fill="#fff" stroke="#10203c" stroke-width="1.5" stroke-linejoin="round"/></svg>';
      c.style.cssText = "position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;filter:drop-shadow(0 3px 5px #0008)"; c.firstChild.style.cssText = "position:absolute;left:-19px;top:-20px;width:52px;height:52px;border-radius:50%;border:4px solid #ffc62e;opacity:0"; document.body.append(c);
      addEventListener("mousemove", e => { c.style.transform = `translate(${e.clientX - 6}px,${e.clientY - 3}px)` }, true); addEventListener("mousedown", () => { FILM.ring = 1 }, true) },
    ring: 0, tick(t){ const q = queue; queue = []; for(const [, f] of q) f(performance.now());
      for(const a of document.getAnimations()){ if(!seen.has(a)){ seen.set(a, t - (a.currentTime || 0)); a.pause() } const n = t - seen.get(a), e = a.effect && a.effect.getComputedTiming().endTime; if(e !== Infinity && n >= e){ try { a.finish() } catch(_){} seen.delete(a) } else a.currentTime = n }
      const r = document.querySelector("#filmc i"); if(r){ r.style.opacity = FILM.ring; r.style.transform = `scale(${1.35 - FILM.ring * .75})`; FILM.ring = Math.max(0, FILM.ring - .075) } }} };

const travel = async (p, view, u, map) => { await p.evaluate(() => { go("heute"); zeitreise({art: "reise"}) }); await p.waitForFunction(() => window.ZR && ZR.stand().da, null, {timeout: 60000});
  await p.evaluate(([v, u, map]) => { document.querySelector(`#zr [data-si=${v}]`).click(); const a = document.querySelector("#zrp"); if(ZR.stand().spielt) a.click(); ZR.fest(u, undefined, map) }, [view, u, map]); await p.waitForTimeout(700) };
const resume = p => p.evaluate(() => ZR.weiter());
const LATER = '#zr [data-st="1"]', pace = (p, view, i) => p.evaluate(([v, i]) => store.set("zr.pace", {...store.get("zr.pace", {}), [v]: i}), [view, i]);   // Wochen je Sekunde
/* Name → Länge in Bildern, Bild für das Standbild, Vorbereitung, Handlungen je Bild: ["to", x, y | Auswahl, Dauer], ["click"]. jumps: Sprünge im Spiel */
const LOOPS = {
  playful: {n: 280, still: 110, prep: async p => { await pace(p, "galaxie", 3); await travel(p, "galaxie", 26, 1); await resume(p) }, at: {4: ["to", "#zrp", 22], 28: ["click"], 38: ["to", 1080, 590, 60]}},
  /* angehalten auf einer vollen Woche, weiterfliegen, wieder anhalten */
  zeitreise: {n: 268, still: 20, prep: async p => { await pace(p, "karten", 2); await travel(p, "karten", 24); await resume(p); await p.click("#zrp"); await p.waitForTimeout(200); await p.click("#zrp"); await p.evaluate(() => ZR.fest(24)); await resume(p) },
    at: {8: ["to", "#zrp", 22], 32: ["click"], 194: ["click"], 202: ["to", 900, 520, 34]}},
  projektweg: {n: 320, still: 262, prep: async p => { await p.evaluate(async () => { await WPACT.wpGo("Datenplattform"); zeitreise({art: "weg", name: "Datenplattform"}) }); await p.waitForFunction(() => window.ZR && ZR.stand().da, null, {timeout: 60000}); await p.waitForFunction(() => ZR.stand().spielt, null, {timeout: 9000}).catch(() => {}); /* der Weg startet von selbst */ await p.evaluate(() => { if(ZR.stand().spielt) document.querySelector("#zrp").click(); ZR.fest(0) }); await p.waitForTimeout(700); await resume(p) }, at: {4: ["to", "#zrp", 20], 26: ["click"], 36: ["to", 1010, 610, 20], 58: ["to", 930, 190, 40]}},
  /* die zweite Jahreshälfte: durch die Landschaft, dann den Berg hinauf bis zum Gipfel */
  aufstieg: {n: 280, still: 236, prep: async p => { await travel(p, "berg", 0); /* der Weg startet von selbst */ await p.waitForFunction(() => ZR.stand().spielt, null, {timeout: 9000}).catch(() => {}); await p.evaluate(() => { const r = document.querySelector("#zrpa input"); r.value = 4; r.dispatchEvent(new Event("input", {bubbles: true})); if(!ZR.stand().spielt) document.querySelector("#zrp").click() }); await p.waitForTimeout(300); await p.click("#zrp"); await p.evaluate(() => ZR.fest(25)); await p.waitForTimeout(700); await resume(p) }, at: {4: ["to", "#zrp", 20], 26: ["click"], 36: ["to", 930, 190, 40]}},
  /* Letzte Etappe: Schlüssel vom Workshop, das Dokument „Projektstand Datenplattform Oktober“, Schlüssel „Blaupause“. Die Sprünge sind so gesucht, dass nichts daneben geht. */
  spiel: {n: 230, still: 140, size: [1240, 775], prep: async p => { await travel(p, "karten", 34); await p.click("#zrsp"); await p.waitForFunction(() => window.SPIEL && SPIEL.offen(), null, {timeout: 20000});
      await p.evaluate(() => { SPIEL.steht(true); SPIEL.start(5); const g = SPIEL.lauf(); g.h.x = 250; g.cam = -61; document.querySelector("#spt").classList.remove("an"); SPIEL.malen() }) },
    first: p => p.evaluate(() => { document.querySelector("#filmc").style.display = "none"; SPIEL.steht(false); dispatchEvent(new KeyboardEvent("keydown", {key: "ArrowRight", code: "ArrowRight"})) }),
    jumps: [[449, 10], [714, 3], [840, 4], [1209, 8], [1335, 3], [2141, 3], [2291, 3]]},   // Stelle auf der Strecke, wie lange die Taste gedrückt bleibt
};

(async () => {
  fs.mkdirSync(OUT, {recursive: true});
  const br = await chromium.launch({args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]});
  for(const [name, S] of Object.entries(LOOPS)) if(!ONLY || ONLY.split(",").includes(name)){
    const [w, h] = S.size || [W, H], c = await br.newContext({viewport: {width: w, height: h}, deviceScaleFactor: W / w, locale: L === "de" ? "de-DE" : "en-GB", timezoneId: "Europe/Berlin"}), p = await c.newPage(); p.on("pageerror", e => console.log("FEHLER", e.message));
    await p.clock.install({time: new Date("2026-12-18T10:25:40+01:00")}); await p.addInitScript(inPage);
    const start = async () => { await p.goto(URL_ + "/"); await p.waitForFunction(() => { try { return !!S && document.querySelector("#ldr").classList.contains("off") } catch(e){ return false } }, null, {timeout: 90000}); await p.waitForLoadState("networkidle").catch(() => {}); await p.waitForTimeout(1200); /* das Fenster mit den Neuerungen würde alles verdecken */ await p.locator("#ovl.on").waitFor({timeout: 4000}).then(() => p.keyboard.press("Escape")).catch(() => {}) };
    await start(); if(L !== "de"){ await p.evaluate(l => API("/api/settings", {app: {lang: l}}), L); await start() }
    await S.prep(p); await p.evaluate(() => { const t = document.querySelector("#toast"); if(t) t.innerHTML = ""; FILM.on() }); await p.clock.pauseAt(new Date(await p.evaluate(() => Date.now()) + 600));
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "loop-")); let mouse = [w * .53, h * .71], move = null, down = 0; const jumps = [...S.jumps || []]; await p.mouse.move(...mouse); if(S.first) await S.first(p);
    for(let f = 0; f < S.n; f++){
      const a = (S.at || {})[f];
      if(a && a[0] === "to"){ let [, x, y, d] = a; if(typeof x === "string"){ const b = await p.locator(x).first().boundingBox(); d = y; [x, y] = [b.x + b.width / 2, b.y + b.height / 2] } move = {a: mouse, b: [x, y], f, d} }
      else if(a && a[0] === "click"){ await p.mouse.down(); await p.mouse.up() }
      if(jumps.length && await p.evaluate(x => SPIEL.lauf().h.x >= x, jumps[0][0])){ if(down) await p.keyboard.up("Space"); await p.keyboard.down("Space"); down = jumps.shift()[1] }
      if(move){ const q = Math.min(1, (f - move.f + 1) / move.d), e = q * q * (3 - 2 * q); mouse = move.a.map((v, i) => v + (move.b[i] - v) * e); await p.mouse.move(...mouse); if(q === 1) move = null }
      await p.clock.runFor(1000 / FPS); await p.evaluate(t => FILM.tick(t), f * 1000 / FPS);
      if(down && !--down) await p.keyboard.up("Space");
      if(!STILLS || f % STILLS === 0 || f === S.still) await p.screenshot({path: path.join(tmp, String(f).padStart(4, "0") + ".jpg"), type: "jpeg", quality: 92});
    }
    if(STILLS){ for(const x of fs.readdirSync(tmp)) fs.copyFileSync(path.join(tmp, x), path.join(OUT, `${name}-${x}`)) }
    else { const k = S.n - FADE, vf = `[0]trim=start_frame=${FADE}:end_frame=${k},setpts=PTS-STARTPTS[m];[0]trim=start_frame=${k},setpts=PTS-STARTPTS[e];[0]trim=end_frame=${FADE},setpts=PTS-STARTPTS[s];[e][s]xfade=transition=fade:duration=${(FADE - 1) / FPS}:offset=0[x];[m][x]concat=n=2,scale=1280:-2:flags=lanczos,format=yuv420p[v]`;
      execFileSync("ffmpeg", ["-v", "error", "-y", "-framerate", String(FPS), "-i", path.join(tmp, "%04d.jpg"), "-filter_complex", vf, "-map", "[v]", "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-movflags", "+faststart", "-an", path.join(OUT, `loop-${name}.mp4`)]);
      fs.copyFileSync(path.join(tmp, String(S.still).padStart(4, "0") + ".jpg"), path.join(OUT, name + ".jpg")) }
    fs.rmSync(tmp, {recursive: true}); await c.close(); console.log(name);
  }
  await br.close();
})().catch(e => { console.error(e); process.exit(1) });
