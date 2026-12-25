/* Zeichnet die Bilder für die Beispiel-Präsentation (example_documents.py) als kleine 3D-Szenen: Lagerhalle, Standorte, Datenkern, Lieferweg.
   Alles entsteht hier im Code, es gibt keine fremden Bilder.

   node website/example_scenes.js [zielordner]      Standard: website/beispiel */
const {chromium} = require("playwright"), path = require("path"), fs = require("fs");
const OUT = process.argv[2] || path.join(__dirname, "beispiel"), THREE_JS = path.join(__dirname, "..", "web", "vendor", "three.min.js");
/* Name → Breite, Höhe */
const SIZES = {hall: [1600, 900], sites: [1200, 900], core: [1200, 900], route: [1760, 368]};

function draw([name, w, h]){
  const T = THREE, C = {navy: 0x14305c, blue: 0x2f6fed, teal: 0x14b8a6, amber: 0xffb020, coral: 0xff6b4a, white: 0xf7f9fd, steel: 0x8fa3c4, box: 0xe2b27a, box2: 0xcf9a5f};
  const cv = document.createElement("canvas"), re = new T.WebGLRenderer({canvas: cv, antialias: true, alpha: true, preserveDrawingBuffer: true}); re.setSize(w, h, false); re.shadowMap.enabled = true; re.shadowMap.type = T.PCFSoftShadowMap; re.toneMapping = T.ACESFilmicToneMapping; re.toneMappingExposure = 1.05;
  const sc = new T.Scene(), M = (c, o = {}) => new T.MeshStandardMaterial({color: c, roughness: .55, metalness: .05, ...o}), glow = (c, i = 1.6) => M(c, {emissive: c, emissiveIntensity: i});
  const put = (g, m, x, y, z, p = sc) => { const q = new T.Mesh(g, m); q.position.set(x, y, z); q.castShadow = q.receiveShadow = true; p.add(q); return q };
  const box = (x, y, z, a, b, c, m, p) => put(new T.BoxGeometry(a, b, c), m, x, y + b / 2, z, p), cyl = (x, y, z, r, b, m, p) => put(new T.CylinderGeometry(r, r, b, 48), m, x, y + b / 2, z, p);
  let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, pick = L => L[Math.floor(rnd() * L.length)];
  let ground; /* Verlauf hinter der Szene: oben, unten */
  const light = (top, bottom, span, a = 1.1) => { ground = [top, bottom]; sc.add(new T.HemisphereLight(0xffffff, 0x9fb4d8, a)); const s = new T.DirectionalLight(0xfff1dc, 2.4); s.position.set(-14, 26, 12); s.castShadow = true; s.shadow.mapSize.set(4096, 4096); Object.assign(s.shadow.camera, {left: -span, right: span, top: span, bottom: -span, near: 1, far: 90}); s.shadow.bias = -.0006; s.shadow.radius = 5; sc.add(s) };
  const arc = (a, b, up, m, r = .07) => { const c = new T.QuadraticBezierCurve3(new T.Vector3(...a), new T.Vector3((a[0] + b[0]) / 2, Math.max(a[1], b[1]) + up, (a[2] + b[2]) / 2), new T.Vector3(...b)); put(new T.TubeGeometry(c, 60, r, 10), m, 0, 0, 0).castShadow = false; for(const q of [.22, .48, .74]){ const p = c.getPoint(q); put(new T.SphereGeometry(r * 2.6, 20, 14), m, p.x, p.y, p.z).castShadow = false } };
  const truck = (x, z, r, c, s = 1) => { const g = new T.Group(); g.position.set(x, 0, z); g.rotation.y = r; g.scale.setScalar(s); sc.add(g); box(0, .45, 0, 4.4, 2.1, 1.7, M(C.white), g); box(0, 1.1, 0, 4.42, .5, 1.72, M(c), g); box(2.95, .45, 0, 1.2, 1.5, 1.6, M(c), g); box(3.4, 1.1, 0, .34, .65, 1.4, M(0x1c2c48, {roughness: .15}), g); for(const q of [-1.6, -.9, 2.8]) for(const k of [-.8, .8]){ const y = put(new T.CylinderGeometry(.42, .42, .3, 24), M(0x1b2536), q, .42, k, g); y.rotation.x = Math.PI / 2 } };
  const rack = (x, z, n, m = 4) => { for(let i = 0; i <= n; i++) for(const k of [-.75, .75]) box(x + i * 2.4, 0, z + k, .13, m * 1.45, .13, M(C.blue)); for(let l = 0; l < m; l++){ box(x + n * 1.2, .2 + l * 1.45, z, n * 2.4, .12, 1.6, M(C.amber)); for(let i = 0; i < n; i++) for(let k = 0; k < 2; k++) if(rnd() < .86){ const b = .65 + rnd() * .5; box(x + i * 2.4 + .68 + k * 1.06, .32 + l * 1.45, z, .92, b, 1.15, M(pick([C.box, C.box, C.box2, C.white, C.teal]))) } } };
  let cam;
  if(name === "hall"){ light("#f4f8ff", "#cddcf3", 26); put(new T.PlaneGeometry(200, 200), new T.ShadowMaterial({color: 0x14305c, opacity: .3}), 0, 0, 0).rotation.x = -Math.PI / 2;
    for(let k = 0; k < 4; k++) rack(-4, -13 + k * 5.2, 9, 4);
    for(let k = 0; k < 3; k++) box(6, .01, -10.4 + k * 5.2, 26, .02, .12, M(C.amber));
    box(3, .5, 9, 24, .25, 1.6, M(0x2a3c5e)); for(let i = 0; i < 40; i++){ const y = put(new T.CylinderGeometry(.14, .14, 1.5, 16), M(C.steel, {metalness: .5, roughness: .3}), -8.6 + i * .6, .84, 9); y.rotation.x = Math.PI / 2 } for(let i = 0; i < 8; i++) box(-7 + i * 3, 0, 9, .2, .5, 1.3, M(0x2a3c5e));
    for(let i = 0; i < 7; i++) box(-7 + i * 3.3, .98, 9, 1.25, .75 + rnd() * .5, 1.05, M(pick([C.box, C.box2, C.white, C.teal])));
    box(3.4, .9, 9, .28, 2.5, 2.3, glow(C.teal, .5)); box(3.4, 3.3, 9, .7, .3, 2.6, M(C.navy));
    const g = new T.Group(); g.position.set(-8.5, 0, 3.6); g.rotation.y = .5; sc.add(g); box(0, .4, 0, 2, 1, 1.25, M(C.coral), g); box(-.8, 1.4, 0, .4, .5, 1.2, M(C.coral), g); for(const k of [-.55, .55]){ box(.9, .4, k, .1, 3.1, .1, M(0x2a3c5e), g); box(-.7, 1.4, k, .1, 1.5, .1, M(0x2a3c5e), g); box(1.9, .5, k * .6, 1.7, .08, .16, M(0x2a3c5e), g) } box(.05, 2.9, 0, 1.7, .1, 1.3, M(0x2a3c5e), g); box(1.95, .6, 0, 1.25, 1.1, 1.1, M(C.box), g); for(const q of [-.65, .65]) for(const k of [-.6, .6]){ const y = put(new T.CylinderGeometry(.36, .36, .26, 24), M(0x1b2536), q, .36, k, g); y.rotation.x = Math.PI / 2 }
    const t = glow(C.teal, .9); arc([3.4, 3.6, 9], [2, 6.2, 2.6], 3, t); arc([3.4, 3.6, 9], [10, 6.2, 2.6], 4, t); arc([2, 6.2, 2.6], [8, 6.2, -7.8], 3, t); arc([10, 6.2, 2.6], [15, 6.2, -7.8], 3.4, t);
    cam = new T.PerspectiveCamera(32, w / h, .1, 200); cam.position.set(-19, 19, 32); cam.lookAt(1.6, 1.2, .6) }
  if(name === "sites"){ light("#f7faff", "#dbe6f7", 22); const isle = (x, z, c, f) => { cyl(x, -.6, z, 4.6, .6, M(C.white)); cyl(x, -.95, z, 4.6, .35, M(c)); f(x, z) }, tree = (x, z) => { cyl(x, 0, z, .1, .5, M(0x8a6242)); put(new T.IcosahedronGeometry(.55, 1), M(0x3fb68b), x, .95, z) };
    put(new T.PlaneGeometry(200, 200), new T.ShadowMaterial({color: 0x14305c, opacity: .25}), 0, -.95, 0).rotation.x = -Math.PI / 2;
    const hall = (x, z, c) => { box(x - .6, 0, z - 1, 5, 2.2, 3, M(0xf2f5fb)); box(x - .6, 2.2, z - 1, 5.2, .28, 3.2, M(c)); for(let i = 0; i < 3; i++) box(x - 2.1 + i * 1.5, 0, z + .52, 1, 1.35, .06, M(0x2a3c5e)); for(let i = 0; i < 3; i++) box(x - 2 + i * 1.5, 2.48, z - 1, .8, .18, 1.6, M(C.navy, {roughness: .2})) };
    isle(-7, 2.5, C.blue, (x, z) => { hall(x, z, C.blue); truck(x + .2, z + 2.6, .1, C.blue, .55); tree(x + 3, z + .6); tree(x + 3.3, z - .9) });
    isle(7, 3.2, C.teal, (x, z) => { hall(x, z, C.teal); truck(x - .4, z + 2.6, -.1, C.teal, .55); tree(x + 3, z + .4); tree(x - 3.4, z + 1.6) });
    isle(.4, -7.2, C.amber, (x, z) => { box(x - 1, 0, z, 2.2, 5.2, 2.2, M(0xf2f5fb)); for(let i = 0; i < 5; i++) box(x - 1, .5 + i * .95, z, 2.26, .42, 2.26, M(0x2f4a78, {roughness: .15})); box(x + 1.6, 0, z + .4, 2.2, 2.6, 2, M(0xf2f5fb)); for(let i = 0; i < 2; i++) box(x + 1.6, .6 + i * .95, z + .4, 2.26, .42, 2.06, M(0x2f4a78, {roughness: .15})); box(x - 1, 5.2, z, 2.4, .2, 2.4, M(C.amber)); tree(x - 3, z + 1.6); tree(x + 3.2, z + 2) });
    const t = glow(C.teal, .7), b = glow(C.blue, .6), a = glow(C.amber, .5); arc([-7, 2.8, 1.4], [6.4, 2.8, 2.2], 5, t, .1); arc([-7, 2.8, 1.4], [-.6, 5.4, -7.2], 4, b, .1); arc([6.4, 2.8, 2.2], [-.6, 5.4, -7.2], 4, a, .1);
    cam = new T.PerspectiveCamera(28, w / h, .1, 200); cam.position.set(0, 23, 34); cam.lookAt(0, .6, -.6) }
  if(name === "core"){ light("#16356a", "#0c1f42", 20, .9); const fl = put(new T.PlaneGeometry(200, 200), new T.ShadowMaterial({color: 0x000814, opacity: .45}), 0, 0, 0); fl.rotation.x = -Math.PI / 2; const gr = new T.GridHelper(120, 80, 0x2f5596, 0x24457c); gr.position.y = .02; sc.add(gr);
    for(let i = 0; i < 4; i++){ cyl(0, .3 + i * 1.25, 0, 2.5, .95, M(i % 2 ? 0x2f6fed : 0x3f80ff, {roughness: .25})); cyl(0, 1.25 + i * 1.25, 0, 2.38, .3, glow(C.teal, .9)) } cyl(0, 0, 0, 3.4, .3, M(0x20407a));
    const N = [[-7.6, 3.6, C.teal, 14], [7.6, 3.6, C.coral, 19], [3.6, -7.6, C.amber, 9]];
    for(const [x, z, c, n] of N){ box(x, 0, z, 6, .35, 5, M(0x20407a)); let k = 0; for(let i = 0; i < 5 && k < n; i++) for(let j = 0; j < 4 && k < n; j++, k++) box(x - 2.2 + i * 1.1, .35, z - 1.6 + j * 1.07, .8, .5 + rnd() * 1.9, .8, M(c, {roughness: .35})); for(const q of [-.55, 0, .55]) arc([x * .8 + q, 1.6, z * .8 + q * .4], [q, 5.3, 0], 2.2, glow(c, .8), .055) }
    cam = new T.PerspectiveCamera(32, w / h, .1, 200); cam.position.set(-1, 25, 29); cam.lookAt(.2, .9, -.6) }
  if(name === "route"){ light("#f4f8ff", "#d3e0f5", 30); put(new T.PlaneGeometry(300, 300), new T.ShadowMaterial({color: 0x14305c, opacity: .28}), 0, 0, 0).rotation.x = -Math.PI / 2;
    box(0, 0, 0, 120, .06, 5.2, M(0x34476b)); for(let i = -30; i < 30; i++) box(i * 2.2, .07, 0, 1.1, .02, .16, M(C.white));
    truck(-13, 1.35, 0, C.blue, .95); truck(3, 1.35, 0, C.teal, .95); truck(13.5, -1.35, Math.PI, C.coral, .95); truck(-5, -1.35, Math.PI, C.amber, .95);
    const hut = (x, c) => { box(x, 0, -6.4, 6.4, 2.6, 3.4, M(0xf2f5fb)); box(x, 2.6, -6.4, 6.7, .3, 3.7, M(c)); for(let i = 0; i < 4; i++) box(x - 2.2 + i * 1.5, 0, -4.68, 1, 1.6, .06, M(0x2a3c5e)) }; hut(-15.5, C.blue); hut(0, C.teal); hut(15.5, C.amber);
    for(const x of [-9.6, -8.2, -6.6, 6.4, 8, 9.4, 21, 22.6, -21, -22.4]){ cyl(x, 0, -6 - rnd() * 1.6, .12, .7, M(0x8a6242)); put(new T.IcosahedronGeometry(.85, 1), M(0x3fb68b), x, 1.35, -6.6) }
    const t = glow(C.teal, .7); arc([-15.5, 3, -6.4], [0, 3, -6.4], 2.6, t, .09); arc([0, 3, -6.4], [15.5, 3, -6.4], 2.6, t, .09);
    cam = new T.PerspectiveCamera(17, w / h, .1, 200); cam.position.set(0, 15, 32); cam.lookAt(0, 1.1, -2.6) }
  re.render(sc, cam); const o = document.createElement("canvas"); o.width = w; o.height = h; const x = o.getContext("2d"), g = x.createLinearGradient(0, 0, 0, h); g.addColorStop(0, ground[0]); g.addColorStop(1, ground[1]); x.fillStyle = g; x.fillRect(0, 0, w, h); x.drawImage(cv, 0, 0); return o.toDataURL("image/jpeg", .9);
}

(async () => {
  fs.mkdirSync(OUT, {recursive: true});
  const br = await chromium.launch({args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]});
  await Promise.all(Object.entries(SIZES).map(async ([name, [w, h]]) => { const p = await br.newPage(); p.on("pageerror", e => console.log("FEHLER", e.message)); await p.addScriptTag({path: THREE_JS});
    const d = await p.evaluate(draw, [name, w, h]); fs.writeFileSync(path.join(OUT, name + ".jpg"), Buffer.from(d.split(",")[1], "base64")); console.log(name) }));
  await br.close();
})().catch(e => { console.error(e); process.exit(1) });
