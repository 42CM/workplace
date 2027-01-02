/* work/place unterwegs: Handy-App (ab 2.0.70, Woche, Termine, Projekte und Kunden ab 2.0.75, Kopplung bleibt ab 2.0.78, Personen ab 2.0.90,
   Vorschläge mit Art und Menü, Horizont ab 2.19.0, Projekte und Kunden mit Kurzbericht, Verlauf und Suche ab 2.30.0, Eintippen neben jedem Einsprechen ab 2.39.0)
   Einsprechen zuerst. Alle Inhalte sind Ende-zu-Ende verschlüsselt: Der Schlüssel liegt nur hier (nicht auslesbar
   im Browser-Speicher) und auf dem PC. Der Webspace speichert nur unlesbare Pakete.
   Paketformat und Ableitung wie in unterwegs.py. */
"use strict";
(() => {
const AAD = "workplace-unterwegs/v1/";
const ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
const ITER = 210000;
const MAX_TON_S = 600;            // 10 Minuten je Aufnahme
const $ = s => document.querySelector(s);
const APP = $("#app");
const enc = new TextEncoder(), dec = new TextDecoder();
const S = {geraet: null, key: null, sp: null, wartet: 0, aufnahme: null, gesendet: {}, laden: false, offline: false,
  sendet: null, raus: new Set(), nurHier: [], ausgang: 0, sperren: 0,
  nav: [], open: {}, followups: null, drafts: {}};      // nav: geöffnete Seiten übereinander, zuletzt geöffnet zuletzt

/* ---------------------------------------------------------- Hilfen */
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const b64u = buf => { let s = ""; const b = new Uint8Array(buf); for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); };
const b64uDec = s => { s = String(s || "").replace(/-/g, "+").replace(/_/g, "/"); while (s.length % 4) s += "="; const r = atob(s); const b = new Uint8Array(r.length); for (let i = 0; i < r.length; i++) b[i] = r.charCodeAt(i); return b; };
const hm = iso => String(iso || "").slice(11, 16);
const WT = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];
const tagName = iso => { const d = new Date(String(iso).slice(0, 10) + "T12:00:00"); const h = new Date(); h.setHours(12, 0, 0, 0); const diff = Math.round((d - h) / 864e5); return diff === 0 ? "heute" : diff === 1 ? "morgen" : diff === -1 ? "gestern" : WT[d.getDay()] + " " + d.getDate() + "." + (d.getMonth() + 1) + "."; };
/* „Morgen“ überspringt das Wochenende, wie in der App (set_marker): Die Meldung nennt den Tag */
const planMsg = () => { const d = new Date(); do d.setDate(d.getDate() + 1); while (d.getDay() % 6 === 0); const p = n => String(n).padStart(2, "0"); return `Geplant für ${WT[d.getDay()]} ${p(d.getDate())}.${p(d.getMonth() + 1)}.`; };
const standalone = () => window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
const ios = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
let toastT = 0;
function toast(t, lang) { const el = $("#toast"); el.textContent = t; el.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => { el.hidden = true; }, lang ? 6000 : 3500); }

/* ---------------------------------------------------------- Speicher (IndexedDB)
   iOS verliert nach längerer Zeit im Hintergrund manchmal die Verbindung zum Speicher. Dann sind die Daten noch da,
   aber nicht lesbar. Deshalb: Zeitlimit, zweiter Versuch mit neuer Verbindung, und ein Lesefehler gilt nie als „nicht gekoppelt“. */
let DB = null;
function db() {
  if (DB) return DB;
  DB = new Promise((ok, no) => {
    const r = indexedDB.open("workplace-unterwegs", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("kv");
    r.onsuccess = () => { const d = r.result; d.onclose = () => { DB = null; }; d.onversionchange = () => { d.close(); DB = null; }; ok(d); };
    r.onerror = () => { DB = null; no(r.error); };
    r.onblocked = () => { DB = null; no(new Error("Speicher blockiert")); };
  });
  return DB;
}
function kvEinmal(key, val) {
  return new Promise(async (ok, no) => {
    const uhr = setTimeout(() => no(new Error("Speicher antwortet nicht")), 4000);
    try {
      const d = await db();
      const t = d.transaction("kv", val === undefined ? "readonly" : "readwrite"); const s = t.objectStore("kv");
      const r = val === undefined ? s.get(key) : val === null ? s.delete(key) : s.put(val, key);
      r.onsuccess = () => { clearTimeout(uhr); ok(r.result); }; r.onerror = () => { clearTimeout(uhr); no(r.error); };
    } catch (e) { clearTimeout(uhr); no(e); }
  });
}
async function zweimal(fn) {
  try { return await fn(); }
  catch (e) { try { DB && (await DB).close(); } catch (x) {} DB = null; return fn(); }
}
const kv = (key, val) => zweimal(() => kvEinmal(key, val));
/* Ausgang lesen und ändern in einem Schritt, damit gleichzeitiges Ablegen und Senden nichts überschreibt.
   fn darf zweimal laufen und muss dann dasselbe ergeben. */
function ausgangEinmal(fn) {
  return new Promise(async (ok, no) => {
    const uhr = setTimeout(() => no(new Error("Speicher antwortet nicht")), 10000);
    const nein = e => { clearTimeout(uhr); no(e || new Error("Speicher voll")); };
    try {
      const t = (await db()).transaction("kv", "readwrite"), s = t.objectStore("kv"), r = s.get("ausgang");
      r.onsuccess = () => { const L = fn(r.result || []); S.ausgang = L.length; L.length ? s.put(L, "ausgang") : s.delete("ausgang"); };
      t.oncomplete = () => { clearTimeout(uhr); ok(); }; t.onerror = t.onabort = () => nein(t.error);
    } catch (e) { nein(e); }
  });
}
const ausgang = fn => zweimal(() => ausgangEinmal(fn));
/* Gerätedaten ohne Schlüssel zusätzlich im einfachen Speicher: so weiß die App auch bei Speicherproblemen, dass sie gekoppelt ist */
const merk = {
  lies() { try { return JSON.parse(localStorage.getItem("wu-geraet") || "null"); } catch (e) { return null; } },
  setz(g) { try { g ? localStorage.setItem("wu-geraet", JSON.stringify({id: g.id, name: g.name || "", passkey: g.passkey || ""})) : localStorage.removeItem("wu-geraet"); } catch (e) {} },
};

/* ---------------------------------------------------------- Verschlüsselung */
async function ableiten(code) {
  const n = String(code || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
  if (n.length !== 16 || [...n].some(c => !ALPHA.includes(c))) throw new Error("Der Code hat 16 Zeichen, z. B. ABCD-EFGH-JKLM-NPQR.");
  const slot = n.slice(0, 4), geheim = n.slice(4);
  const base = await crypto.subtle.importKey("raw", enc.encode(geheim), "PBKDF2", false, ["deriveBits"]);
  const bits = new Uint8Array(await crypto.subtle.deriveBits({name: "PBKDF2", hash: "SHA-256", salt: enc.encode(AAD + "kopplung/" + slot), iterations: ITER}, base, 512));
  return {slot, wrap: bits.slice(0, 32), nachweis: bits.slice(32)};
}
async function aesKey(raw, nutzen) { return crypto.subtle.importKey("raw", raw, {name: "AES-GCM"}, false, nutzen); }
async function auf(key, art, geraet, blob) {
  const raw = b64uDec(blob);
  if (raw.length < 30 || raw[0] !== 1) throw new Error("Unbekanntes Paketformat");
  const pt = await crypto.subtle.decrypt({name: "AES-GCM", iv: raw.slice(1, 13), additionalData: enc.encode(AAD + art + "/" + geraet)}, key, raw.slice(13));
  return new Uint8Array(pt);
}
async function zu(key, art, geraet, bytes) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ct = new Uint8Array(await crypto.subtle.encrypt({name: "AES-GCM", iv, additionalData: enc.encode(AAD + art + "/" + geraet)}, key, bytes));
  const out = new Uint8Array(13 + ct.length); out[0] = 1; out.set(iv, 1); out.set(ct, 13);
  return b64u(out);
}

/* Tresor: Der Passkey liefert bei Face ID einen festen geheimen Wert (WebAuthn-Erweiterung PRF). Damit verschlüsselt,
   liegt der Geräteschlüssel auf dem Webspace. Geht der Speicher des Handys verloren, holt Face ID ihn zurück, ohne neu zu koppeln. */
const PRF_SALZ = enc.encode(AAD + "tresor-salz");
async function tresorKey(prf, geraet) {
  const base = await crypto.subtle.importKey("raw", prf, "HKDF", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({name: "HKDF", hash: "SHA-256", salt: enc.encode(AAD + "tresor/" + geraet), info: enc.encode("geraeteschluessel")}, base, {name: "AES-GCM", length: 256}, false, ["encrypt", "decrypt"]);
}
const prfWert = cred => { try { const r = cred.getClientExtensionResults(); return r && r.prf && r.prf.results && r.prf.results.first ? new Uint8Array(r.prf.results.first) : null; } catch (e) { return null; } };

/* ---------------------------------------------------------- Server */
async function api(a, body) {
  let r;
  try {
    r = await fetch("api.php?a=" + a, body === undefined ? {credentials: "same-origin", cache: "no-store"} :
      {method: "POST", credentials: "same-origin", cache: "no-store", headers: {"Content-Type": "application/json", "X-Workplace": "1"}, body: JSON.stringify(body)});
  } catch (e) { const x = new Error("Keine Verbindung. Bitte Netz prüfen."); x.netz = true; throw x; }
  let j = {};
  try { j = await r.json(); } catch (e) { j = {fehler: "Unerwartete Antwort (" + r.status + ")"}; }
  if (!r.ok || !j.ok) { const x = new Error(j.fehler || "Fehler " + r.status); x.status = r.status; throw x; }
  return j;
}

/* ---------------------------------------------------------- Ablauf */
async function start() {
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
  const m = location.hash.match(/k=([A-Za-z0-9-]{16,24})/);
  if (m) history.replaceState(null, "", location.pathname);
  let lesefehler = false;
  S.geraet = await kv("geraet").catch(() => { lesefehler = true; return null; });
  S.key = await kv("schluessel").catch(() => { lesefehler = true; return null; });
  if (S.geraet) merk.setz(S.geraet); else S.geraet = merk.lies();
  if (lesefehler && !sessionStorage.getItem("wu-neu")) { sessionStorage.setItem("wu-neu", "1"); return location.reload(); }   // einmal neu laden heilt die Verbindung meist
  sessionStorage.removeItem("wu-neu");
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
  if (!S.key) {
    if (S.geraet || lesefehler) return zeigeSperre(lesefehler ? "Der Speicher des Handys war kurz nicht lesbar. Entsperren holt den Schlüssel zurück." : "");
    return zeigeKoppeln(m ? m[1] : "");
  }
  S.ausgang = ((await kv("ausgang").catch(() => null)) || []).length;
  if (m) return zeigeKoppeln(m[1], "", true);      // Code gescannt, obwohl schon gekoppelt: Kopplung erneuern statt den Code still zu übergehen
  start2();
  await laden(true);
}

function start2() {                  // einmal: Abgleich im Vordergrund jede Minute, beim Zurückkehren und wenn das Netz wieder da ist
  if (S.intervall) return;
  S.intervall = setInterval(() => { if (document.visibilityState === "visible" && S.sp && !S.aufnahme) laden(); }, 60000);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && S.sp && !S.aufnahme) laden(); });
  window.addEventListener("online", () => { S.sp && !S.aufnahme ? laden() : ausgangSenden(); });   // laden() leert den Ausgang mit
}

async function laden(erst) {
  if (S.laden && !erst) return; S.laden = true;
  const sperren = S.sperren;         // inzwischen gesperrt: die Antwort darf nicht wieder öffnen
  try {
    const j = await api("spiegel");
    if (sperren !== S.sperren) return;
    S.wartet = j.wartet || 0; S.offline = false;
    if (j.paket) {
      const sp = JSON.parse(dec.decode(await auf(S.key, "spiegel", S.geraet.id, j.paket))), deviceKey = sp.device_key;
      delete sp.device_key;
      if (sperren !== S.sperren) return;
      S.sp = sp;
      (sp.projekte || []).forEach(p => { if (S.gesendet["f:" + p.id] === p.favorit) delete S.gesendet["f:" + p.id]; });      // der PC hat den Stern übernommen
      await loadFollowups();
      await kv("spiegel", j.paket); await kv("entsperrt", Date.now());
      if (sperren !== S.sperren) return;
      backfillVault(deviceKey).catch(() => {});
    } else S.sp = S.sp || {leer: true};
    if (!S.sendet) ausgangSenden().then(r => { if (!r.n) return; toast("Ausgang gesendet (" + r.n + ")."); if (S.sp) zeigeHaupt(); });
    zeigeHaupt();
  } catch (e) {
    if (sperren !== S.sperren) return;
    if (e.status === 401) return zeigeSperre(e.message !== "Bitte anmelden" ? e.message : "");
    if (e.netz) {
      S.offline = true;
      const zuletzt = await kv("entsperrt").catch(() => 0);
      const blob = await kv("spiegel").catch(() => null);
      if (!S.sp && blob && Date.now() - (zuletzt || 0) < 12 * 3600e3) { try { S.sp = JSON.parse(dec.decode(await auf(S.key, "spiegel", S.geraet.id, blob))); delete S.sp.device_key; } catch (x) {} }
      if (S.sp) return zeigeHaupt();
      return zeigeSperre("Keine Verbindung. Bitte Netz prüfen.");
    }
    if (erst) return zeigeSperre(e.message);
    toast(e.message);
  } finally { S.laden = false; }
}

/* ---------------------------------------------------------- Kopplung */
function zeigeKoppeln(code, hinweis, renew) {
  S.renew = !!renew;
  const imBrowser = ios() && !standalone();
  APP.innerHTML = `<section class="karte mitte">
    <img class="marke" src="icon-192.png" alt="">
    <h1>work/place unterwegs</h1>
    ${renew ? `<p><b>Dieses Handy ist schon gekoppelt.</b> „Koppeln“ erneuert die Kopplung. Was noch im Ausgang liegt, bleibt erhalten.</p>
    <button class="link" data-act="keepPairing">Kopplung lassen, wie sie ist</button>` : imBrowser ? "" : `<p><b>Schon gekoppelt?</b> Auch nach neu angelegter Verknüpfung oder geleertem Speicher reicht die Gesichtserkennung.</p>
    <button class="gross" data-act="anmelden">Mit Gesichtserkennung entsperren</button>
    <p class="trenn mute">Neues Handy</p>`}
    <p>Koppel dieses Handy einmalig mit work/place auf deinem PC. Den Code zeigt work/place unter <b>Einstellungen › Handy › Handy koppeln</b>.</p>
    ${imBrowser ? `<div class="tipp"><b>Tipp fürs iPhone:</b> Erst über <b>Teilen › Zum Home-Bildschirm</b> ablegen, dann die App dort öffnen und koppeln. Im Browser gekoppelt, gilt die Kopplung nur im Browser.${code ? `<div class="code-gross">${esc(code)}</div>Diesen Code dann in der App eingeben.` : ""}</div>` : ""}
    <label for="code">Code vom PC</label>
    <input id="code" inputmode="text" autocapitalize="characters" autocomplete="one-time-code" spellcheck="false" placeholder="ABCD-EFGH-JKLM-NPQR" value="${esc(code)}">
    <button class="${imBrowser || renew ? "gross" : "gross zweit"}" data-act="koppeln">Koppeln</button>
    <p class="klein mute">Danach bestätigst du mit Gesichtserkennung, Fingerabdruck oder Gerätecode. Ein Passwort gibt es nicht.</p>
    ${hinweis ? `<p class="fehler">${esc(hinweis)}</p>` : ""}
    ${imBrowser && !renew ? `<button class="link" data-act="anmelden">Schon gekoppelt? Mit Gesichtserkennung entsperren</button>` : ""}
  </section>`;
}

async function koppeln() {
  const btn = $("[data-act=koppeln]");
  const code = $("#code").value, renew = S.renew;
  btn.disabled = true; btn.textContent = "Kopple …";
  try {
    const d = await ableiten(code);
    const j = await api("koppeln_holen", {slot: d.slot, nachweis: b64u(d.nachweis)});
    const inhalt = JSON.parse(dec.decode(await auf(await aesKey(d.wrap, ["decrypt"]), "kopplung", d.slot, j.paket)));
    if (inhalt.geraet !== j.geraet) throw new Error("Kopplung passt nicht zusammen");
    const cred = await navigator.credentials.create({publicKey: {
      rp: {name: "work/place", id: j.rp},
      user: {id: enc.encode(inhalt.geraet), name: "work/place " + (inhalt.name || "Handy"), displayName: "work/place " + (inhalt.name || "Handy")},
      challenge: b64uDec(j.challenge),
      pubKeyCredParams: [{type: "public-key", alg: -7}, {type: "public-key", alg: -257}],
      authenticatorSelection: {residentKey: "required", requireResidentKey: true, userVerification: "required"},
      extensions: {prf: {eval: {first: PRF_SALZ}}},
      attestation: "none", timeout: 120000}});
    const r = await api("koppeln_fertig", {slot: d.slot, nachweis: b64u(d.nachweis),
      clientData: b64u(cred.response.clientDataJSON), attestation: b64u(cred.response.attestationObject)});
    const key = await aesKey(b64uDec(inhalt.schluessel), ["encrypt", "decrypt"]);   // nicht auslesbar gespeichert
    if (S.key && S.geraet) await ausgangUmpacken(S.key, S.geraet.id, key, inhalt.geraet);
    S.geraet = {id: inhalt.geraet, name: inhalt.name, passkey: r.passkey};
    S.key = key;
    await kv("schluessel", key); await kv("geraet", S.geraet); merk.setz(S.geraet);
    let roh = b64uDec(inhalt.schluessel), prf = prfWert(cred);
    if (!prf) {                        // viele Handys liefern den Wert erst bei der ersten Anmeldung: einmal bestätigen
      toast("Noch einmal bestätigen, damit die Kopplung dauerhaft bleibt.", true);
      prf = await anmeldenPasskey(S.geraet.id).then(x => x.prf).catch(() => null);
    }
    const tresorOk = prf ? await tresorSetzen(prf, S.geraet.id, roh).then(() => true).catch(() => false) : false;
    roh.fill(0);
    S.tresorFehlt = !tresorOk; S.prf = tresorOk ? null : prf; S.noPrf = false;
    toast(tresorOk ? "Gekoppelt. Ab jetzt reicht die Gesichtserkennung, auch nach neuer Verknüpfung." :
      "Gekoppelt. Die Sicherung der Kopplung folgt bei einem der nächsten Entsperrvorgänge von selbst.", true);
    start2();
    await laden(true);
  } catch (e) {
    zeigeKoppeln(code, e.name === "NotAllowedError" ? "Abgebrochen. Bitte erneut und mit Gesichtserkennung, Fingerabdruck oder Gerätecode bestätigen." : e.message, renew);
  }
}

/* ---------------------------------------------------------- Anmeldung */
function zeigeSperre(hinweis) {
  keepDraft();                       // Angefangenes steht nach dem Entsperren wieder da
  S.sp = null; S.sperren++; stopReading();
  if (S.aufnahme) { stopp(); hinweis = (hinweis ? hinweis + " " : "") + "Die Aufnahme ist beendet und wird gesendet."; }
  APP.innerHTML = `<section class="karte mitte">
    <img class="marke" src="icon-192.png" alt="">
    <h1>work/place</h1>
    <p class="mute">${esc(S.geraet ? S.geraet.name || "Dieses Handy" : "")} ist gekoppelt.</p>
    <button class="gross" data-act="anmelden">Entsperren</button>
    <p class="klein mute">Mit Gesichtserkennung, Fingerabdruck oder Gerätecode. Die Anmeldung gilt 12 Stunden.</p>
    ${hinweis ? `<p class="fehler">${esc(hinweis)}</p>` : ""}
    <button class="link" data-act="neuKoppeln">Neu koppeln</button>
  </section>`;
}


async function tresorSetzen(prf, geraet, roh) {
  const k = await tresorKey(prf, geraet);
  await api("tresor", {tresor: await zu(k, "tresor", geraet, roh)});
}

/* Kopplung ohne Tresor (vor 2.0.78 oder beim Koppeln nicht gelungen): Der Schlüssel im Handy ist nicht auslesbar. Deshalb legt der PC
   ihn verschlüsselt in den Spiegel, bis der Tresor steht. Zusammen mit dem Wert aus der Gesichtserkennung entsteht der Tresor von selbst. */
async function backfillVault(rohText) {
  if (!rohText || !S.prf) return;
  const roh = b64uDec(rohText), prf = S.prf; S.prf = null;
  try { await tresorSetzen(prf, S.geraet.id, roh); S.tresorFehlt = false; if (S.sp) { S.halteScroll = true; zeigeHaupt(); } toast("Kopplung gesichert. Ab jetzt holt die Gesichtserkennung den Schlüssel zurück.", true); }
  catch (e) { S.prf = prf; }         // beim nächsten Abgleich noch einmal
  finally { roh.fill(0); }
}

/* Face ID: ohne Gerät (Speicher leer) wählt das Handy den Passkey selbst, der Webspace erkennt daran das Gerät */
async function anmeldenPasskey(geraetId) {
  const j = await api("anmelden_start", {geraet: geraetId || ""});
  const a = await navigator.credentials.get({publicKey: {challenge: b64uDec(j.challenge), rpId: j.rp, userVerification: "required", timeout: 120000,
    allowCredentials: (j.passkeys || []).map(id => ({type: "public-key", id: b64uDec(id)})), extensions: {prf: {eval: {first: PRF_SALZ}}}}});
  const r = await api("anmelden_fertig", {probe: j.probe, passkey: b64u(a.rawId), clientData: b64u(a.response.clientDataJSON),
    authData: b64u(a.response.authenticatorData), signatur: b64u(a.response.signature)});
  return {r, prf: prfWert(a), passkey: b64u(a.rawId)};
}

async function anmelden() {
  const btn = $("[data-act=anmelden]"); if (btn) { btn.disabled = true; btn.textContent = "Einen Moment …"; }
  try {
    await S.abmelden;                // läuft das Abmelden noch, würde es sonst die neue Anmeldung beenden
    const {r, prf, passkey} = await anmeldenPasskey(S.geraet && S.geraet.id);
    let unreadable = false;
    if (!S.key && (!S.geraet || S.geraet.id === r.geraet)) {      // beim Start nicht lesbar heißt nicht verloren: zuerst noch einmal im Handy nachsehen
      const g = await kv("geraet").catch(() => { unreadable = true; return null; });
      const k = await kv("schluessel").catch(() => { unreadable = true; return null; });
      if (k && g && g.id === r.geraet) { S.key = k; S.geraet = g; S.ausgang = ((await kv("ausgang").catch(() => null)) || []).length; }
    }
    if (!S.key) {                    // Schlüssel verloren: aus dem Tresor zurückholen
      if (unreadable && (!r.tresor || !prf)) return zeigeSperre("Der Speicher des Handys antwortet gerade nicht. Schließe die App ganz und öffne sie neu. Die Kopplung ist noch da, ein Code ist nicht nötig.");
      if (!r.tresor || !prf) return zeigeKoppeln("", r.tresor ? "Dieses Handy kann den Schlüssel nicht zurückholen. Bitte am PC einmal neu koppeln." : "Für dieses Handy liegt noch kein Tresor. Bitte am PC einmal neu koppeln, danach bleibt die Kopplung.");
      const roh = await auf(await tresorKey(prf, r.geraet), "tresor", r.geraet, r.tresor);
      S.key = await aesKey(roh, ["encrypt", "decrypt"]); roh.fill(0);
      S.geraet = {id: r.geraet, name: r.name, passkey};
      await kv("schluessel", S.key).catch(() => {}); await kv("geraet", S.geraet).catch(() => {}); merk.setz(S.geraet);
      toast("Schlüssel zurückgeholt. Die Kopplung bleibt.");
    }
    if (S.geraet && r.geraet && S.geraet.id !== r.geraet) return zeigeSperre("Dieser Passkey gehört zu einem anderen Gerät.");
    S.tresorFehlt = !r.tresor; S.prf = r.tresor ? null : prf; S.noPrf = !r.tresor && !prf;      // Tresor fehlt: backfillVault holt ihn nach
    start2();
    await laden(true);
  } catch (e) {
    if (e.status === 404) return zeigeKoppeln("", e.message);
    zeigeSperre(e.name === "NotAllowedError" ? "Abgebrochen. Bitte erneut versuchen." : e.message);
  }
}

async function neuKoppeln() {
  if (S.aufnahme) { const a = S.aufnahme; stopp(); await a.fertig; }
  await Promise.race([ausgangSenden(), new Promise(r => setTimeout(r, 5000))]);     // mit der Kopplung geht auch der Ausgang verloren
  const n = ((await kv("ausgang").catch(() => null)) || []).length + S.nurHier.length;
  if (!confirm("Kopplung auf diesem Handy löschen? Danach am PC neu koppeln." + (n ? " Noch nicht gesendete Nachrichten im Ausgang: " + n + ". Sie gehen dabei verloren." : ""))) return;
  await kv("schluessel", null).catch(() => {}); await kv("geraet", null).catch(() => {}); await kv("spiegel", null).catch(() => {}); await kv("ausgang", null).catch(() => {}); await kv("followups", null).catch(() => {}); merk.setz(null);
  await api("abmelden", {}).catch(() => {});
  S.geraet = S.key = S.sp = null; S.nurHier = []; S.ausgang = 0; S.nav = []; S.followups = null; S.drafts = {};
  zeigeKoppeln("");
}

/* ---------------------------------------------------------- Senden
   Jede Nachricht kommt zuerst in den Ausgang und verlässt ihn erst, wenn der Webspace sie hat. So geht nichts verloren, wenn das
   Handy die App mittendrin beendet. msg_id: Kommt nur die Antwort nicht an, geht das Paket noch einmal hinaus, der PC verwirft die Wiederholung. */
const marke = paket => paket.slice(0, 40);           // Anfang mit Zufallswert, je Paket verschieden
async function senden(nachricht, still) {
  if (still) { zeigeHaupt(); S.halteScroll = true; }      // Knopf gleich als erledigt zeigen, ein zweiter Tipp sendet nichts
  const paket = await zu(S.key, "eingang", S.geraet.id, enc.encode(JSON.stringify(Object.assign({msg_id: b64u(crypto.getRandomValues(new Uint8Array(12))), at: new Date().toISOString()}, nachricht))));
  await ausgang(L => L.includes(paket) ? L : [...L, paket]).catch(() => S.nurHier.push(paket));
  let r = await ausgangSenden();
  if (!S.raus.has(marke(paket)) && !r.fehler) r = await ausgangSenden();      // kam erst dazu, als der laufende Versand gerade endete
  const ok = S.raus.has(marke(paket)), e = r.fehler || new Error("Nicht gesendet.");
  if (ok) {
    if (!still) toast(nachricht.typ === "text" || nachricht.typ === "audio" ? (nachricht.projekt ? "Gesendet. work/place legt es in der Daily Note ab und überträgt es ins Projekt, sobald der PC läuft." : "Gesendet. work/place legt es in der Daily Note von heute ab, sobald der PC läuft.") : "Gesendet.");
  } else {
    if (e.status === 401 && S.sp) zeigeSperre("Bitte erneut entsperren.");
    toast(S.nurHier.includes(paket) ? "Der Speicher des Handys nimmt nichts mehr an. Lass die App offen, bis die Nachricht gesendet ist." :
      e.netz ? "Kein Netz. Liegt im Ausgang und geht raus, sobald Netz da ist." : e.status === 401 ? "Liegt im Ausgang und geht nach dem Entsperren raus." : e.message + " Liegt im Ausgang.", true);
  }
  if (S.sp) zeigeHaupt();
  return ok;
}
/* Ausgang der Reihe nach leeren, immer nur ein Durchgang zur Zeit */
function ausgangSenden() {
  return S.sendet = S.sendet || (async () => {
    const weiter = new Set(); let n = 0, fehler = null;
    for (;;) {
      const L = [...((await kv("ausgang").catch(() => null)) || []), ...S.nurHier], p = L.find(x => !weiter.has(marke(x)) && !S.raus.has(marke(x)));
      S.ausgang = L.filter(x => !S.raus.has(marke(x))).length;
      if (!p) break;
      try { await api("senden", {paket: p}); }
      catch (e) { fehler = e; if (e.status === 400 || e.status === 413) { weiter.add(marke(p)); continue; } break; }      // ein abgelehntes Paket hält die übrigen nicht auf
      S.raus.add(marke(p)); S.wartet++; n++;
      S.nurHier = S.nurHier.filter(x => x !== p);
      await ausgang(X => X.filter(x => !S.raus.has(marke(x)))).catch(() => {});
    }
    return {n, fehler};
  })().finally(() => { S.sendet = null; });
}
/* Neu gekoppelt, solange der alte Schlüssel noch da ist: Wartendes für die neue Kopplung verschlüsseln */
async function ausgangUmpacken(altKey, altId, key, id) {
  const neu = new Map();
  for (const p of [...((await kv("ausgang").catch(() => null)) || []), ...S.nurHier]) { try { neu.set(p, await zu(key, "eingang", id, await auf(altKey, "eingang", altId, p))); } catch (e) {} }
  if (neu.size) await ausgang(L => L.map(p => neu.get(p) || p)).catch(() => {});
  S.nurHier = S.nurHier.map(p => neu.get(p) || p);
}

/* ---------------------------------------------------------- Einsprechen (Ton aufnehmen, der PC verschriftet) */
async function aufnahme() {
  if (S.aufnahme) return stopp();
  stopReading();
  if (S.startet) return;             // Doppeltipp: das Mikrofon öffnet schon
  if (!navigator.mediaDevices || !window.MediaRecorder) return typeInstead("Aufnahme geht in diesem Browser nicht. Hier kannst du tippen oder die Diktiertaste der Tastatur nutzen.");
  S.startet = true;
  try {
    const strom = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true}});
    if (!S.sp) return strom.getTracks().forEach(t => t.stop());        // inzwischen gesperrt
    const typ = ["audio/mp4", "audio/webm;codecs=opus", "audio/webm", "audio/ogg"].find(t => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t)) || "";
    const rec = new MediaRecorder(strom, typ ? {mimeType: typ, audioBitsPerSecond: 48000} : undefined);
    const teile = [];
    rec.ondataavailable = e => { if (e.data && e.data.size) teile.push(e.data); };
    let fertig; const ende = new Promise(r => { fertig = r; });
    rec.onstop = async () => { try {
      strom.getTracks().forEach(t => t.stop());
      const a = S.aufnahme; S.aufnahme = null; clearInterval(a.uhr);
      S.zweck = null;
      const from = S.vonDort; S.vonDort = null;
      if (from) { S.tab = from.tab; S.nav = from.nav; }      // zurück zum Projekt, Kunden, Termin oder zur Person
      if (S.sp) { zeigeHaupt(); if (from) window.scrollTo(0, from.y); }        // gesperrt: nur noch senden
      if (a.abbruch) return;
      const blob = new Blob(teile, {type: rec.mimeType || typ || "audio/mp4"});
      if ((Date.now() - a.seit) < 1200 || blob.size < 800) return toast("Zu kurz. Halte den Knopf nicht, tipp einmal zum Start und einmal zum Ende.", true);
      toast("Verschlüssele und sende …");
      const ton = b64u(await blob.arrayBuffer());
      const z = a.zweck || {zweck: "diktat"};
      if (z.key) setFollowup(z.key, 1);
      await senden({typ: "audio", mime: blob.type, dauer: Math.round((Date.now() - a.seit) / 1000), ton, zweck: z.zweck, termin: z.termin, kunde: z.kunde, projekt: z.projekt, person: z.person});
    } finally { fertig(); } };
    S.aufnahme = {rec, fertig: ende, seit: Date.now(), zweck: S.zweck, uhr: setInterval(() => {
      const s = Math.floor((Date.now() - S.aufnahme.seit) / 1000);
      const el = $("#uhr"); if (el) el.textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
      if (s >= MAX_TON_S) stopp();
    }, 250)};
    rec.start(1000);
    zeigeHaupt();
    if (navigator.vibrate) navigator.vibrate(30);
  } catch (e) {
    typeInstead(e.name === "NotAllowedError" ? "Kein Zugriff aufs Mikrofon. Bitte in den Einstellungen des Handys erlauben. Hier kannst du tippen." : "Aufnahme nicht möglich: " + e.message);
  } finally { S.startet = false; }
}
function stopp(abbruch) { if (!S.aufnahme) return; S.aufnahme.abbruch = !!abbruch; try { S.aufnahme.rec.stop(); } catch (e) {} if (navigator.vibrate) navigator.vibrate([20, 40, 20]); }

/* ---------------------------------------------------------- Eintippen: ein Schreibfenster für alle Stellen
   Der Text geht denselben Weg wie ein eingesprochener. Zu jedem Projekt, Kunden, Termin und jeder Person gehört ein eigener Entwurf,
   damit Angefangenes nie bei jemand anderem landet. Entwürfe bleiben nur im Arbeitsspeicher. */
const draftKey = z => z.key ? "t:" + z.key : z.projekt ? "p:" + z.projekt : z.person ? "m:" + z.person + "|" + z.kunde : z.kunde ? "k:" + z.kunde : "frei";
const hasDraft = z => !!(z && (S.drafts[draftKey(z)] || "").trim());
function keepDraft() { const el = $("#text"); if (el) S.drafts[el.dataset.draft] = el.value; }
function write(z) { openPage("write", draftKey(z), {z}); $("#text").focus(); }
/* Ohne Mikrofon: dasselbe Ziel im Schreibfenster, „Zurück“ führt dorthin, wo man war */
function typeInstead(why) {
  const z = S.zweck || {zweck: "diktat"}, from = S.vonDort; S.zweck = S.vonDort = null;
  if (S.sp) { if (from) { S.tab = from.tab; S.nav = from.nav; zeigeHaupt(); window.scrollTo(0, from.y); } write(z); }
  toast(why, true);
}

/* ---------------------------------------------------------- Hauptansicht */
const SPERRE_MIN = 5;             // nach 5 Minuten im Hintergrund wieder Gesichtserkennung
const ZWECK = {      // chip: Abkürzung auf Heute und Auswahl im Schreibfenster
  diktat: {chip: "Alles", ablage: "Notiz, Aufgabe, Zusage, Termin oder Dokument: Die KI erkennt es selbst. Dein Text steht wörtlich in der Daily Note von heute."},
  notiz: {ablage: "Landet in der Daily Note von heute. Die KI ordnet sie als Gespräch ein und überträgt sie ins Projekt."},
  auftrag: {chip: "Dokument beauftragen", unter: "z. B. Präsentation für Kunde X zum Thema Y", ablage: "Die KI baut das Dokument am PC. Du siehst unter „Vom PC“, wenn es fertig ist."},
  merken: {chip: "Merk dir", unter: "Regel, Vorliebe oder Schreibweise", ablage: "work/place merkt es sich für alle künftigen Aufträge."},
  abschluss: {chip: "Tag abschließen", unter: "Was war heute, was bleibt offen?", ablage: "Landet als Tagesabschluss in der Daily Note von heute."}
};
const purposes = () => ["auftrag", "merken", ...(new Date().getHours() >= 15 ? ["abschluss"] : [])];
/* Einsprechen und Eintippen stehen überall nebeneinander, nur als Symbole. to: Ziel in data-Angaben, cls: Aussehen, name: fürs Vorlesen der Bedienhilfen */
function talk(to, cls, name) {
  const data = Object.entries(to).map(([k, v]) => `data-${k}="${esc(v)}"`).join(" "), what = name ? `Notiz zu ${name} ` : "", draft = hasDraft(zweckSetzen({dataset: to}));
  return `<button class="${cls}" data-act="zweck" ${data} aria-label="${esc(cap(what + "einsprechen"))}">${IC.mic}</button>
    <button class="${cls}${draft ? " draft" : ""}" data-act="write" ${data} aria-label="${esc(cap(what + "eintippen") + (draft ? ", angefangener Text" : ""))}">${IC.pen}</button>`;
}
const heuteIso = () => { const d = new Date(); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); };
const jetztIso = () => heuteIso() + "T" + String(new Date().getHours()).padStart(2, "0") + ":" + String(new Date().getMinutes()).padStart(2, "0");
const tagLang = iso => { const t = tagName(iso); const d = new Date(String(iso).slice(0, 10) + "T12:00:00"); return t === "heute" || t === "morgen" ? t[0].toUpperCase() + t.slice(1) + ", " + WT[d.getDay()] + " " + d.getDate() + "." + (d.getMonth() + 1) + "." : WT[d.getDay()] + " " + d.getDate() + "." + (d.getMonth() + 1) + "."; };
const dayMonth = iso => { const d = new Date(String(iso).slice(0, 10) + "T12:00:00"); return d.getDate() + ". " + d.toLocaleDateString("de-DE", {month: "long"}); };
const cap = t => t[0].toUpperCase() + t.slice(1);
const near = iso => /^(heute|morgen|gestern)$/.test(tagName(iso));
const dayWord = iso => near(iso) ? tagName(iso) : "am " + dayMonth(iso);            // „morgen“ oder „am 12. Januar“
const daysAgo = iso => Math.round((new Date(heuteIso() + "T12:00:00") - new Date(String(iso).slice(0, 10) + "T12:00:00")) / 864e5);
const inDays = n => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() + n); return d.toLocaleDateString("sv-SE"); };

function alleTermine(sp) { const L = []; (sp.tage || []).forEach(t => (t.termine || []).forEach(e => L.push(e))); if (sp.naechstes && !L.some(e => e.key === sp.naechstes.key)) L.push(sp.naechstes); return L; }
function terminZu(key) { return alleTermine(S.sp || {}).find(e => e.key === key); }
/* Gerade vorbei: Was wurde besprochen? Bis 3 Stunden danach, nach „Später“ in einer Stunde noch einmal. Beantwortet ist die Frage mit einer
   Notiz oder „Nicht nötig“. Das merkt sich nur dieses Handy, nur für heute und mit dem Geräteschlüssel verschlüsselt. */
const FOLLOW_MIN = 180, LATER_MIN = 60;
function followUp(sp) {
  const day = (sp.tage || [])[0], now = Date.now();
  if (!day || day.datum !== heuteIso()) return null;
  return (day.termine || []).filter(e => {
    const over = now - new Date(e.end || "").getTime(), mark = (S.followups || {})[e.key];
    if (!(over >= 0) || e.notiert || mark === 1 || e.art === "priv" || !(e.art === "prep" || e.projekt || (e.personen || []).length)) return false;
    return mark ? now >= mark : over <= FOLLOW_MIN * 60e3;
  }).pop() || null;
}
async function loadFollowups() {
  if (S.followups) return;
  let x = null;
  try { const blob = await kv("followups"); x = blob && JSON.parse(dec.decode(await auf(S.key, "followups", S.geraet.id, blob))); } catch (e) {}      // nicht lesbar: dann fragt das Handy noch einmal
  S.followups = x && x.day === heuteIso() ? x.marks : {};
}
async function setFollowup(key, mark) {
  const keys = new Set(alleTermine(S.sp || {}).filter(e => e.start.slice(0, 10) === heuteIso()).map(e => e.key));
  S.followups = Object.fromEntries(Object.entries({...S.followups, [key]: mark}).filter(([k]) => k === key || keys.has(k)));
  try { await kv("followups", await zu(S.key, "followups", S.geraet.id, enc.encode(JSON.stringify({day: heuteIso(), marks: S.followups})))); } catch (e) {}
}
function followCard(sp) {
  const e = S.aufnahme ? null : followUp(sp); if (!e) return "";
  return `<section class="karte follow"><div class="klein blau-t">Gerade vorbei</div><h1 class="termin-titel">${esc(e.titel)}</h1>
    <p class="mute">Was wurde besprochen? Die Notiz landet ${e.projekt ? "beim Projekt und beim Termin" : "beim Termin"}.</p>
    <div class="knoepfe icons">${talk({zweck: "notiz", key: e.key}, "knopf primaer", e.titel)}</div>
    <div class="knoepfe two"><button class="knopf" data-act="follow" data-mode="later" data-key="${esc(e.key)}">Später</button><button class="knopf" data-act="follow" data-mode="no" data-key="${esc(e.key)}">Nicht nötig</button></div></section>`;
}
const terminDaten = e => ({titel: e.titel, start: e.start, projekt: e.projekt || "", kunde: e.kunde || "", personen: e.personen || []});

function statusZeile(sp) {
  const aus = S.ausgang ? ` · ${S.ausgang} im Ausgang` : "";
  const t = !sp.stand ? "" : tagName(sp.stand) === "heute" ? hm(sp.stand) : tagName(sp.stand) + " " + hm(sp.stand);
  if (S.offline) return `<span class="punkt gelb"></span>Ohne Netz${t ? " · Stand " + esc(t) : ""}${aus}`;
  if (!sp.stand) return `<span class="punkt grau"></span>Wartet auf den ersten Abgleich vom PC`;
  const alt = (Date.now() - new Date(sp.stand).getTime()) / 60000;
  const w = S.wartet ? ` · ${S.wartet} ${S.wartet === 1 ? "wartet" : "warten"} auf den PC${aus}` : aus;
  return alt < 20 ? `<span class="punkt gruen"></span>Stand ${esc(t)} · PC aktiv${w}` : `<span class="punkt gelb"></span>Stand ${esc(t)} · PC aus${w}`;
}

function terminZeile(e, mitTag) {
  const jetzt = jetztIso(), vorbei = e.end && e.end < jetzt, laeuft = e.start <= jetzt && (!e.end || e.end > jetzt);
  return `<li><button class="zeile${vorbei ? " vorbei" : ""}${laeuft ? " jetzt" : ""}" data-act="blatt" data-art="termin" data-id="${esc(e.key)}">
    <span class="zeit">${mitTag ? esc(tagName(e.start)) + " " : ""}${esc(hm(e.start))}${e.end ? `<small>${esc(hm(e.end))}</small>` : ""}</span>
    <span class="was"><b>${esc(e.titel)}</b>${e.kunde || e.ort ? `<span class="mute">${esc([e.kunde, e.ort].filter(Boolean).join(" · "))}</span>` : ""}
      ${laeuft ? `<span class="marke-klein blau">läuft</span>` : e.vorbereitet ? `<span class="marke-klein gruen">Vorbereitung bereit</span>` : ""}</span>
    <span class="pfeil" aria-hidden="true">›</span></button></li>`;
}

/* Der Zeileninhalt gehört zur Kennung: Rückt eine andere Aufgabe in dieselbe Zeile, ist sie offen */
const hakenKey = (art, x, i) => art + ":" + (x.ref ? x.ref.path + ":" + x.ref.line + ":" + (x.ref.raw || "") : i);
function haken(x, i, art, project) {
  const k = hakenKey(art, x, i), of = project ? ` data-projekt="${esc(project)}"` : "";
  const done = S.gesendet[k], due = x.warn ? (x.tag < heuteIso() ? "Frist vorbei" : "heute fällig") : x.tag ? (near(x.tag) ? tagName(x.tag) : "bis " + dayMonth(x.tag)) : "ohne Datum";
  return `<li class="haken${done ? " erledigt" : ""}"><button class="box" data-act="erledigt" data-art="${art}" data-i="${i}"${of} aria-label="Erledigt" ${done ? "disabled" : ""}>${done ? "✓" : ""}</button>
    <span class="htext">${esc(x.text)}${x.projekt ? `<span class="mute"> · ${esc(x.projekt)}</span>` : ""}${x.faellig ? `<span class="mute"> · bis ${esc(tagName(x.faellig))}</span>` : ""}${x.person ? `<span class="mute"> · an ${esc(x.person)}</span>` : ""}${project ? `<span class="sub ${x.warn ? "warn" : "mute"}">${esc(due)}</span>` : ""}
    ${art === "aufgabe" && !project && !done ? `<span class="spaeter"><button class="link klein" data-act="schieben" data-i="${i}" data-ziel="tomorrow">Morgen</button><button class="link klein" data-act="schieben" data-i="${i}" data-ziel="next">Nächste Woche</button></span>` : ""}</span></li>`;
}

function sprechKnopf() {
  const a = S.aufnahme;
  if (!a) return `<div class="talk">${talk({zweck: "diktat"}, "talk-btn")}</div><p class="ablage">${esc(ZWECK.diktat.ablage)}</p>`;
  const label = a.zweck && a.zweck.label;
  return `<button class="sprechen an" data-act="aufnahme" aria-label="Aufnahme beenden und senden">
    <span class="mikro" aria-hidden="true"></span><span class="wort">Fertig, senden</span>
    <span class="uhr" id="uhr">0:00</span>${label ? `<span class="unter weiss">${esc(label)}</span>` : ""}
  </button><button class="link mitte-text" data-act="abbrechen">Aufnahme verwerfen</button>`;
}

function schnell() {
  return S.aufnahme ? "" : `<div class="chips">${purposes().map(k => `<button class="chip" data-act="zweck" data-zweck="${k}">${ZWECK[k].chip}</button>`).join("")}</div>`;
}

function writePage({z, id}) {
  const Z = ZWECK[z.zweck], pick = z.zweck === "notiz" ? "" : `<div class="chips" role="group" aria-label="Was soll daraus werden?">${[...new Set(["diktat", ...purposes(), z.zweck])].map(k =>
    `<button class="chip${k === z.zweck ? " an" : ""}" aria-pressed="${k === z.zweck}" data-act="purpose" data-zweck="${k}">${ZWECK[k].chip}</button>`).join("")}</div>`;
  return `${backBar()}<h1 class="termin-titel">${esc(z.label || "Eintippen")}</h1>${pick}
    <textarea id="text" data-draft="${esc(id)}" rows="7" aria-label="${esc(z.label || "Dein Text")}" placeholder="${esc(Z.unter || "Tippen oder die Diktiertaste der Tastatur nutzen")}"></textarea>
    <button class="gross" data-act="text">Senden</button><p class="ablage">${esc(Z.ablage)}</p>`;
}

function hinweisKarte(h) {
  if (!h || h.erledigt || S.gesendet["h:" + h.k]) return "";
  return `<h2>Daran hast du noch nicht gedacht</h2><section class="karte hinweis"><div class="titel">${esc(h.t)}</div>${h.b ? `<div class="mute">${esc(h.b)}</div>` : ""}
    <div class="knoepfe">${h.aufgabe ? `<button class="knopf primaer" data-act="hinweis" data-mode="task">Aufgabe: ${esc(h.aufgabe.length > 30 ? h.aufgabe.slice(0, 29) + "…" : h.aufgabe)}</button>` : ""}
    <button class="knopf" data-act="hinweis" data-mode="later">Später</button><button class="knopf" data-act="hinweis" data-mode="ok">Passt so</button></div></section>`;
}

/* ---------------------------------------------------------- Vorschläge: Art, Folge und Knopf in klaren Worten */
const TASK = "Als Aufgabe speichern";
const VART = {      // Art: [Überschrift, Knopf, was dann passiert]
  "quelle:news": ["Neue News-Quelle", "Als Quelle aufnehmen", "work/place liest diese Quelle dann regelmäßig. Neue Meldungen stehen unter Horizont."],
  "quelle:event": ["Neuer Event-Kalender", "Kalender aufnehmen", "Die Veranstaltungen aus diesem Kalender stehen dann unter Horizont."],
  "quelle:thema": ["Neues Thema", "Thema aufnehmen", "work/place achtet bei News und Events dann auch auf dieses Thema."],
  chance: ["Mögliche Chance aus den News", TASK, "work/place legt diese Aufgabe an:"],
  vorlauf: ["Thema im Kommen", TASK, "work/place legt diese Aufgabe an:"],
  aufgabe: ["Aufgabe", TASK, "work/place legt diese Aufgabe an:"],
  regel: ["Soll ich mir das merken?", "Merken", "Gilt danach für alle künftigen Aufträge an die KI."],
  kapazitaet: ["Zeit für Fristen", "Zeit blocken", "work/place trägt die Schreibzeit in seinen Kalender ein."],
  sicherung: ["Alte Sicherungen", "Aussortieren", "Die alten Sicherungen wandern in den Unterordner „Aussortiert“. Gelöscht wird nichts."],
  region: ["Bundesland einer Organisation", "Eintragen", "Das Bundesland steht danach bei der Organisation."],
  angabe: ["Kontakt ergänzen", "Eintragen", "Die Angabe steht danach beim Kontakt."],
  kontakt: ["Kontakt ergänzen", "Eintragen", "Die Angaben stehen danach beim Kontakt."],
  stamm: ["Kontakt ergänzen", "Eintragen", "Die Angaben stehen danach beim Kontakt."]
};
const vart = v => VART[v.art + ":" + v.typ] || VART[v.art] || ["Vorschlag", "Übernehmen", "work/place setzt den Vorschlag um."];
const sicher = u => /^https?:\/\/[^\s]+$/.test(u || "") ? u : "";
const lesen = (u, wort) => sicher(u) ? `<a class="knopf" href="${esc(u)}" target="_blank" rel="noopener noreferrer">${wort || "Im Original lesen"}</a>` : "";
const vsKnopf = (v, mode, wort, kl) => `<button class="${kl}" data-act="vorschlag" data-id="${esc(v.id)}" data-mode="${mode}">${esc(wort)}</button>`;
const vsOffen = sp => (sp.vorschlaege || []).filter(v => !S.gesendet["v:" + v.id]);

function vorschlagKarte(v) {
  const [kopf, knopf] = vart(v), auf = S.menu === v.id;
  return `<section class="karte vs">
    <button class="karten-knopf" data-act="blatt" data-art="vorschlag" data-id="${esc(v.id)}"><span class="marke-klein blau">${esc(kopf)}</span>
      <div class="titel">${esc(v.titel)}</div>${v.beleg ? `<div class="klein mute zwei">${esc(v.beleg)}</div>` : ""}</button>
    <div class="knoepfe">${vsKnopf(v, "ok", knopf, "knopf primaer")}<button class="knopf punkte" data-act="menu" data-id="${esc(v.id)}" aria-expanded="${auf}" aria-label="Weitere Möglichkeiten"><i></i><i></i><i></i></button></div>
    ${auf ? `<div class="menue"><button data-act="blatt" data-art="vorschlag" data-id="${esc(v.id)}">Einzelheiten lesen</button>
      ${knopf === TASK ? "" : vsKnopf(v, "task", TASK, "")}${vsKnopf(v, "no", "Verwerfen, kommt nicht wieder", "weg")}</div>` : ""}</section>`;
}
function vorschlagListe(sp) {
  const L = vsOffen(sp), mehr = sp.vorschlaege_mehr || 0;
  if (!L.length) return "";
  if (!(sp.v >= 4)) return `<h2>Vorschläge</h2><section class="karte"><p class="mute">Vorschläge brauchen work/place 2.19.0 am PC. Bitte dort das Update laden.</p></section>`;      // ältere Fassungen verstehen „Als Aufgabe speichern“ als Ablehnung
  return `<h2>Vorschläge von work/place</h2>${L.map(vorschlagKarte).join("")}${mehr ? `<p class="klein mute rand">${mehr === 1 ? "1 weiterer Vorschlag wartet" : mehr + " weitere Vorschläge warten"}.</p>` : ""}`;
}
const TABS = {heute: "Heute", woche: "Woche", projekte: "Projekte", kunden: "Kunden", horizont: "Horizont"};
const backBar = (slot = "") => `<div class="bar"><button class="link zurueck" data-act="zurueck">‹ ${S.nav.length > 1 ? "Zurück" : S.tab === "kunden" && S.kt === "personen" ? "Personen" : TABS[S.tab || "heute"]}</button>${slot}</div>`;
function ansichtVorschlag(v) {
  if (!v) return `${backBar()}<section class="karte"><p class="mute">Dieser Vorschlag ist erledigt.</p></section>`;
  const [kopf, knopf, folge] = vart(v);
  return `${backBar()}
  <section class="karte"><span class="marke-klein blau">${esc(kopf)}</span><h1 class="termin-titel">${esc(v.titel)}</h1>
    ${v.worum ? `<p>${esc(v.worum)}</p>` : ""}${v.beleg ? `<p class="${v.worum ? "mute klein" : ""}">${esc(v.beleg)}</p>` : ""}
    ${v.quelle ? `<p class="mute klein">Gefunden über: ${esc(v.quelle)}</p>` : ""}
    ${sicher(v.link) ? `<div class="knoepfe">${lesen(v.link, v.art === "chance" ? "Im Original lesen" : "Quelle ansehen")}</div>` : ""}</section>
  <h2>Was passiert bei „${esc(knopf)}“</h2>
  <section class="karte"><p>${esc(folge)}</p>${v.text ? `<p><b>${esc(v.text)}</b></p>` : ""}
    <div class="knoepfe">${vsKnopf(v, "ok", knopf, "knopf primaer")}${knopf === TASK ? "" : vsKnopf(v, "task", TASK, "knopf")}${vsKnopf(v, "no", "Verwerfen", "knopf weg")}</div>
    <p class="mute klein">„Verwerfen“ löscht den Vorschlag, er kommt nicht wieder. Mit „Zurück“ bleibt er offen.</p></section>`;
}

/* ---------------------------------------------------------- Horizont: News und Events als Ausschnitt */
const EVWORT = {interessant: "Interessant", dabei: "Dabei", vortrag: "Vortrag", geplant: "Geplant"};
const FORMAT = {online: "Online", vorort: "Vor Ort", hybrid: "Hybrid"};
const datum = iso => { const d = new Date(String(iso).slice(0, 10) + "T12:00:00"); return WT[d.getDay()] + " " + d.getDate() + "." + (d.getMonth() + 1) + "." + (d.getFullYear() !== new Date().getFullYear() ? d.getFullYear() : ""); };
const evWann = e => e.offen ? new Date(e.von + "T12:00:00").toLocaleDateString("de-DE", {month: "long", year: "numeric"}) + ", Tag offen" : datum(e.von) + (e.bis && e.bis !== e.von ? " bis " + datum(e.bis) : "") + (e.zeit ? ", " + e.zeit : "");
const evStatus = e => S.gesendet["e:" + e.id] !== undefined ? S.gesendet["e:" + e.id] : e.status;
const horizont = (art, id) => ((S.sp && S.sp.horizont || {})[art === "news" ? "news" : "events"] || []).find(x => x.id === id);
const blattZeile = (art, x, oben, unten, marke) => `<li><button class="zeile" data-act="blatt" data-art="${art}" data-id="${esc(x.id)}"><span class="was"><span class="mute">${esc(oben)}</span><b>${esc(x.titel)}</b>${unten ? `<span class="mute">${esc(unten)}</span>` : ""}${marke ? `<span class="marke-klein gruen">${esc(marke)}</span>` : ""}</span><span class="pfeil" aria-hidden="true">›</span></button></li>`;

function ansichtHorizont(sp) {
  const h = sp.horizont, teil = S.hz || "news";
  const oben = `<div class="seg" role="group" aria-label="News oder Events">${[["news", "News"], ["events", "Events"]].map(([k, l]) => `<button class="${teil === k ? "an" : ""}" aria-pressed="${teil === k}" data-act="hz" data-hz="${k}">${l}</button>`).join("")}</div>`;
  if (!h) return `${oben}<section class="karte"><p class="mute">News und Events kommen mit dem nächsten Abgleich vom PC (ab work/place 2.19.0).</p></section>`;
  const rest = n => n ? `<p class="klein mute rand">${n} weitere stehen am PC unter Horizont.</p>` : "";
  if (teil === "news") {
    const nur = S.nurKunden, L = (h.news || []).filter(n => !nur || (n.kunden || []).length);
    const filter = `<div class="chips">${[["", "Alle"], ["1", "Nur zu Kunden"]].map(([k, l]) => `<button class="chip${!!nur === !!k ? " an" : ""}" aria-pressed="${!!nur === !!k}" data-act="nurKunden" data-k="${k}">${l}</button>`).join("")}</div>`;
    return `${oben}<p class="klein mute rand">Meldungen der letzten ${h.tage || 14} Tage zu deinen Kunden und Themen.</p>${filter}${L.length ? `<section class="karte eng"><ul class="termine">${L.map(n =>
      blattZeile("news", n, tagName(n.datum) + (n.quelle ? " · " + n.quelle : ""), [...(n.kunden || []), ...(n.themen || [])].slice(0, 3).join(", "))).join("")}</ul></section>${rest(h.news_mehr)}` : `<section class="karte"><p class="mute">${nur ? "Keine Meldungen zu deinen Kunden." : "Keine neuen Meldungen."}</p></section>`}`;
  }
  const L = (h.events || []).filter(e => evStatus(e) !== "nein");
  return `${oben}<p class="klein mute rand">Veranstaltungen der nächsten zwei Monate.</p>${L.length ? `<section class="karte eng"><ul class="termine">${L.map(e => blattZeile("event", e, evWann(e), e.ort, EVWORT[evStatus(e)])).join("")}</ul></section>${rest(h.events_mehr)}` : `<section class="karte"><p class="mute">Keine Veranstaltungen in den nächsten zwei Monaten.</p></section>`}`;
}
const hzKnopf = (art, x, op, wort, kl, st) => { const k = art + ":" + op + ":" + x.id, fertig = op !== "status" && S.gesendet[k];
  return `<button class="knopf${kl ? " " + kl : ""}" data-act="hzTun" data-art="${art}" data-id="${esc(x.id)}" data-op="${op}"${st !== undefined ? ` data-status="${st}"` : ""}${fertig ? " disabled" : ""}>${fertig ? "✓ " : ""}${esc(wort)}</button>`; };
function ansichtNews(n) {
  if (!n) return `${backBar()}<section class="karte"><p class="mute">Diese Meldung ist älter als zwei Wochen und steht nur noch am PC.</p></section>`;
  const passt = [...(n.kunden || []), ...(n.themen || [])];
  return `${backBar()}
  <section class="karte"><div class="klein mute">${esc([datum(n.datum), n.quelle].filter(Boolean).join(" · "))}</div><h1 class="termin-titel">${esc(n.titel)}</h1>
    ${n.text ? `<p>${esc(n.text)}</p>` : ""}${passt.length ? `<p class="mute klein">Passt zu: ${esc(passt.join(", "))}</p>` : ""}
    <div class="knoepfe">${lesen(n.link).replace('class="knopf"', 'class="knopf primaer"')}${hzKnopf("news", n, "task", TASK)}${hzKnopf("news", n, "keep", "In der Inbox merken")}</div></section>`;
}
function ansichtEvent(e) {
  if (!e) return `${backBar()}<section class="karte"><p class="mute">Diese Veranstaltung steht nicht mehr in der Liste.</p></section>`;
  const st = evStatus(e), wahl = (s, w) => hzKnopf("event", e, "status", (st === s ? "✓ " : "") + w, st === s ? "an" : "", st === s && s !== "nein" ? "" : s);
  return `${backBar()}
  <section class="karte"><div class="klein mute">${esc(evWann(e))}</div><h1 class="termin-titel">${esc(e.titel)}</h1>
    ${e.ort || e.format ? `<div>${esc([e.ort, FORMAT[e.format]].filter(Boolean).join(" · "))}</div>` : ""}${e.veranstalter ? `<div class="mute klein">${esc(e.veranstalter)}</div>` : ""}
    ${e.text ? `<p>${esc(e.text)}</p>` : ""}${(e.themen || []).length ? `<p class="mute klein">Passt zu: ${esc(e.themen.join(", "))}</p>` : ""}
    <div class="knoepfe">${wahl("interessant", "Interessant")}${wahl("dabei", "Dabei")}${wahl("nein", "Ausblenden")}</div>
    <div class="knoepfe">${lesen(e.link, "Seite öffnen")}${hzKnopf("event", e, "task", TASK)}</div></section>`;
}
function ansichtBlatt(b, sp) {
  const {art, id} = b;
  return art === "vorschlag" ? ansichtVorschlag(vsOffen(sp).find(v => v.id === id)) : art === "news" ? ansichtNews(horizont("news", id)) : art === "event" ? ansichtEvent(horizont("event", id))
    : art === "person" ? ansichtPerson(personOffen()) : art === "projekt" ? projectPage(project(id)) : art === "kunde" ? clientPage(client(id)) : art === "suche" ? searchPage() : art === "write" ? writePage(b) : ansichtTermin(terminZu(id), sp);
}

function ansichtHeute(sp) {
  const n = sp.naechstes;
  const t0 = (sp.tage || [])[0], heute = t0 && t0.datum === heuteIso() ? t0 : null;
  return `${followCard(sp)}${sprechKnopf()}${schnell()}
  ${sp.leer ? `<section class="karte"><p>Gekoppelt. Sobald work/place auf dem PC läuft, erscheint hier dein Tag.</p></section>` : ""}
  ${(sp.wichtig || []).length ? `<h2>Jetzt wichtig</h2><section class="karte"><ul class="liste">${sp.wichtig.map(t => `<li>${esc(t)}</li>`).join("")}</ul></section>` : ""}
  ${n ? `<h2>Als Nächstes</h2><section class="karte">
    <button class="karten-knopf" data-act="blatt" data-art="termin" data-id="${esc(n.key || "")}"><div class="next-time">${esc(hm(n.start))} <small>${esc(tagName(n.start) === "heute" ? "" : tagName(n.start) + " ")}bis ${esc(hm(n.end))}</small></div><div class="titel">${esc(n.titel)}</div>
    ${n.kunde || n.ort ? `<div class="mute">${esc([n.kunde, n.ort].filter(Boolean).join(" · "))}</div>` : ""}
    ${(n.personen || []).length ? `<div class="mute">Mit: ${esc(n.personen.join(", "))}</div>` : ""}
    ${(n.punkte || []).length ? `<ul class="liste">${n.punkte.map(t => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}
    <div class="klein blau-t">Details, Vorbereitung und Personen ›</div></button>
    ${n.vorbereitet ? `<div class="klein gruen-t">Vorbereitung liegt bereit</div>` : n.vorbereitbar ? (S.gesendet["prep:" + n.start] ? `<div class="klein">Vorbereitung angefragt</div>` : `<div class="knoepfe"><button class="knopf primaer" data-act="vorbereiten" data-key="${esc(n.key || "")}">Vorbereitung bauen</button></div>`) : ""}
  </section>` : ""}
  ${hinweisKarte(sp.hinweis)}
  ${heute && (heute.termine || []).length ? `<h2>Dein Tag</h2><section class="karte eng"><ul class="termine">${heute.termine.map(e => terminZeile(e)).join("")}</ul></section>` : ""}
  ${vorschlagListe(sp)}
  ${(sp.aufgaben || []).length ? `<h2>Aufgaben heute</h2><section class="karte"><ul class="liste ohne">${sp.aufgaben.map((x, i) => haken(x, i, "aufgabe")).join("")}</ul></section>` : ""}
  ${(sp.fristen || []).length ? `<h2>Zusagen und Fristen</h2><section class="karte"><ul class="liste ohne">${sp.fristen.map((x, i) => haken(x, i, "zusage")).join("")}</ul></section>` : ""}
  ${(sp.laeuft || []).length || (sp.fertig || []).length || (sp.log || []).length ? `<h2>Vom PC</h2><section class="karte"><ul class="liste klein">
    ${(sp.laeuft || []).map(t => `<li><span class="marke-klein blau">läuft</span> ${esc(t)}</li>`).join("")}
    ${(sp.fertig || []).map(x => `<li><span class="mute">${esc(hm(x.at))}</span> ${esc(x.text)}</li>`).join("")}
    ${(sp.log || []).map(x => `<li><span class="mute">${esc(tagName(x.at) === "heute" ? hm(x.at) : tagName(x.at))}</span> ${esc(x.text)}</li>`).join("")}</ul></section>` : ""}`;
}

function ansichtWoche(sp) {
  const T = sp.tage || [];
  if (!T.length) return `<section class="karte"><p class="mute">In den nächsten sieben Tagen stehen keine Termine an.</p></section>`;
  return T.map(t => `<h2>${esc(tagLang(t.datum))}</h2><section class="karte eng">
    ${(t.termine || []).length ? `<ul class="termine">${t.termine.map(e => terminZeile(e)).join("")}</ul>` : ""}
    ${(t.fristen || []).length ? `<ul class="liste klein fristen">${t.fristen.map(f => `<li><span class="marke-klein gelb">Frist</span> ${esc(f.text)}${f.person ? `<span class="mute"> · an ${esc(f.person)}</span>` : ""}</li>`).join("")}</ul>` : ""}
  </section>`).join("");
}

const telLink = t => "tel:" + String(t).replace(/\(0\)/g, "").replace(/[^\d+*#]/g, "");
/* Gleicher Name in mehreren Organisationen: die passende Person, ohne Treffer lieber keine als die falsche */
function personZu(name, org) {
  const L = (S.sp && S.sp.personen || []).map((p, i) => [p, i]).filter(([p]) => p.name === name);
  const x = L.length > 1 ? L.find(([p]) => org && (p.orgs || []).includes(org)) : L[0];
  return x ? x[1] : -1;
}
const personKey = p => p.name + "|" + ((p.orgs || [])[0] || "");      // gleiche Namen in zwei Organisationen bleiben getrennt
const topPage = () => S.nav[S.nav.length - 1] || null;
const personOffen = () => { const b = topPage(); return b && b.art === "person" ? (S.sp && S.sp.personen || []).find(p => personKey(p) === b.id) : null; };
const personName = (name, org) => { const i = personZu(name, org); return i < 0 ? esc(name) : `<button class="link name-link" data-act="person" data-i="${i}">${esc(name)}</button>`; };
const falten = s => String(s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ß/g, "ss");

function umschalter() {
  return `<div class="seg" role="group" aria-label="Kunden oder Personen">${[["kunden", "Kunden"], ["personen", "Personen"]].map(([k, l]) =>
    `<button class="${(S.kt || "kunden") === k ? "an" : ""}" aria-pressed="${(S.kt || "kunden") === k}" data-act="kt" data-kt="${k}">${l}</button>`).join("")}</div>`;
}
const matcher = text => { const q = falten(text).split(/\s+/).filter(Boolean); return parts => { const t = falten(parts.join(" ")); return q.every(w => t.includes(w)); }; };
const mailLink = m => "mailto:" + encodeURIComponent(m).replace(/%40/g, "@");
const personRow = (p, i) => `<li class="pz"><button class="zeile" data-act="person" data-i="${i}"><span class="was"><b>${esc(p.name)}</b><span class="mute">${esc([p.funktion, (p.orgs || [])[0]].filter(Boolean).join(" · "))}</span></span></button>
      ${p.tel ? `<a class="rund" href="${esc(telLink(p.tel))}" aria-label="${esc(p.name)} anrufen">${IC.tel}</a>` : ""}${p.mail ? `<a class="rund" href="${esc(mailLink(p.mail))}" aria-label="${esc(p.name)} schreiben">${IC.mail}</a>` : ""}</li>`;
const personMatch = (p, hit) => hit([p.name, p.funktion, (p.orgs || []).join(" ")]);
function personenListe(sp) {
  const hit = matcher(S.suche), all = !String(S.suche || "").trim(), L = (sp.personen || []).map((p, i) => [p, i]).filter(([p]) => personMatch(p, hit));
  if (!L.length) return `<section class="karte"><p class="mute">Keine Person gefunden.</p></section>`;
  let bst = "";
  return `<section class="karte eng"><ul class="termine personen">${L.map(([p, i]) => {
    const b = falten(p.name)[0].toUpperCase(), kopf = all && b !== bst ? `<li class="bst" aria-hidden="true">${esc(b)}</li>` : ""; bst = b;
    return kopf + personRow(p, i); }).join("")}</ul></section>`;
}
const IC = {tel: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 4h3l1.5 4-2 1.5a11 11 0 0 0 5.5 5.5l1.5-2 4 1.5v3a2 2 0 0 1-2.2 2A16 16 0 0 1 4.5 6.2 2 2 0 0 1 6.5 4z"/></svg>',
  mail: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="5.5" width="17" height="13" rx="2"/><path d="M4 7l8 6 8-6"/></svg>',
  search: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6"/><path d="M15.5 15.5L20 20"/></svg>',
  mic: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3.5" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/></svg>',
  pen: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.5 19.5l1-4.2L16.3 4.5a1.8 1.8 0 0 1 2.5 0l.7.7a1.8 1.8 0 0 1 0 2.5L8.7 18.5zM14 6.8l3.2 3.2"/></svg>',
  play: '<svg class="fill" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z"/></svg>', stop: '<svg class="fill" viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="1.5"/></svg>',
  star: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4l2.4 5 5.6.7-4.1 3.8 1.1 5.5-5-2.7-5 2.7 1.1-5.5L4 9.7l5.6-.7z"/></svg>', down: '<svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9.5l6 6 6-6"/></svg>'};
function ansichtPersonen(sp) {
  if (sp.personen_an === false) return `${umschalter()}<section class="karte"><p class="mute">Personen aufs Handy ist am PC ausgeschaltet (Einstellungen › Handy).</p></section>`;
  if (!(sp.personen || []).length) return `${umschalter()}<section class="karte"><p class="mute">${sp.personen ? "Noch keine Kontakte angelegt." : "Die Personen kommen mit dem nächsten Abgleich vom PC (ab work/place 2.0.90)."}</p></section>`;
  return `${umschalter()}<input id="psuche" type="search" placeholder="Name, Organisation oder Funktion" aria-label="Personen suchen" autocomplete="off" autocorrect="off" spellcheck="false" value="${esc(S.suche || "")}">
    <div id="pliste">${personenListe(sp)}</div>`;
}
function ansichtPerson(p) {
  if (!p) return `${backBar()}<section class="karte"><p class="mute">Diese Person gibt es nicht mehr.</p></section>`;
  return `${backBar()}
  <section class="karte"><h1 class="termin-titel">${esc(p.name)}</h1>
    ${p.funktion ? `<div>${esc(p.funktion)}</div>` : ""}${(p.orgs || []).length ? `<div class="mute">${esc(p.orgs.join(" · "))}</div>` : ""}
    <div class="knoepfe icons">${talk({zweck: "notiz", person: 1}, "knopf primaer", p.name)}</div>
  </section>
  <section class="karte eng"><ul class="termine kontakt">
    ${p.tel ? `<li><a class="zeile" href="${esc(telLink(p.tel))}">${IC.tel}<span class="was"><b>${esc(p.tel)}</b><span class="mute">Anrufen</span></span></a></li>` : ""}
    ${p.mail ? `<li><a class="zeile" href="${esc(mailLink(p.mail))}">${IC.mail}<span class="was"><b>${esc(p.mail)}</b><span class="mute">E-Mail schreiben</span></span></a></li>` : ""}
    ${!p.tel && !p.mail ? `<li class="leer mute">Telefon und E-Mail sind noch nicht eingetragen. Das geht am PC unter Kontakte.</li>` : ""}
  </ul></section>
  ${p.zuletzt || (p.projekte || []).length ? `<section class="karte"><ul class="fakten klein erst">
    ${p.zuletzt ? `<li><span class="mute">Letzter Kontakt</span> ${esc(tagName(p.zuletzt))}${p.zuletzt.slice(0, 4) !== heuteIso().slice(0, 4) ? esc(p.zuletzt.slice(0, 4)) : ""}</li>` : ""}
    ${(p.projekte || []).length ? `<li><span class="mute">Projekte</span> <span>${p.projekte.map(projectName).join("<br>")}</span></li>` : ""}</ul></section>` : ""}
  ${(p.zusagen || []).length ? `<h2>Offene Zusagen</h2><section class="karte"><ul class="liste">${p.zusagen.map(z => `<li>${z.mine ? "Du hast zugesagt: " : "Erwartest du: "}${esc(z.text)}${z.faellig ? " · bis " + esc(tagName(z.faellig)) : ""}</li>`).join("")}</ul></section>` : ""}`;
}

/* ---------------------------------------------------------- Projekte und Kunden (ab 2.30.0)
   Der PC schickt je Projekt eine Karte (project_card in unterwegs.py). „Was kommt“ und die Kundenseite setzt das Handy daraus zusammen. */
const PAL = 10;                  // Farben .c0 bis .c9 in app.css, dieselben wie am PC (PAL in people-picker.js)
const avatar = (name, big) => `<span class="ava c${[...name].reduce((a, ch) => (a * 31 + ch.charCodeAt(0)) >>> 0, 7) % PAL}${big ? " big" : ""}" aria-hidden="true">${esc(name.replace(/^(Stadt|Landkreis|Region|Gemeinde)\s+/i, "").split(/[\s-]+/).filter(Boolean).slice(0, 2).map(w => w[0]).join("").toUpperCase())}</span>`;
const projects = () => S.sp && S.sp.v >= 5 ? S.sp.projekte || [] : [];
const clients = () => S.sp && S.sp.v >= 5 ? S.sp.kunden || [] : [];
const project = id => projects().find(p => p.id === id);
const projectBy = name => projects().find(p => p.name === name);
const projectName = name => { const p = projectBy(name); return p ? `<button class="link name-link" data-act="blatt" data-art="projekt" data-id="${esc(p.id)}">${esc(name)}</button>` : esc(name); };
const client = name => clients().find(k => k.name === name);
const projectsOf = k => projects().filter(p => p.kunde === k.name);
const isFav = p => S.gesendet["f:" + p.id] !== undefined ? S.gesendet["f:" + p.id] : p.favorit;
const COUNT = ["Kein", "Ein", "Zwei", "Drei", "Vier", "Fünf", "Sechs", "Sieben", "Acht", "Neun", "Zehn", "Elf", "Zwölf"];
const count = n => COUNT[n] || String(n);
const oldPc = `<section class="karte"><p class="mute">Diese Seite braucht work/place 2.30.0 am PC. Bitte dort das Update laden. Danach kommt sie mit dem nächsten Abgleich.</p></section>`;

/* Seiten übereinander: zurück führt dorthin, wo man war, auch an dieselbe Stelle */
function openPage(art, id, more) { stopReading(); S.nav.push({art, id, y: window.scrollY, ...more}); S.menu = null; zeigeHaupt(); window.scrollTo(0, 0); }
function goBack() { stopReading(); const b = S.nav.pop(); zeigeHaupt(); window.scrollTo(0, b ? b.y : 0); }
const isOpen = (k, start) => S.open[k] === undefined ? !!start : S.open[k];
function fold(k, title, side, body, start) {
  const on = isOpen(k, start);
  return `<section class="karte fold"><button class="fold-head" data-act="fold" data-k="${esc(k)}" aria-expanded="${on}"><b>${esc(title)}</b><span class="mute">${esc(side)}</span>${IC.down}</button>${on ? `<div class="fold-body">${body()}</div>` : ""}</section>`;
}
const more = (k, n, word) => n > 0 ? `<button class="link more" data-act="fold" data-k="${esc(k)}" aria-expanded="false">${esc(word)}</button>` : "";

/* Gründe: der PC rechnet sie, das Handy nennt nur den Tag. Ein Termin, der inzwischen begonnen hat, ist kein Grund mehr. */
const reasons = p => (p.gruende || []).filter(g => g.k !== "prep" || p.naechster && p.naechster.start > jetztIso() && !S.gesendet["prep:" + p.naechster.start]);
const lead = t => parseInt(t, 10) || 1;
function reasonLine(p, g) {
  return g.k === "prep" ? `${cap(tagName(p.naechster.start))} ${hm(p.naechster.start)} Termin, nicht vorbereitet` : g.k === "still" ? (p.zuletzt ? `Seit ${daysAgo(p.zuletzt)} Tagen still` : g.t) : g.t;
}
function reasonText(p, g, name) {      // mit Namen in einer Übersicht, ohne auf der Seite des Projekts
  const at = name ? `Bei ${name} ` : "", n = lead(g.t), one = n === 1;
  if (g.k === "prep") { const e = p.naechster, day = dayWord(e.start), end = `um ${hm(e.start)} „${e.titel}“ an, die Vorbereitung fehlt.`; return name ? `${at}steht ${day} ${end}` : `${cap(day)} steht ${end}`; }
  if (g.k === "due") return name ? `${at}${one ? "ist eine Frist" : `sind ${n} Fristen`} vorbei.` : `${one ? "Eine Frist ist" : `${n} Fristen sind`} vorbei.`;
  if (g.k === "zus") return name ? `${at}ist eine Zusage seit über zwei Wochen offen.` : "Eine Zusage ist seit über zwei Wochen offen.";
  if (g.k === "still") return `${name ? at : "Hier "}ist ${p.zuletzt ? `seit ${daysAgo(p.zuletzt)} Tagen` : "länger"} nichts passiert.`;
  return `${name ? `Bei ${name}: ` : ""}${g.t}.`;
}
function quietLine(p) {
  const n = p.naechster, t = n && n.start > jetztIso() ? "Termin " + dayWord(n.start) + (near(n.start) ? " " + hm(n.start) : "") : p.zuletzt ? (near(p.zuletzt) ? cap(tagName(p.zuletzt)) + " bearbeitet" : "Zuletzt am " + dayMonth(p.zuletzt)) : "Noch kein Eintrag";
  return p.pausiert ? "Pausiert · " + t : t;
}

/* Kurzbericht: Überschrift und zwei Sätze zum Lesen, beim Vorlesen etwas mehr */
let READ = {};                   // Schlüssel des Berichts → Text zum Vorlesen, nur für die gerade gezeigte Seite
const canRead = () => "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
function report(k, title, shown, spoken, to, name) {
  const text = [title, ...spoken].join(" "), on = S.reading === k, sec = Math.max(5, Math.round(text.split(/\s+/).length / 2.3 / 5) * 5);
  READ = {[k]: text};
  return `<section class="report"><h2 class="report-title">${esc(title)}</h2>${shown.length ? `<p>${esc(shown.join(" "))}</p>` : ""}
    <div class="knoepfe icons">${talk(to, "knopf white", name)}${canRead() ? `<button class="knopf line" data-act="read" data-k="${esc(k)}" aria-label="${on ? "Vorlesen beenden" : `Vorlesen, etwa ${sec} Sekunden`}">${on ? IC.stop : IC.play}</button>` : ""}</div></section>`;
}
function stopReading() { if (S.listening) S.listening.abort(); if (!S.reading) return; S.reading = null; try { speechSynthesis.cancel(); } catch (e) {} }
/* Güte einer Stimme nach Name und Kennung: 4 natürlich, 3 erweitert, 2 üblich, 1 stark verkleinert, 0 Kunststimme (auf dem iPhone Eddy, Flo und andere) */
const ROBOT = /eloquence|^(eddy|flo|grandma|grandpa|großmutter|großvater|oma|opa|reed|rocko|sandy|shelley)(?![a-zäöüß])/i;
const voiceRank = v => { const id = v.name + " " + v.voiceURI; return ROBOT.test(v.name) || ROBOT.test(v.voiceURI) ? 0 : /premium|natural|neural/i.test(id) ? 4 : /enhanced|erweitert/i.test(id) ? 3 : /super-compact/i.test(id) ? 1 : 2; };
/* beste Stimme zuerst; bei gleicher Güte Hochdeutsch, dann die am Handy eingestellte */
const bestVoice = L => [...L].sort((a, b) => voiceRank(b) - voiceRank(a) || /^de[-_]DE/i.test(b.lang) - /^de[-_]DE/i.test(a.lang) || !!b.default - !!a.default)[0];
function readAloud(k) {
  if (S.reading) { stopReading(); S.halteScroll = true; return zeigeHaupt(); }
  const voices = speechSynthesis.getVoices().filter(v => /^de/i.test(v.lang)), best = bestVoice(voices.filter(v => v.localService));
  /* iPhone und iPad nennen nachgeladene Stimmen oft nicht. Ohne feste Stimme wählt das System selbst, auch dabei spricht nur das Gerät. */
  const system = ios() && !(best && voiceRank(best) > 2), voice = system ? null : best;
  /* Nur Stimmen, die auf dem Handy selbst sprechen: Bei anderen ginge der Text an einen fremden Dienst */
  if (!system && (voices.length && !voice || !voices.length && speechSynthesis.getVoices().length)) return toast("Auf diesem Handy ist keine deutsche Stimme installiert. Du findest sie in den Einstellungen des Handys unter Sprachausgabe.", true);
  if (!system && !voice) return toast("Die Stimmen des Handys laden noch. Bitte gleich noch einmal tippen.");
  const u = new SpeechSynthesisUtterance(READ[k]); u.lang = "de-DE"; if (voice) u.voice = voice;
  u.onend = u.onerror = () => { if (S.reading !== k) return; S.reading = null; if (S.sp) { S.halteScroll = true; zeigeHaupt(); } };
  S.reading = k; speechSynthesis.cancel(); speechSynthesis.speak(u); S.halteScroll = true; zeigeHaupt();
}
if (canRead()) speechSynthesis.getVoices();      // stößt das Laden der Stimmen an

/* Zeitliste: Tag, Punkt, Titel, Art. Aus dem Verlauf kommen nur Titel und Datum aufs Handy. */
const KIND = {termin: "Termin", aufgabe: "Aufgabe", meilenstein: "Meilenstein", notiz: "Notiz", gespraech: "Gespräch", dokument: "Dokument", erledigt: "Aufgabe erledigt"};
const shortDay = iso => { if (near(iso)) return tagName(iso); const d = new Date(iso.slice(0, 10) + "T12:00:00"), y = d.getFullYear(); return d.getDate() + "." + (d.getMonth() + 1) + "." + (y !== new Date().getFullYear() && Math.abs(daysAgo(iso)) > 180 ? String(y).slice(2) : ""); };
const late = x => x.k === "aufgabe" && x.warn, ahead = x => x.d.length > 10 ? x.d > jetztIso() : x.d > heuteIso();
const note = x => x.k === "termin" && x.warn && ahead(x) && !S.gesendet["prep:" + x.d] ? ", nicht vorbereitet" : late(x) ? (x.d.slice(0, 10) < heuteIso() ? ", Frist vorbei" : ", heute fällig") : "";
function step(x, past, sub, link) {
  const n = note(x), title = (x.k === "termin" && x.d.length > 10 && !past ? hm(x.d) + " " : "") + x.t;
  const inner = `<span class="day">${esc(shortDay(x.d))}</span><i class="dot${n ? " warn" : past ? " past" : ""}"></i><span class="was"><b>${esc(title)}</b><span class="${n ? "warn" : "mute"}">${esc(sub + n)}</span></span>`;
  return link ? `<li><button class="step" data-act="blatt" data-art="projekt" data-id="${esc(link)}">${inner}</button></li>` : `<li class="step">${inner}</li>`;
}
function comingUp() {
  const end = inDays(14), L = projects().flatMap(p => (p.geplant || []).filter(x => x.d.slice(0, 10) <= end && (ahead(x) || x.d === heuteIso())).map(x => ({...x, p: p.id, n: p.name}))).sort((a, b) => a.d.localeCompare(b.d));
  const all = isOpen("coming-all"), rest = L.length - 3;
  return fold("coming", "Was kommt", "nächste 14 Tage", () => L.length ? `<ul class="steps">${(all ? L : L.slice(0, 3)).map(x => step(x, false, x.n + (x.k === "termin" ? "" : ", " + KIND[x.k]), x.p)).join("")}</ul>${all ? "" : more("coming-all", rest, `${rest} ${rest === 1 ? "weiterer" : "weitere"} bis ${dayMonth(end)}`)}` : `<p class="mute">In den nächsten 14 Tagen steht nichts an.</p>`, true);
}
function timeline(k, P, many) {
  const tag = L => p => (p[L] || []).map(x => ({...x, n: p.name})), byNew = (a, b) => b.d.localeCompare(a.d);
  const plan = P.flatMap(tag("geplant")), past = P.flatMap(tag("bisher")), sum = f => P.reduce((a, p) => a + (p[f] || 0), 0), old = isOpen(k + "-old");
  const li = (x, gone) => step(x, gone, KIND[x.k] + (many ? " · " + x.n : ""));
  return fold(k, "Zeitlicher Verlauf", `${sum("geplant_n")} geplant, ${sum("bisher_n")} bisher`, () => {
    const up = plan.filter(ahead).sort(byNew), now = plan.filter(x => !ahead(x) && x.k !== "termin").sort(byNew), gone = past.concat(plan.filter(x => !ahead(x) && x.k === "termin" && !past.some(y => y.t === x.t && y.d === x.d.slice(0, 10))).map(x => ({...x, d: x.d.slice(0, 10)}))).sort(byNew);
    const shown = old ? gone : gone.slice(0, 6), pc = sum("bisher_n") - past.length;
    return `${sum("geplant_n") > plan.length ? `<p class="klein mute">Was später geplant ist, steht am PC.</p>` : ""}<ul class="steps">${up.map(x => li(x)).join("")}<li class="today"><span>Heute, ${esc(dayMonth(heuteIso()))}</span></li>${now.map(x => li(x)).join("")}${shown.map(x => li(x, true)).join("")}</ul>
      ${!up.length && !now.length && !gone.length ? `<p class="mute">Noch keine Einträge.</p>` : ""}${old ? "" : more(k + "-old", gone.length - 6, "Ältere zeigen")}${pc > 0 && (old || gone.length <= 6) ? `<p class="klein mute">${pc === 1 ? "Ein weiterer Eintrag steht" : pc + " weitere Einträge stehen"} am PC.</p>` : ""}`;
  });
}

/* Zeilen mit Kürzel, Grund, Einsprechen und Eintippen */
const row = (art, id, name, sub, line, warn, star, to) => `<li class="pz"><button class="zeile" data-act="blatt" data-art="${art}" data-id="${esc(id)}">${avatar(name)}<span class="was"><b>${esc(name)}${star ? ` <span class="star" role="img" aria-label="Favorit">${IC.star}</span>` : ""}</b>${sub ? `<span class="mute">${esc(sub)}</span>` : ""}<span class="${warn ? "warn" : "mute"}">${esc(line)}</span></span></button>
  ${talk({zweck: "notiz", ...to}, "rund", name)}</li>`;
const projectRow = (p, sub) => { const g = reasons(p)[0]; return row("projekt", p.id, p.name, sub === undefined ? p.kunde || p.eigen : sub, g ? reasonLine(p, g) : quietLine(p), !!g, isFav(p), {projekt: p.id}); };
const rows = L => `<section class="karte eng"><ul class="termine personen">${L.join("")}</ul></section>`;
/* Was dich braucht, ist immer sichtbar, vom Rest so viele, dass mindestens vier Zeilen stehen */
function shortList(k, L, needs, draw) {
  const n = Math.max(4, L.filter(needs).length), all = L.length <= n + 1 || isOpen(k);
  return rows((all ? L : L.slice(0, n)).map(x => draw(x))) + (all ? "" : `<section class="karte fold"><button class="fold-head" data-act="fold" data-k="${k}" aria-expanded="false"><b>${L.length - n} weitere</b><span></span>${IC.down}</button></section>`);
}
const heading = (t, n) => `<h2 class="plain"><span>${esc(t)}</span>${n === undefined ? "" : `<span>${esc(n)}</span>`}</h2>`;

function ansichtProjekte(sp) {
  if (!(sp.v >= 5)) return oldPc;
  const needs = p => !p.pausiert && reasons(p).length > 0, P = [...projects()].sort((a, b) => needs(b) - needs(a) || a.pausiert - b.pausiert || String(b.zuletzt).localeCompare(String(a.zuletzt)));
  if (!P.length) return `<section class="karte"><p class="mute">Noch keine Projekte. Lege am PC das erste an.</p></section>`;
  const N = P.filter(needs), say = N.map(p => reasonText(p, reasons(p)[0], p.name)), next = P.filter(p => !needs(p) && p.naechster && p.naechster.start > jetztIso()).sort((a, b) => a.naechster.start.localeCompare(b.naechster.start)).slice(0, 2).map(p => `Bei ${p.name} steht ${dayWord(p.naechster.start)} um ${hm(p.naechster.start)} „${p.naechster.titel}“ an.`);
  const title = !N.length ? "Gerade braucht dich kein Projekt." : N.length === 1 ? "Ein Projekt braucht dich." : count(N.length) + " Projekte brauchen dich.";
  const F = P.filter(isFav), R = P.filter(p => !isFav(p));
  return report("projects", title, (say.length ? say : next).slice(0, 2), [...say.slice(0, 6), ...next], {zweck: "diktat"}) + comingUp()
    + (F.length ? heading("Favoriten") + rows(F.map(p => projectRow(p))) : "") + (R.length ? heading(F.length ? "Weitere" : "Alle Projekte", R.length) + shortList("projects-all", R, needs, p => projectRow(p)) : "");
}

function projectPage(p) {
  if (!p) return `${backBar()}<section class="karte"><p class="mute">Dieses Projekt ist abgeschlossen oder steht nicht mehr auf dem Handy.</p></section>`;
  const fav = isFav(p), n = p.naechster && p.naechster.start > jetztIso() ? p.naechster : null, R = reasons(p), asked = n && S.gesendet["prep:" + n.start], T = p.offen || [], open = T.filter((x, i) => !S.gesendet[hakenKey("aufgabe", x, i)]), left = Math.max(0, p.aufgaben - (T.length - open.length)), last = (p.bisher || [])[0], k = "p:" + p.id;
  const title = n ? `${cap(dayWord(n.start))} um ${hm(n.start)} ist „${n.titel}“.` : R.length ? reasonText(p, R[0]) : "Gerade ist nichts dringend.";
  const say = [n && (n.vorbereitet ? "Die Vorbereitung liegt bereit." : asked ? "Die Vorbereitung ist angefragt." : R.some(g => g.k === "prep") ? "Die Vorbereitung fehlt noch." : ""), ...R.slice(n ? 0 : 1).filter(g => g.k !== "prep").map(g => reasonText(p, g)),
    open[0] && `Offen ${left === 1 ? "ist eine Aufgabe" : "sind " + left + " Aufgaben"}, zuerst „${open[0].text}“.`, last && `Zuletzt ${dayWord(last.d)}: ${last.t}.`].filter(Boolean);
  const all = isOpen(k + "-tasks"), shown = T.map((x, i) => [x, i]).slice(0, all ? T.length : 4), hidden = p.aufgaben - T.length;
  return `${backBar(`<button class="star-btn${fav ? " an" : ""}" data-act="star" data-id="${esc(p.id)}" aria-pressed="${!!fav}" aria-label="Favorit">${IC.star}</button>`)}
  <div class="page-head">${avatar(p.name, true)}<div><h1>${esc(p.name)}</h1><div class="mute">${client(p.kunde) ? `<button class="link name-link" data-act="blatt" data-art="kunde" data-id="${esc(p.kunde)}">${esc(p.kunde)}</button>` : esc(p.kunde || p.eigen)}${p.phase ? ", " + esc(p.phase) : ""}</div></div></div>
  ${report(k, title, say.slice(0, 3), say, {zweck: "notiz", projekt: p.id}, p.name)}
  ${n && n.vorbereitbar && !asked ? `<button class="gross zweit" data-act="vorbereiten" data-projekt="${esc(p.id)}">Vorbereitung bauen</button>` : ""}
  ${heading("Aufgaben", left ? left + " offen" : "")}<section class="karte">${T.length ? `<ul class="liste ohne">${shown.map(([x, i]) => haken(x, i, "aufgabe", p.id)).join("")}</ul>${all ? "" : more(k + "-tasks", T.length - 4, `${T.length - 4} weitere`)}${hidden > 0 && (all || T.length <= 4) ? `<p class="klein mute">${hidden === 1 ? "Eine weitere Aufgabe steht" : hidden + " weitere Aufgaben stehen"} am PC.</p>` : ""}` : `<p class="mute">Keine offenen Aufgaben.</p>`}</section>
  ${(p.personen || []).length ? fold(k + "-people", "Personen", String(p.personen.length), () => people(p.personen)) : ""}
  ${timeline(k + "-history", [p])}`;
}
const people = L => `<ul class="termine personen">${L.map(x => { const i = personZu(x.name, x.org); return i < 0 ? `<li class="leer"><b>${esc(x.name)}</b>${x.org ? `<div class="mute klein">${esc(x.org)}</div>` : ""}</li>` : personRow(S.sp.personen[i], i); }).join("")}</ul>`;

/* Kunden: Grund ist eine überfällige oder lange offene Zusage oder kein Kontakt seit einem Monat bei laufendem Projekt */
const CONTACT_DAYS = 30;
function clientReason(k) {
  const z = (k.zusagen || []).find(x => x.mine && x.faellig && x.faellig < heuteIso());
  if (z) return {line: `Zusage${z.person ? " an " + z.person : ""} überfällig`, text: `Deine Zusage${z.person ? " an " + z.person : ""} (${k.name}) ist überfällig: ${z.text}.`};
  if (projectsOf(k).some(p => reasons(p).some(g => g.k === "zus"))) return {line: "Zusage seit über zwei Wochen offen", text: `Bei ${k.name} ist eine Zusage seit über zwei Wochen offen.`};
  return k.aktiv && k.tage >= CONTACT_DAYS ? {line: `Seit ${k.tage} Tagen kein Kontakt`, text: `Mit ${k.name} gab es seit ${k.tage} Tagen keinen Kontakt.`} : null;
}
const contactLine = k => k.tage == null ? "Noch kein Kontakt erfasst" : k.tage === 0 ? "Heute Kontakt" : k.tage === 1 ? "Gestern Kontakt" : `Vor ${k.tage} Tagen Kontakt`;
const projectCount = n => n === 0 ? "Kein laufendes Projekt" : n === 1 ? "1 Projekt" : n + " Projekte";
const clientRow = k => { const g = clientReason(k); return row("kunde", k.name, k.name, projectCount(projectsOf(k).length), g ? g.line : contactLine(k), !!g, false, {kunde: k.name}); };

function ansichtKunden(sp) {
  if (S.kt === "personen") return ansichtPersonen(sp);
  if (!(sp.v >= 5)) return umschalter() + oldPc;
  const needs = k => !!clientReason(k), days = k => k.tage == null ? 1e6 : k.tage, K = [...clients()].sort((a, b) => needs(b) - needs(a) || !!projectsOf(b).length - !!projectsOf(a).length || days(a) - days(b));
  if (!K.length) return umschalter() + `<section class="karte"><p class="mute">Noch keine Kunden. Am PC legst du sie unter Kontakte an.</p></section>`;
  const say = K.filter(needs).map(k => clientReason(k).text);
  return umschalter() + report("clients", !say.length ? "Gerade wartet kein Kunde auf dich." : say.length === 1 ? "Ein Kunde wartet auf dich." : count(say.length) + " Kunden warten auf dich.", say.slice(0, 2), say.slice(0, 6), {zweck: "diktat"})
    + shortList("clients-all", K, needs, clientRow);
}

/* Verlauf über 12 Monate: Erwähnungen je Monat, ältester zuerst, vom PC gerechnet. Die Fläche läuft nach unten aus. */
function yearCard(V) {
  if (V.length < 2 || !V.some(v => v)) return "";
  const top = Math.max(3, ...V), P = V.map((v, i) => [i * 320 / (V.length - 1), 86 - v / top * 76].map(n => +n.toFixed(1)));
  const line = P.map(([x, y], i) => { if (!i) return `M${x} ${y}`; const [a, b] = P[i - 1], m = +((a + x) / 2).toFixed(1); return `C${m} ${b} ${m} ${y} ${x} ${y}`; }).join("");
  const first = new Date(); first.setDate(1); first.setMonth(first.getMonth() - V.length + 1);
  return `<section class="karte wave"><div class="titel">Verlauf über 12 Monate</div><div class="klein mute">Erwähnungen in deinen Notizen</div>
    <svg viewBox="0 0 320 92" preserveAspectRatio="none" role="img" aria-label="Erwähnungen je Monat: ${V.join(", ")}"><defs><linearGradient id="wave" x1="0" y1="0" x2="0" y2="1"><stop offset="0"/><stop offset="1" stop-opacity="0"/></linearGradient></defs><path fill="url(#wave)" d="${line}L320 92L0 92Z"/><path class="edge" d="${line}"/></svg>
    <div class="ends"><span>${esc(first.toLocaleDateString("de-DE", {month: "long"}))}</span><span>heute</span></div></section>`;
}

function clientPage(k) {
  if (!k) return `${backBar()}<section class="karte"><p class="mute">Diesen Kunden gibt es nicht mehr oder er ruht.</p></section>`;
  const P = projectsOf(k), g = clientReason(k), N = P.filter(p => reasons(p).length), Z = k.zusagen || [], key = "k:" + k.name, next = P.filter(p => p.naechster && p.naechster.start > jetztIso()).sort((a, b) => a.naechster.start.localeCompare(b.naechster.start))[0];
  const say = [...N.slice(0, 3).map(p => reasonText(p, reasons(p)[0], p.name)), !N.includes(next) && next && `${cap(dayWord(next.naechster.start))} um ${hm(next.naechster.start)} ist „${next.naechster.titel}“.`, k.zusagen_n && `${k.zusagen_n === 1 ? "Eine Zusage ist" : k.zusagen_n + " Zusagen sind"} offen.`].filter(Boolean);
  return `${backBar()}
  <div class="page-head">${avatar(k.name, true)}<div><h1>${esc(k.name)}</h1><div class="mute">${esc(projectCount(P.length))}</div></div></div>
  ${report(key, g ? g.line + "." : contactLine(k) + ".", say.slice(0, 2), say, {zweck: "notiz", kunde: k.name}, k.name)}
  ${yearCard(k.year || [])}
  ${P.length ? heading("Projekte", P.length) + rows(P.map(p => projectRow(p, p.phase || ""))) : ""}
  ${(k.personen || []).length ? heading("Ansprechpersonen", k.personen.length) + `<section class="karte eng">${people(k.personen.map(name => ({name, org: k.name})))}</section>` : ""}
  ${Z.length ? heading("Offene Zusagen", k.zusagen_n) + `<section class="karte"><ul class="liste ohne lines">${Z.map(z => `<li>${esc(z.text)}<span class="sub ${z.mine && z.faellig && z.faellig < heuteIso() ? "warn" : "mute"}">${esc((z.mine ? "Du" + (z.person ? " an " + z.person : "") : (z.person || "Jemand") + " an dich") + (z.faellig ? ", bis " + dayMonth(z.faellig) : ""))}</span></li>`).join("")}</ul>${k.zusagen_n > Z.length ? `<p class="klein mute">Alle Zusagen stehen am PC.</p>` : ""}</section>` : ""}
  ${P.length ? timeline(key + "-history", P, P.length > 1) : ""}`;
}

/* ---------------------------------------------------------- Suche über Projekte, Kunden und Personen */
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
function searchPage() {
  return `${backBar()}<div class="search"><input id="suche" type="search" placeholder="Projekt, Kunde oder Person" aria-label="Projekte, Kunden und Personen suchen" autocomplete="off" autocorrect="off" spellcheck="false" value="${esc(S.query || "")}">
    <button class="rund${S.listening ? " an" : ""}" data-act="searchMic" aria-label="Suchwort sprechen" aria-pressed="${!!S.listening}">${IC.mic}</button></div>
    ${Speech ? `<p class="klein mute rand">Das gesprochene Suchwort wertet die Spracherkennung deines Handys aus, je nach Gerät über den Dienst des Herstellers. Notizen verschriftet weiter nur dein PC.</p>` : ""}<div id="hits">${searchHits()}</div>`;
}
function searchHits() {
  const q = String(S.query || "").trim(), hit = matcher(q);
  if (!q) return `<section class="karte"><p class="mute">Tippe oder sprich einen Namen, auch nur einen Teil davon.</p></section>`;
  const P = projects().filter(p => hit([p.id, p.kunde, p.eigen])), K = clients().filter(k => hit([k.name])), L = (S.sp.personen || []).map((p, i) => [p, i]).filter(([p]) => personMatch(p, hit));
  const part = (t, X, draw) => X.length ? heading(t, X.length) + rows(X.slice(0, 20).map(draw)) : "";
  return part("Projekte", P, p => projectRow(p)) + part("Kunden", K, clientRow) + part("Personen", L, ([p, i]) => personRow(p, i)) || `<section class="karte"><p class="mute">Nichts gefunden zu „${esc(q)}“.</p></section>`;
}
function searchByVoice() {
  const typing = why => { S.listening = null; if (!S.sp || (topPage() || {}).art !== "suche") return; zeigeHaupt(); $("#suche").focus(); if (why) toast(why, true); };
  if (S.listening) { S.listening.stop(); return; }
  if (!Speech) return typing("Nutze die Diktiertaste auf der Tastatur des Handys.");
  const r = new Speech(); let heard = false, failed = ""; r.lang = "de-DE"; r.interimResults = false; r.maxAlternatives = 1;
  r.onresult = e => { heard = true; S.query = e.results[0][0].transcript.replace(/[.?!]+$/, ""); };
  r.onerror = e => { failed = e.error; };
  r.onend = () => typing(heard ? "" : failed === "not-allowed" || failed === "service-not-allowed" || failed === "network" ? "Die Spracherkennung des Handys geht hier nicht. Nutze die Diktiertaste auf der Tastatur." : "Nichts verstanden. Bitte noch einmal.");
  try { r.start(); S.listening = r; zeigeHaupt(); } catch (e) { typing("Nutze die Diktiertaste auf der Tastatur des Handys."); }
}

function ansichtTermin(e, sp) {
  if (!e) return `${backBar()}<section class="karte"><p class="mute">Diesen Termin gibt es nicht mehr.</p></section>`;
  return `${backBar()}
  <section class="karte"><div class="klein mute">${esc(tagLang(e.start))} · ${esc(hm(e.start))}${e.end ? "–" + esc(hm(e.end)) : ""}</div>
    <h1 class="termin-titel">${esc(e.titel)}</h1>
    ${e.kunde || e.projekt || e.ort ? `<div class="mute">${esc([e.kunde, e.projekt && e.projekt !== e.titel ? e.projekt : "", e.ort].filter(Boolean).join(" · "))}</div>` : ""}
    ${e.projekt && projectBy(e.projekt) ? `<div>Projekt ${projectName(e.projekt)}</div>` : ""}
    <div class="knoepfe icons">${talk({zweck: "notiz", key: e.key}, "knopf primaer", e.titel)}</div>
    ${e.vorbereitbar && !e.vorbereitet ? (S.gesendet["prep:" + e.start] ? `<div class="klein">Vorbereitung angefragt</div>` : `<div class="knoepfe"><button class="knopf" data-act="vorbereiten" data-key="${esc(e.key)}">Vorbereitung bauen</button></div>`) : ""}
  </section>
  ${(e.vorbereitung || []).length ? `<h2>Vorbereitung</h2><section class="karte vorb">${e.vorbereitung.map(x => `<h3>${esc(x.h)}</h3><div class="vtext">${esc(x.t)}</div>`).join("")}</section>`
    : e.vorbereitet ? `<section class="karte"><p class="mute klein">${sp.vorbereitung_an === false ? "Die Vorbereitung liegt am PC. Die Kurzfassung aufs Handy ist in den Einstellungen ausgeschaltet." : "Die Vorbereitung liegt am PC."}</p></section>` : ""}
  ${(e.punkte || []).length ? `<h2>Offene Punkte</h2><section class="karte"><ul class="liste">${e.punkte.map(t => `<li>${esc(t)}</li>`).join("")}</ul></section>` : ""}
  ${(e.leute || []).length ? `<h2>Wer dabei ist</h2>${e.leute.map(p => `<section class="karte">
    <div class="titel">${personName(p.name, p.inst || e.kunde)}</div>${p.funktion || p.inst ? `<div class="mute klein">${esc([p.funktion, p.inst].filter(Boolean).join(" · "))}</div>` : ""}
    ${p.zuletzt ? `<div class="klein">Zuletzt gesehen ${esc(tagName(p.zuletzt))}</div>` : ""}
    ${(p.zusagen || []).length ? `<ul class="liste klein">${p.zusagen.map(z => `<li>${z.mine ? "Du hast zugesagt: " : "Erwartest du: "}${esc(z.text)}${z.faellig ? " · bis " + esc(tagName(z.faellig)) : ""}</li>`).join("")}</ul>` : ""}
  </section>`).join("")}` : (e.personen || []).length ? `<h2>Wer dabei ist</h2><section class="karte"><p>${esc(e.personen.join(", "))}</p></section>` : ""}
  ${(e.zuletzt || []).length ? `<h2>Zuletzt dazu</h2><section class="karte"><ul class="liste klein">${e.zuletzt.map(z => `<li><span class="mute">${esc(tagName(z.datum))}</span> ${esc(z.text)}</li>`).join("")}</ul></section>` : ""}`;
}

const REITER = [["heute", "Heute", '<path d="M12 3v2M12 19v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M3 12h2M19 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4"/><circle cx="12" cy="12" r="4"/>'],
  ["woche", "Woche", '<rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>'],
  ["projekte", "Projekte", '<path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>'],
  ["kunden", "Kunden", '<circle cx="9" cy="9" r="3.2"/><path d="M3.5 19c.8-3 3-4.5 5.5-4.5s4.7 1.5 5.5 4.5"/><circle cx="17" cy="9.5" r="2.4"/><path d="M15.5 14.6c2.3-.3 4.3 1 5 3.9"/>'],
  ["horizont", "Horizont", '<path d="M3 17h18M6.5 17a5.5 5.5 0 0 1 11 0M12 5v3M4.9 8.4l1.9 1.9M19.1 8.4l-1.9 1.9M7 20.5h10"/>']];

function zeigeHaupt() {
  keepDraft();                       // vor dem Zeichnen, damit der Punkt am Stift stimmt
  const sp = S.sp || {};
  const tab = S.tab || "heute";
  const page = topPage(), inhalt = page ? ansichtBlatt(page, sp) : tab === "woche" ? ansichtWoche(sp) : tab === "projekte" ? ansichtProjekte(sp) : tab === "kunden" ? ansichtKunden(sp) : tab === "horizont" ? ansichtHorizont(sp) : ansichtHeute(sp);
  const titled = !page && /^(projekte|kunden)$/.test(tab), head = titled ? `<h1 class="name big">${TABS[tab]}</h1>` : `<span class="name">${esc(sp.vorname ? "Hallo " + sp.vorname : "work/place")}</span>`;
  const oben = window.scrollY;
  // Der Abgleich zeichnet jede Minute neu: Getipptes und die Schreibmarke bleiben dabei stehen
  const feld = document.activeElement && /^(text|psuche|suche)$/.test(document.activeElement.id) ? document.activeElement : null;
  const marke = feld ? {id: feld.id, a: feld.selectionStart, b: feld.selectionEnd} : null;
  APP.innerHTML = `
  <header class="kopf${titled ? " titled" : ""}">${head}<span class="stand">${statusZeile(sp)}</span>${titled ? `<button class="rund" data-act="blatt" data-art="suche" data-id="" aria-label="Suchen">${IC.search}</button>` : ""}</header>
  ${S.aufnahme && (page || tab !== "heute") ? sprechKnopf() : ""}
  ${inhalt}
  <footer class="fuss"><button class="link" data-act="neu">Aktualisieren</button> · <button class="link" data-act="abmelden">Sperren</button> · <button class="link" data-act="neuKoppeln">Neu koppeln</button>
    ${S.tresorFehlt ? `<div class="klein">${S.noPrf ? "Dieses Handy liefert den Wert für die Sicherung der Kopplung nicht. Nötig sind ein aktuelles System und ein Passkey in der Passwort-App des Handys." : "Die Kopplung ist noch nicht gesichert. Das geschieht beim Entsperren von selbst, sobald dein PC läuft."}</div>` : ""}
    <div class="klein mute">Ende-zu-Ende verschlüsselt. Der Webspace sieht nur unlesbare Daten.</div></footer>
  <nav class="reiter" aria-label="Bereiche">${REITER.map(([k, l, ic]) => `<button class="${tab === k ? "an" : ""}" data-act="reiter" data-tab="${k}" aria-label="${l}"><svg viewBox="0 0 24 24" aria-hidden="true">${ic}</svg><span>${l}</span></button>`).join("")}</nav>`;
  if ($("#text")) $("#text").value = S.drafts[$("#text").dataset.draft] || "";
  if (marke && $("#" + marke.id)) { const f = $("#" + marke.id); f.focus({preventScroll: true}); try { f.setSelectionRange(marke.a, marke.b); } catch (e) {} }
  if (S.halteScroll || marke) window.scrollTo(0, oben);
  S.halteScroll = false;
}

/* ---------------------------------------------------------- Bedienung */
function zweckSetzen(b) {
  const z = b.dataset.zweck;
  if (z === "notiz" && b.dataset.key) { const e = terminZu(b.dataset.key); if (!e) return null; return {zweck: "notiz", key: e.key, termin: terminDaten(e), label: "Notiz zu „" + e.titel + "“"}; }
  if (z === "notiz" && b.dataset.kunde != null) { const k = client(b.dataset.kunde); if (!k) return null; return {zweck: "notiz", kunde: k.name, label: "Notiz zu " + k.name}; }
  if (z === "notiz" && b.dataset.projekt != null) { const p = project(b.dataset.projekt); if (!p) return null; return {zweck: "notiz", projekt: p.id, kunde: p.kunde, label: "Notiz zum Projekt " + p.name}; }
  if (z === "notiz" && b.dataset.person) { const p = personOffen(); if (!p) return null; return {zweck: "notiz", person: p.name, kunde: (p.orgs || [])[0] || "", label: "Notiz zu " + p.name}; }
  return ZWECK[z] ? {zweck: z} : null;
}

APP.addEventListener("click", async e => {
  const b = e.target.closest("[data-act]"); if (!b) return;
  const act = b.dataset.act, sp = S.sp || {};
  if (Date.now() < S.calm) return;   // zweiter Tipp auf „Senden“: darunter liegt schon die vorige Seite
  if (act === "koppeln") return koppeln();
  if (act === "anmelden") return anmelden();
  if (act === "neuKoppeln") return neuKoppeln();
  if (act === "keepPairing") { start2(); return laden(true); }
  if (act === "aufnahme") return aufnahme();
  if (act === "abbrechen") return stopp(true);
  if (act === "neu") { toast("Aktualisiere …"); return laden(); }
  if (act === "abmelden") {         // sofort sperren; eine laufende Aufnahme darf vorher noch höchstens 5 Sekunden senden, sonst bleibt sie im Ausgang
    const lauf = S.aufnahme && S.aufnahme.fertig;
    zeigeSperre("");
    S.abmelden = Promise.race([Promise.resolve(lauf), new Promise(r => setTimeout(r, 5000))]).then(() => api("abmelden", {})).catch(() => {});
    return;
  }
  if (act === "reiter") { stopReading(); S.tab = b.dataset.tab; S.nav = []; S.menu = null; zeigeHaupt(); return window.scrollTo(0, 0); }
  if (act === "kt") { stopReading(); S.kt = b.dataset.kt; zeigeHaupt(); return window.scrollTo(0, 0); }
  if (act === "person") { const p = (sp.personen || [])[+b.dataset.i]; return p && openPage("person", personKey(p)); }
  if (act === "menu") { S.menu = S.menu === b.dataset.id ? null : b.dataset.id; S.halteScroll = true; return zeigeHaupt(); }
  if (act === "blatt") { if (!b.dataset.id && b.dataset.art !== "suche") return; openPage(b.dataset.art, b.dataset.id); return b.dataset.art === "suche" && $("#suche").focus(); }
  if (act === "zurueck") return goBack();
  if (act === "fold") { S.open[b.dataset.k] = b.getAttribute("aria-expanded") !== "true"; S.halteScroll = true; return zeigeHaupt(); }
  if (act === "read") return readAloud(b.dataset.k);
  if (act === "searchMic") return searchByVoice();
  if (act === "follow") {
    await setFollowup(b.dataset.key, b.dataset.mode === "no" ? 1 : Date.now() + LATER_MIN * 60e3); zeigeHaupt();
    return toast(b.dataset.mode === "no" ? "Gut, keine Notiz." : "Ich frage in einer Stunde noch einmal.");
  }
  if (act === "star") {
    const p = project(b.dataset.id); if (!p) return;
    const on = !isFav(p); S.gesendet["f:" + p.id] = on; S.halteScroll = true;
    return senden({typ: "favorit", projekt: p.id, an: on}, true).then(ok => ok && toast(on ? "Als Favorit markiert." : "Kein Favorit mehr."));
  }
  if (act === "hz") { S.hz = b.dataset.hz; zeigeHaupt(); return window.scrollTo(0, 0); }
  if (act === "nurKunden") { S.nurKunden = !!b.dataset.k; return zeigeHaupt(); }
  if (act === "hzTun") {
    const {art, id, op, status} = b.dataset, x = horizont(art, id); if (!x) return;
    if (op === "status") S.gesendet["e:" + id] = status; else S.gesendet[art + ":" + op + ":" + id] = 1;
    if (status === "nein") goBack();
    S.halteScroll = true;
    return senden({typ: art, op, ref: id, status, titel: x.titel}, true).then(ok => ok && toast(op === "task" ? "Aufgabe wird angelegt." : op === "keep" ? "Wird in der Inbox gemerkt." : status === "nein" ? "Ausgeblendet." : status ? "Vorgemerkt: " + EVWORT[status] + "." : "Status entfernt."));
  }
  if (act === "write") { const z = zweckSetzen(b); return z && write(z); }
  if (act === "purpose") { topPage().z = zweckSetzen(b); zeigeHaupt(); return $("#text").focus(); }
  if (act === "zweck") {         // ein Tipp: Zweck wählen und gleich aufnehmen
    const z = zweckSetzen(b); if (!z) return;
    if (!S.startet && !S.aufnahme) {      // ein Doppeltipp überschreibt nicht, woher man kam
      S.vonDort = {tab: S.tab, nav: S.nav, y: window.scrollY};
      S.zweck = z; S.nav = []; S.tab = "heute";
      window.scrollTo(0, 0);
    }
    return aufnahme();
  }
  if (act === "text") {
    const t = $("#text").value.trim(); if (!t) return toast("Bitte erst etwas schreiben.");
    const {z, id} = topPage();
    $("#text").value = ""; if (z.key) setFollowup(z.key, 1); goBack(); S.calm = Date.now() + 300;       // gleich leeren, damit ein zweiter Tipp nichts doppelt sendet
    return senden({typ: "text", text: t, zweck: z.zweck, termin: z.termin, kunde: z.kunde, projekt: z.projekt, person: z.person})
      .catch(e => { keepDraft(); S.drafts[id] = [t, S.drafts[id]].filter(Boolean).join("\n"); const el = $("#text"); if (el && el.dataset.draft === id) el.value = S.drafts[id]; toast("Nicht gesendet: " + e.message + " Dein Text steht wieder unter dem Stift.", true); });
  }
  if (act === "erledigt" || act === "schieben") {
    const art = act === "schieben" ? "aufgabe" : b.dataset.art;
    const L = b.dataset.projekt ? (project(b.dataset.projekt) || {}).offen : art === "zusage" ? sp.fristen : sp.aufgaben; const x = L && L[+b.dataset.i]; if (!x) return;
    const ziel = act === "schieben" ? b.dataset.ziel : "done";
    S.gesendet[hakenKey(art, x, b.dataset.i)] = 1; S.halteScroll = true;
    return senden({typ: "erledigt", art, ziel, ref: x.ref, text: x.text}, true).then(ok => ok && toast(ziel === "tomorrow" ? planMsg() : ziel === "next" ? "Auf nächste Woche verschoben." : "Abgehakt. work/place trägt es ein."));
  }
  if (act === "vorschlag") {
    S.gesendet["v:" + b.dataset.id] = 1; S.menu = null; S.halteScroll = true; if (topPage()) goBack();
    return senden({typ: "vorschlag", id: b.dataset.id, mode: b.dataset.mode}, true).then(ok => ok && toast({ok: "Übernommen. work/place setzt es um.", task: "Wird als Aufgabe gespeichert."}[b.dataset.mode] || "Verworfen. Kommt nicht wieder."));
  }
  if (act === "hinweis" && sp.hinweis) {
    S.gesendet["h:" + sp.hinweis.k] = 1; S.halteScroll = true;
    return senden({typ: "hinweis", k: sp.hinweis.k, mode: b.dataset.mode}, true).then(ok => ok && toast(b.dataset.mode === "task" ? "Aufgabe wird angelegt." : b.dataset.mode === "later" ? "Kommt in 7 Tagen wieder." : "Erledigt."));
  }
  if (act === "vorbereiten") {
    const t = b.dataset.projekt ? (project(b.dataset.projekt) || {}).naechster : b.dataset.key ? terminZu(b.dataset.key) : sp.naechstes; if (!t || !t.termin) return;
    S.gesendet["prep:" + t.start] = 1; S.halteScroll = true;
    return senden({typ: "vorbereiten", termin: t.termin}, true).then(ok => ok && toast("work/place baut die Vorbereitung."));
  }
});

/* nach einigen Minuten im Hintergrund sperren: wer das entsperrte Handy kurz in die Hand bekommt, sieht danach nichts mehr */
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") { S.weg = Date.now(); return; }
  if (S.weg && S.sp && !S.aufnahme && Date.now() - S.weg > SPERRE_MIN * 60e3) { S.weg = 0; S.abmelden = api("abmelden", {}).catch(() => {}); zeigeSperre("Nach " + SPERRE_MIN + " Minuten im Hintergrund gesperrt."); }
  S.weg = 0;
});
APP.addEventListener("input", e => { if (e.target.id === "psuche") { S.suche = e.target.value; $("#pliste").innerHTML = personenListe(S.sp || {}); } if (e.target.id === "suche") { S.query = e.target.value; $("#hits").innerHTML = searchHits(); } });
APP.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.id === "code") koppeln(); });

start().catch(e => { APP.innerHTML = `<section class="karte mitte"><h1>work/place</h1><p class="fehler">${esc(e.message)}</p></section>`; });
})();
