// "The Lens on the Desk": procedural Three.js scene. Lazy-loaded by main.js; any failure falls back to the poster.
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const VERDICT = { SUPPORTED: 0x2fe08a, PARTIAL: 0xffc233, NOT_SUPPORTED: 0xff4d6d, UNVERIFIABLE: 0xb9a7c2, NOT_FOUND: 0xb9a7c2 };
const BRASS = 0xc9963b;
const DEG = Math.PI / 180;
const easeIO = (t) => 0.5 - 0.5 * Math.cos(Math.PI * t); // easeInOutSine

// tiny tween helper (no GSAP)
const tweens = new Set();
function tween(from, to, ms, set, done) {
  if (ms <= 0) { set(to); done?.(); return; }
  tweens.add({ from, to, ms, set, done, t0: performance.now() });
}
function stepTweens(now) {
  for (const t of [...tweens]) {
    const k = Math.min(1, (now - t.t0) / t.ms);
    t.set(t.from + (t.to - t.from) * easeIO(k));
    if (k >= 1) { tweens.delete(t); t.done?.(); }
  }
}

function woodTexture() {
  const c = document.createElement("canvas"); c.width = c.height = 512;
  const g = c.getContext("2d");
  g.fillStyle = "#5A2E1E"; g.fillRect(0, 0, 512, 512);
  let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  for (let y = 0; y < 512; y++) {
    const band = Math.sin(y * 0.09 + Math.sin(y * 0.013) * 5) * 0.5 + 0.5;
    g.fillStyle = `rgba(${band > 0.5 ? "255,190,130" : "20,5,0"},${0.05 + band * 0.08})`;
    g.fillRect(0, y, 512, 1);
  }
  for (let i = 0; i < 2200; i++) { g.fillStyle = `rgba(0,0,0,${rnd() * 0.07})`; g.fillRect(rnd() * 512, rnd() * 512, 20 + rnd() * 80, 1); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(2, 1);
  return t;
}
function ruledTexture() {
  const c = document.createElement("canvas"); c.width = 256; c.height = 360;
  const g = c.getContext("2d");
  g.fillStyle = "#FFF3E3"; g.fillRect(0, 0, 256, 360);
  g.strokeStyle = "rgba(90,60,90,.28)"; g.lineWidth = 1;
  for (let y = 40; y < 340; y += 16) { g.beginPath(); g.moveTo(20, y); g.lineTo(236, y); g.stroke(); }
  g.strokeStyle = "rgba(255,77,109,.35)"; g.beginPath(); g.moveTo(40, 14); g.lineTo(40, 346); g.stroke();
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
function glowTexture() {
  const c = document.createElement("canvas"); c.width = c.height = 128;
  const g = c.getContext("2d"); const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  gr.addColorStop(0, "rgba(255,230,160,1)"); gr.addColorStop(0.35, "rgba(255,194,51,.55)"); gr.addColorStop(1, "rgba(255,194,51,0)");
  g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}

function beamMaterial(color = 0xffc233) {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: { uColor: { value: new THREE.Color(color) }, uIntensity: { value: 0.35 }, uFlip: { value: 0 } },
    vertexShader: `varying vec3 vN; varying vec3 vV; varying vec2 vUv;
      void main(){ vUv = uv; vec4 mv = modelViewMatrix * vec4(position,1.0); vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform vec3 uColor; uniform float uIntensity; uniform float uFlip; varying vec3 vN; varying vec3 vV; varying vec2 vUv;
      void main(){ float f = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), 1.4) * 0.6 + 0.1;
        float along = mix(vUv.y, 1.0 - vUv.y, uFlip); float fall = smoothstep(1.0, 0.0, along) ;
        gl_FragColor = vec4(uColor, f * fall * uIntensity); }`,
  });
}

/** Position a unit-height cylinder (radius via scale.x/z) between points a (bottom) and b (top). */
function placeBetween(mesh, a, b) {
  const d = new THREE.Vector3().subVectors(b, a); const len = d.length();
  mesh.position.copy(a).addScaledVector(d, 0.5);
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize());
  mesh.scale.y = len;
}

export async function initScene(canvas, opts = {}) {
  const reduced = !!opts.reducedMotion;
  const isMobile = !!opts.mobile;
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.setClearColor(0x000000, 0);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.1;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x2e0b2c, 12, 26);
  scene.environmentIntensity = 0.45;
  scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
  const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 60);
  const target = new THREE.Vector3(0.9, 0.9, -0.1);
  const camBase = new THREE.Vector3(5.2, 5.4, 6.6);

  // lights
  const sun = new THREE.DirectionalLight(0xffd08a, 3.2);
  sun.position.set(-5, 7, -3.5); sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -6, right: 6, top: 6, bottom: -6, near: 1, far: 22 });
  scene.add(sun, new THREE.HemisphereLight(0xff8a5c, 0x2e0b2c, 0.6));

  // desk
  const wood = woodTexture();
  const desk = new THREE.Mesh(new THREE.BoxGeometry(14, 0.4, 8), new THREE.MeshPhysicalMaterial({ color: 0x8a5a44, map: wood, roughnessMap: wood, roughness: 0.55, clearcoat: 0.4, clearcoatRoughness: 0.3 }));
  desk.position.y = -0.2; desk.receiveShadow = true; scene.add(desk);
  const TOP = 0;

  // paper stack
  const stack = new THREE.Group(); scene.add(stack);
  const ruled = ruledTexture();
  let sheets = [], tabs = [];
  const SHEET_Y = 0.014;
  function setSheets(n) {
    n = Math.max(1, Math.min(15, n || 6));
    stack.clear(); sheets = []; tabs = [];
    let seed = 11; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647) - 0.5;
    for (let i = 0; i < n; i++) {
      const mat = new THREE.MeshPhysicalMaterial({ color: 0xfff3e3, roughness: 0.85, sheen: 0.6, sheenColor: new THREE.Color(0xffe2b8), map: i === n - 1 ? ruled : null });
      const m = new THREE.Mesh(new THREE.BoxGeometry(2.1, 0.012, 2.97), mat);
      m.position.set(rnd() * 0.08, TOP + 0.006 + i * SHEET_Y, rnd() * 0.08); m.rotation.y = rnd() * 6 * DEG;
      m.castShadow = m.receiveShadow = true; stack.add(m); sheets.push(m);
      const tab = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.016, 0.5), new THREE.MeshStandardMaterial({ color: 0xb9a7c2, roughness: 0.6, emissive: 0x000000, emissiveIntensity: 0 }));
      const z = n === 1 ? 0 : -1.2 + (i * 2.4) / (n - 1);
      tab.position.set(1.14, 0, z); m.add(tab); tabs.push(tab);
      tab.position.y = 0; tab.userData.z = z;
    }
    state.verdicts = new Array(n).fill(null);
    state.lensZ = tabs[0].userData.z; state.lensTargetZ = state.lensZ;
  }

  // lens + arm
  const lensGroup = new THREE.Group(); scene.add(lensGroup);
  const prof = []; for (let i = 0; i <= 12; i++) { const r = (i / 12) * 0.9; prof.push(new THREE.Vector2(r, 0.08 * (1 - (r / 0.9) ** 2) + 0.005)); }
  for (let i = 12; i >= 0; i--) { const r = (i / 12) * 0.9; prof.push(new THREE.Vector2(r, -(0.08 * (1 - (r / 0.9) ** 2) + 0.005))); }
  const glass = new THREE.Mesh(new THREE.LatheGeometry(prof, 48), new THREE.MeshPhysicalMaterial({ color: 0xffffff, transmission: 1, ior: 1.52, thickness: 0.3, roughness: 0.02, attenuationColor: new THREE.Color(0xffe9c2), attenuationDistance: 3, transparent: false }));
  const brass = new THREE.MeshStandardMaterial({ color: BRASS, metalness: 1, roughness: 0.28, emissive: 0xff4d6d, emissiveIntensity: 0 });
  const rim = new THREE.Mesh(new THREE.TorusGeometry(0.92, 0.05, 24, 96), brass); rim.rotation.x = Math.PI / 2;
  lensGroup.add(glass, rim); glass.castShadow = true;
  const LENS_Y = 1.75;
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.6, 0.12, 40), brass); base.position.set(2.7, 0.06, -1.7); base.castShadow = true;
  const post = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 1, 20), brass);
  const joint = new THREE.Mesh(new THREE.SphereGeometry(0.11, 24, 16), brass); joint.position.set(2.7, 2.3, -1.7);
  const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 1, 20), brass);
  scene.add(base, post, joint, arm);
  placeBetween(post, new THREE.Vector3(2.7, 0.12, -1.7), joint.position);

  // beams
  const upper = new THREE.Mesh(new THREE.CylinderGeometry(1.0, 0.9, 1, 48, 1, true), beamMaterial()); upper.material.uniforms.uFlip.value = 0; scene.add(upper);
  const lower = new THREE.Mesh(new THREE.CylinderGeometry(0.88, 0.07, 1, 48, 1, true), beamMaterial()); lower.material.uniforms.uFlip.value = 1; scene.add(lower);
  const spot = new THREE.Mesh(new THREE.PlaneGeometry(0.7, 0.7), new THREE.MeshBasicMaterial({ map: glowTexture(), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  spot.rotation.x = -Math.PI / 2; scene.add(spot);
  const lightDir = new THREE.Vector3(-5, 7, -3.5).normalize();

  // dust motes (only particle system)
  let moteCount = reduced ? 0 : (isMobile ? 150 : 300);
  let motes = null, moteSeed = [];
  function buildMotes() {
    if (motes) { scene.remove(motes); motes.geometry.dispose(); }
    if (moteCount === 0) { motes = null; return; }
    const g = new THREE.BufferGeometry(); const pos = new Float32Array(moteCount * 3);
    moteSeed = Array.from({ length: moteCount }, () => ({ s: Math.random(), a: Math.random() * 6.28, r: Math.sqrt(Math.random()) * 0.85, sp: 0.02 + Math.random() * 0.05 }));
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    motes = new THREE.Points(g, new THREE.PointsMaterial({ color: 0xffc233, size: 0.015, sizeAttenuation: true, transparent: true, opacity: 0.8, blending: THREE.AdditiveBlending, depthWrite: false }));
    scene.add(motes);
  }
  buildMotes();

  const state = { verdicts: [], lensZ: 0, lensTargetZ: 0, intensity: 0.35, zoom: 1, fan: 0, time: 0, running: false, rimFlash: 0 };
  setSheets(6);
  const lensPos = new THREE.Vector3(); const focus = new THREE.Vector3(); const topBase = () => TOP + sheets.length * SHEET_Y + 0.01;

  function updateRig(dt) {
    const x = 1.1 + 0.0; const z = state.lensZ;
    lensGroup.position.set(x, LENS_Y, z); lensPos.copy(lensGroup.position);
    focus.set(x, topBase(), z);
    placeBetween(arm, joint.position, new THREE.Vector3(x + 0.92, LENS_Y, z));
    placeBetween(upper, lensPos.clone().addScaledVector(lightDir, 0.05), lensPos.clone().addScaledVector(lightDir, 7));
    upper.scale.x = upper.scale.z = 1;
    placeBetween(lower, focus, lensPos.clone().setY(LENS_Y - 0.1));
    upper.material.uniforms.uIntensity.value = state.intensity; lower.material.uniforms.uIntensity.value = state.intensity * 1.2;
    spot.position.set(x, topBase() + 0.003, z);
    const pulse = reduced ? 0.95 : 0.85 + 0.15 * Math.sin(state.time * 3);
    spot.material.opacity = pulse * Math.min(1, state.intensity / 0.35);
    brass.emissiveIntensity = state.rimFlash;
  }

  // sized to the visible gap between the rails
  function resize() {
    const w = canvas.clientWidth || innerWidth, h = canvas.clientHeight || innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const gap = opts.getGap ? opts.getGap() : { left: 0, right: w };
    const gapW = Math.max(200, gap.right - gap.left), centre = (gap.left + gap.right) / 2;
    // fit: the subject (about 7 wide) must fit the gap
    camera.fov = isMobile ? 38 : 35;
    // keep the whole subject inside the visible gap: pull the camera back when the gap is narrow
    state.fit = isMobile ? 1.25 : Math.max(1.3, Math.min(1.6, 900 / gapW));
    camera.setViewOffset(w, h, -(centre - w / 2), isMobile ? 0 : -h * 0.04, w, h);
    camera.updateProjectionMatrix();
    requestRender();
  }

  // camera orbit + parallax
  const mouse = { x: 0, y: 0 };
  if (!reduced) addEventListener("pointermove", (e) => { mouse.x = (e.clientX / innerWidth - 0.5) * 2; mouse.y = (e.clientY / innerHeight - 0.5) * 2; }, { passive: true });
  function placeCamera() {
    const orbit = reduced ? 0 : Math.sin((state.time * Math.PI * 2) / 20) * 4 * DEG;
    const par = reduced ? 0 : mouse.x * 1.5 * DEG;
    const off = camBase.clone().sub(target);
    off.applyAxisAngle(new THREE.Vector3(0, 1, 0), orbit + par);
    off.y += reduced ? 0 : -mouse.y * 0.2;
    off.multiplyScalar((state.fit || 1) / state.zoom);
    camera.position.copy(target).add(off); camera.lookAt(target);
  }

  // render loop control
  let raf = 0, visible = true, last = performance.now(), slowSince = 0, frames = 0, fpsT = performance.now(), degraded = false;
  function frame(now) {
    raf = 0;
    const dt = Math.min(0.1, (now - last) / 1000); last = now; state.time += dt;
    stepTweens(now);
    if (!reduced && motes) {
      const p = motes.geometry.attributes.position.array;
      for (let i = 0; i < moteSeed.length; i++) {
        const m = moteSeed[i]; m.s = (m.s + m.sp * dt * 0.5) % 1; m.a += dt * 0.15;
        const along = 7 * m.s; const base = lensPos.clone().addScaledVector(lightDir, along * 0.9);
        const r = m.r * 0.95;
        p[i * 3] = base.x + Math.cos(m.a) * r; p[i * 3 + 1] = base.y + Math.sin(m.a * 1.3) * 0.12; p[i * 3 + 2] = base.z + Math.sin(m.a) * r * 0.6;
      }
      motes.geometry.attributes.position.needsUpdate = true;
    }
    updateRig(dt); placeCamera();
    renderer.render(scene, camera);
    // adaptive quality
    frames++;
    if (now - fpsT >= 1000) {
      const fps = frames; frames = 0; fpsT = now;
      if (fps < 40) { slowSince += 1; } else slowSince = 0;
      if (slowSince >= 3 && !degraded) { degraded = true; renderer.shadowMap.enabled = false; sun.castShadow = false; moteCount = Math.floor(moteCount / 2); buildMotes(); scene.traverse((o) => { if (o.material) o.material.needsUpdate = true; }); }
    }
    if (!reduced && visible && !document.hidden) raf = requestAnimationFrame(frame);
  }
  function requestRender() {
    if (reduced) { if (!raf) raf = requestAnimationFrame((n) => { raf = 0; last = n; state.time = 0; updateRig(0.016); placeCamera(); renderer.render(scene, camera); }); }
    else if (!raf && visible && !document.hidden) { last = performance.now(); raf = requestAnimationFrame(frame); }
  }
  new IntersectionObserver((es) => { visible = es[0].isIntersecting; requestRender(); }).observe(canvas);
  document.addEventListener("visibilitychange", requestRender);
  new ResizeObserver(resize).observe(canvas);
  addEventListener("resize", resize);
  resize(); requestRender();

  // ---- controller API (DESIGN section 4)
  const ctl = {
    setSheets(n) { setSheets(n); requestRender(); },
    focusSheet(i) {
      if (i < 0 || i >= tabs.length) return;
      const z = tabs[i].userData.z;
      tween(state.lensZ, z, reduced ? 0 : 600, (v) => { state.lensZ = v; if (reduced) requestRender(); });
      state.lensTargetZ = z; if (reduced) requestRender();
    },
    setVerdict(i, verdict) {
      if (i < 0 || i >= tabs.length) return;
      state.verdicts[i] = verdict;
      const t = tabs[i]; t.material.emissive.setHex(VERDICT[verdict] || 0xb9a7c2); t.material.color.setHex(VERDICT[verdict] || 0xb9a7c2);
      tween(0, 0.9, reduced ? 0 : 400, (v) => { t.material.emissiveIntensity = v; if (reduced) requestRender(); });
    },
    begin() { tween(state.intensity, 0.6, reduced ? 0 : 500, (v) => { state.intensity = v; if (reduced) requestRender(); }); if (!reduced) tween(state.zoom, 1.06, 500, (v) => (state.zoom = v)); },
    complete() {
      const first = state.verdicts.findIndex((v) => v && v !== "SUPPORTED");
      if (first >= 0) ctl.focusSheet(first);
      tween(state.intensity, 0.35, reduced ? 0 : 600, (v) => { state.intensity = v; if (reduced) requestRender(); });
      if (!reduced) {
        tween(state.zoom, 1, 600, (v) => (state.zoom = v));
        const top = sheets.slice(-4);
        top.forEach((s, k) => { const r0 = s.rotation.y; tween(0, 1, 700 + k * 80, (v) => { s.rotation.y = r0 + Math.sin(v * Math.PI) * 8 * DEG * (k + 1) / top.length; }); });
      }
    },
    error() {
      if (reduced) { state.rimFlash = 0; return; }
      const from = state.intensity;
      tween(from, from * 0.4, 100, (v) => (state.intensity = v), () => tween(from * 0.4, from, 700, (v) => (state.intensity = v)));
      tween(0.9, 0, 800, (v) => (state.rimFlash = v));
    },
    dispose() { cancelAnimationFrame(raf); renderer.dispose(); },
  };
  ctl.state = state;
  return ctl;
}
