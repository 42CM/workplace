"use strict";
/* Light of the time journey: the same glass as in the rest of the app (web/glass.js, web/glass.css).
   Weeks in side light, milestones in front of the chosen background picture, the climb in the golden hour.
   The scenes are built by zeitreise.js. Here they only get their colours, once after they are built. Loaded together with zeitreise.js. */
window.JLOOK = (() => {
 const dark = () => !!(window.Glass && Glass.isDark()), BLUE = "#1f4fd0";
 const LANE = {success: "#a86f00", made: "#0b7a5e", shaped: "#1f5fb0", low: "#b5400f", special: "#6a4bc0"};
 /* Title of a milestone: text, field, line below, sign. On a dark picture the bright lane colours stay. */
 const title = lane => dark() ? {ink: "#f4f6ff", field: "#141c38d9", sub: "#c3cdf0", sign: LM.LANES[lane][2]} : {ink: "#10141c", field: "#ffffffe6", sub: "#4b5361", sign: LANE[lane]};
 const STAR = {"#e6ebff": [BLUE, .9], "#b9c3ff": ["#3f6fe0", .8], "#8f9ae0": ["#5580de", .7], "#ffffff": ["#ffffff", .9]}, GLOW = {26: [.75, "#ffe3a0"], 11: [1], 60: [.5, "#ffffff"]};
 /* Light that adds up is invisible on a bright sky, so by day stars and glows are painted as colour */
 function day(root){ if(dark()) return; root.traverse(o => { const m = o.material; if(!m || m.userData.day) return;
  if(o.isLine || o.isLineSegments){ m.userData.day = 1; m.color.set(BLUE); return }
  if(m.blending !== THREE.AdditiveBlending) return; m.userData.day = 1; m.blending = THREE.NormalBlending;
  if(o.isPoints){ const s = STAR["#" + m.color.getHexString()]; if(s){ m.color.set(s[0]); m.opacity = s[1] } else { m.opacity = .85; m.color.lerp(new THREE.Color(BLUE), .12) } }
  else if(o.isSprite){ if(o.scale.x > 9){ const g = GLOW[Math.round(o.scale.x)] || [.7]; m.opacity *= g[0]; if(g[1]) m.color.set(g[1]) } else { const h = {}; m.color.getHSL(h); if(h.l > .9 && o.scale.x < 2) m.color.set(BLUE) } } }) }
 /* The whole night sky by day: brighter light and the spiral as a white band with a fine blue line. at(w, d): a point of the spiral, d beside it */
 function sky(s, at, from, to){ s.background = null; if(dark()) return;
  s.traverse(o => { if(o.isHemisphereLight){ o.intensity = 1.5; o.color.set("#ffffff"); o.groundColor.set("#b9b4c8") } else if(o.isDirectionalLight) o.intensity = 2.9 });
  const band = (h, c, o, y) => { const v = []; for(let w = from; w < to; w += .15){ const q = (u, d) => { const [x, z] = at(u, d); return [x, y, z] }, a = q(w, -h), b = q(w, h), c_ = q(w + .15, -h), d = q(w + .15, h); v.push(...a, ...b, ...c_, ...b, ...d, ...c_) }
   const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(v, 3)); const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({color: c, transparent: true, opacity: o, side: THREE.DoubleSide, depthWrite: false})); m.renderOrder = -3; s.add(m) };
  band(1.5, "#ffffff", .4, -.25); band(.035, BLUE, .5, -.2); day(s) }
 /* The golden hour: every colour of the landscape moves a little towards warm light. Signs and pictures keep theirs. */
 function hill(s){ const tone = new THREE.Color("#f3d9c4"), k = .3, mats = new Set(); s.traverse(o => { if(o.isMesh) [].concat(o.material).forEach(m => m.color && !m.map && mats.add(m)) });
  mats.forEach(m => { if(!m.vertexColors) return void m.color.lerp(tone, k); m.onBeforeCompile = sh => { sh.fragmentShader = sh.fragmentShader.replace("#include <color_fragment>", `#include <color_fragment>\n diffuseColor.rgb = mix(diffuseColor.rgb, vec3(${[tone.r, tone.g, tone.b].map(x => x.toFixed(3)).join()}), ${k.toFixed(2)});`) } }) }
 return {dark, title, day, sky, hill} })();
