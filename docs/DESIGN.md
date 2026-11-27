# SourceProof — Design Spec

## 1. Concept (one paragraph)
**"The Lens on the Desk."** A late-afternoon study desk in warm saffron light: a brass-rimmed reading lens on a small arm focuses a shaft of sunlight onto a stack of real paper sheets. Every citation you check becomes one sheet; the lens travels the stack and each sheet's edge-tab lights up in its verdict colour. The metaphor is *focused light on evidence*: the tool does not guess, it looks closely at the source. Look: vivid sunset-plum atmosphere (not navy, not white), glass and brass with physically based materials, cream type, crisp cyan action colour. Motion is slow, optical and confident — focus pulls, light sweeps, paper settling — never bouncy.

## 2. Palette (all text pairs checked ≥ 4.5:1)

| Token | Hex | Role |
|---|---|---|
| `--plum-ink` | `#2E0B2C` | deepest background, scene fog colour, panel base (at 78% alpha + blur) |
| `--sunset-plum` | `#7A1E5C` | background gradient mid, panel borders/hover |
| `--ember` | `#FF6B35` | background gradient warm edge, brand mark, focus ring halo |
| `--saffron-beam` | `#FFC233` | light beam, progress bar, evidence highlight background (text on it = plum-ink, 10.8:1) |
| `--lens-cyan` | `#2BE0F0` | PRIMARY action button fill (text plum-ink, 10.8:1), links, keyboard focus ring |
| `--cream` | `#FFF3E3` | body text on plum panels (16.0:1 on plum-ink; 8.8:1 on sunset-plum) |
| `--leaf` | `#2FE08A` | SUPPORTED |
| `--signal-coral` | `#FF4D6D` | NOT_SUPPORTED, error banners |

Derived: PARTIAL = `--saffron-beam` `#FFC233`; UNVERIFIABLE = `#B9A7C2` (lilac grey); NOT_FOUND = `#B9A7C2` fill + 2 px dashed `--signal-coral` outline. Verdict chips are filled with the colour and use `--plum-ink` text (leaf 10.1, saffron 10.8, lilac 7.8, coral 5.4 : 1). Never rely on colour alone: every chip carries an icon + word (✓ Supported, ◐ Partial, ✕ Not supported, ? Can't verify, ⌀ Not found).

Page background (behind canvas, also the no-WebGL fallback): `radial-gradient(120% 90% at 70% 20%, #FF6B35 0%, #7A1E5C 45%, #2E0B2C 100%)`. White never exceeds ~10% of any viewport.

## 3. Type, spacing, shape
- Display: **Fraunces** (OFL, variable, opsz 72, weight 600, `SOFT 50`) — headline, verdict counts, panel titles.
- UI/body: **IBM Plex Sans** (OFL) 400/500/600; DOIs/IDs use `font-variant-numeric: tabular-nums` with Plex Sans (no third font).
- Self-host woff2 in `static/fonts/`, `font-display: swap`, preload the two files used above the fold.
- Type scale (rem): 0.8125 / 0.9375 / 1.0625 / 1.375 / 2 / 3.25 (hero, clamp to 2.25 on mobile).
- Spacing scale (px): 4, 8, 12, 16, 24, 32, 48, 72.
- Radius: 14 px panels, 10 px buttons, 999 px chips. Panels: `background: rgb(46 11 44 / .78); backdrop-filter: blur(14px) saturate(1.3); border: 1px solid rgb(255 243 227 / .14); box-shadow: 0 24px 60px -20px rgb(0 0 0 / .55)`.

## 4. The 3D scene (`static/js/scene.js`, budget 2 h)

Three.js **r170** via import map pinned to `https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js` and `.../examples/jsm/` for addons (`RoomEnvironment` only). Vendoring optional: copy those two files to `static/vendor/three/` and switch the import map. No GSAP needed (write a tiny `tween(from,to,ms,ease)` helper); if used, pin `gsap@3.12.5`.

Scene graph (all procedural, PBR `MeshPhysicalMaterial`/`MeshStandardMaterial`, env map from `PMREMGenerator.fromScene(new RoomEnvironment(), 0.04)`):
1. **Desk** — `BoxGeometry(14, 0.4, 8)`, walnut: base colour `#5A2E1E`, roughness 0.55, clearcoat 0.4, clearcoatRoughness 0.3; procedural wood grain via a 512×512 `CanvasTexture` (stretched sine bands + noise) used as `map` and `roughnessMap`.
2. **Paper stack** — N sheets (N = citation count, 6 idle, max 15): `BoxGeometry(2.1, 0.012, 2.97)` (A4 ratio), stacked with 0.014 spacing, each with small random yaw ±3°, xz offset ±0.04; material `MeshPhysicalMaterial({color:#FFF3E3, roughness:0.85, sheen:0.6, sheenColor:#FFE2B8})`; a faint ruled-lines `CanvasTexture` on the top sheet. Each sheet has an **edge tab** (`BoxGeometry(0.18,0.016,0.5)`) protruding from the right edge, default lilac `#B9A7C2`, emissive set to the verdict colour when that citation finishes (emissiveIntensity 0 → 0.9).
3. **Reading lens** — glass: `LatheGeometry` of a biconvex profile (radius 0.9, centre thickness 0.16, 48 segments), `MeshPhysicalMaterial({transmission:1, ior:1.52, thickness:0.3, roughness:0.02, attenuationColor:#FFE9C2, attenuationDistance:3})`. Rim: `TorusGeometry(0.92, 0.05, 24, 96)` brass `color:#C9963B, metalness:1, roughness:0.28`. Handle/arm: two `CylinderGeometry` segments + a `SphereGeometry` joint, same brass, mounted on a small round brass base on the desk.
4. **Sunbeam** — a `ConeGeometry(1.0, 7, 48, 1, true)` from upper-left window direction narrowing to the lens, then a short narrow cone from lens to paper focus. Custom `ShaderMaterial`: additive blending, `depthWrite:false`, colour `#FFC233`, alpha = fresnel(view·normal) × lengthwise falloff × 0.35. Focus spot on the top sheet: a `PlaneGeometry(0.6,0.6)` with radial gradient texture, additive, pulsing 0.85–1.0.
5. **Dust motes** — `Points` inside the beam only, **max 300** (150 on mobile, 0 under reduced motion), size 0.015, slow brownian drift, additive saffron. This is the only particle system.
6. **Lights** — `DirectionalLight #FFD08A` intensity 3.2 from the window direction with shadows (`PCFSoftShadowMap`, map 1024, only desk/paper/lens cast/receive); `HemisphereLight(#FF8A5C, #2E0B2C, 0.6)`; renderer `ACESFilmicToneMapping`, exposure 1.1, `outputColorSpace = SRGBColorSpace`. Fog `#2E0B2C` near 12 far 26.
7. **Camera** — `PerspectiveCamera(35)`, 3/4 view looking down at the stack from front-right, slow idle orbit ±4° over 20 s. Mouse/touch parallax ±1.5°.

Framing rule: the stack + lens sit in the **centre 40%** of the viewport on desktop (exactly the gap between the two side rails), and in the top band on mobile. Recompute camera offset on resize with `camera.setViewOffset` so the subject is centred in the visible gap, not the full window.

Performance: `renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75))`; pause render loop when tab hidden or when canvas is off-screen (IntersectionObserver); target 60 fps desktop, 30 fps fallback (if 3 consecutive seconds < 40 fps, disable shadows then halve motes). Lazy init: `scene.js` dynamic-imported after first paint (`requestIdleCallback`, timeout 1200 ms); until then the poster image shows.
Fallback: if `!WebGL2` or init throws or `?nowebgl=1` → keep `static/img/hero-poster.webp` (a screenshot of the scene captured by the engineer) as CSS background with a subtle CSS-only light sweep (disabled under reduced motion).
**Forbidden in the scene:** bottles, glasses of drink, barrels, kegs, smoke, candles that read as bar decor. A lens and paper only.

Scene API exported to UI (`scene.js`):
```js
export async function initScene(canvas, {reducedMotion}) // returns controller
controller.setSheets(n)                 // rebuild stack (n ≤ 15)
controller.focusSheet(i)                // lens glides to sheet i (600 ms ease-in-out)
controller.setVerdict(i, verdict)       // tab lights with verdict colour
controller.complete(counts)             // signature completion moment
controller.error()                      // beam dims to 40% for 800 ms, coral flicker on rim
```

## 5. Signature hero moment
On **Check citations**: the beam brightens (0.35 → 0.6 alpha, 500 ms), the camera pulls focus (slight dolly-in 6%), and the lens sweeps along the stack sheet by sheet in sync with the NDJSON `step`/`result` events; each finished sheet's tab ignites in its verdict colour. On `done`: the top sheets fan out 8° like a hand riffling pages, the beam settles on the first non-green sheet (the one the student should fix first), and the right rail's summary counter rolls up. Total ≤ 1.6 s after the final result. Reduced motion: no sweep or fan, tabs just switch colour.

## 6. Layout

### Desktop (≥ 1100 px)
```
┌───────────────────────────────────────────────────────────────────────────────┐
│ [◎ SourceProof]  Check that your citations exist and say what you claim. [How it works] │  top bar 56px, transparent
├──────────────┬──────────────────────────────────────────┬────────────────────┤
│ LEFT RAIL     │                                          │ RIGHT RAIL         │
│ 360px         │        3D SCENE (always visible,         │ 400px              │
│ Input dock    │        lens + paper stack centred)       │ Results            │
│  or Compare   │                                          │                    │
│  panel        │                                          │                    │
├──────────────┴──────────────────────────────────────────┴────────────────────┤
│ Honesty strip (40px): What this tool cannot tell you  ▸                        │
└───────────────────────────────────────────────────────────────────────────────┘
```
- Rails float 24 px from the edges, max height `calc(100vh - 56 - 40 - 48)`, scroll internally. Centre ≥ 40% of width stays empty of UI.
- Left rail = **Input dock** before a run; after a result row is clicked it swaps (crossfade 220 ms) to the **Compare panel**; a "← Edit input" tab returns to the dock.
- Between 760–1100 px: right rail 340 px, left rail collapses to a 64 px icon strip that expands as a drawer over the left 40% only.

### Mobile (< 760 px)
Scene band on top: 34vh, fixed, lens centred. Below it a single scrolling sheet (rounded top, plum glass) with tabs: **Input · Results · Compare**. Primary button sticky at the bottom of the sheet (56 px). When the user scrolls the sheet up, the scene band shrinks to 18vh but never disappears.

### Components
- **Input dock**: segmented control `Whole essay | Claim + reference list` (default Whole essay) · textarea (12 rows, placeholder showing a real example line) · ghost button **Load sample essay** · primary **Check citations** (lens-cyan, full width, 48 px, icon ◎). Under the button: "Free · no sign-up · nothing stored except a public-metadata cache".
- **Results rail**: summary bar (five verdict chips with counts — the "relationships" view) · progress line · list of rows. Row = verdict chip, sentence (2-line clamp), paper title + year (or "No matching paper"), confidence pill (e.g. `86%`), chevron. Rows grouped under headings in this order: **Needs attention** (NOT_SUPPORTED, NOT_FOUND), **Check manually** (UNVERIFIABLE, PARTIAL), **Looks good** (SUPPORTED). Footer actions: **Copy report** (Markdown) · **Retry failed only** (visible only if any `retryable`).
- **Compare panel (D4)**: two labelled columns stacked on narrow widths: **Your sentence** (left) | **What the abstract says** (right). The evidence sentence is highlighted with saffron background + plum text and auto-scrolled into view; a vertical connector line links the claim to the highlight. Below: verdict chip + one-line reason + "Why this label?" (calibration rule in plain words, e.g. "AI said supported at 62% — below our 70% bar, so shown as Partial"). Metadata row: source badge (Crossref/OpenAlex/Semantic Scholar), DOI link, abstract source, `cached` badge. For NOT_FOUND: caveat + **Nearest real papers** list (up to 3, title/year/DOI/"Use this reference" copies an APA line). For UNVERIFIABLE/no_abstract: **Open paper ↗** button.
- **Honesty strip** (always visible, expandable): "SourceProof reads abstracts, not full papers · 'Not found' is not proof of fake — books, reports and web pages are often missing from scholarly indexes · It cannot judge whether a source is good quality · Always read the paper before you rely on it."

## 7. States (D2: every state uses the same panel, chip, and colour system)

| State | Rail content | Scene |
|---|---|---|
| Empty | Input dock with sample button pulsing once after 3 s idle (not under reduced motion); Results rail shows a 3-step explainer: Exists? → Abstract → Supports? | idle orbit, 6 blank sheets |
| Parsing | button → spinner "Finding citations…"; textarea read-only | beam brightens |
| Progress | rows appear as skeletons immediately after `parsed` (one per citation, numbered c1..cN); each row shows live step text: "Looking up paper… / Reading abstract… / Comparing…" and "Retrying (2/3)…" or "Crossref busy → trying OpenAlex" when trace says so | lens sweeps per sheet |
| Result per row | chip fades in, row reorders into its group (FLIP, 250 ms) | tab ignites |
| Completion | summary banner: "6 citations checked in 9.4 s — 3 look good, 2 need attention, 1 check manually." + **Fix the first issue →** (opens compare for first non-green) | fan + settle |
| Per-citation error (F1) | row chip grey "? Can't verify — sources busy", reason line, small **Retry** icon button; other rows untouched | that tab blinks coral once |
| AI error (F2) | grey chip "? Can't verify — AI answer was unreadable, we didn't guess" | — |
| No abstract (F3) | grey chip "? Can't verify — no abstract available", **Open paper ↗** | — |
| Request error | coral banner inside the rail (never a modal): `no_citations` → "We couldn't find citations. Try one per line like: *Sentence [Author, Year, DOI]*" + **Show example**; `too_many_citations`; network down → "You're offline. Your input is saved." | `error()` dim |
| Simulated fault | small badge "Simulated fault (demo)" on affected row | — |

Input text and the last results are saved to `localStorage` (`sp:last`) so a reload or network failure never loses work.

## 8. D1 / D3 specifics
- **D1 key actions stand out**: exactly one lens-cyan filled button on screen at a time (Check citations → later Fix the first issue). All other actions are ghost/outline cream.
- **D3 burden removed**: *"Paste your whole essay — we find the citations."* The student does not reformat anything: in-text `(Author, Year)` or `[n]` cites are linked to the reference list automatically (SPEC §5.1), and the parsed list is shown as numbered rows before checking finishes, so they can see what was found. Secondary D3 (optional, low risk because candidates are already fetched): **Nearest real papers** for NOT_FOUND citations with one-click copy of a corrected reference.

## 9. Motion language
- Easing: `cubic-bezier(.22,.8,.2,1)` (optical ease-out) for UI; `easeInOutSine` for camera/lens.
- Durations: micro 140 ms, panel 220 ms, row reorder 250 ms, lens glide 600 ms, completion ≤ 1.6 s.
- Light, not bounce: elements arrive by opacity + 8 px translate; no scale-pop, no confetti.
- `prefers-reduced-motion: reduce` → no camera orbit/parallax, no motes, no sweep/fan, UI transitions become 0–80 ms opacity only; scene renders one static frame (or poster).

## 10. Accessibility
- Contrast ≥ 4.5:1 for all text (table §2); focus ring 3 px `--lens-cyan` + 2 px plum offset.
- Full keyboard path: Tab order top bar → mode toggle → textarea → sample → Check → results rows (`role="list"`, each row a `button`) → compare panel. `Enter` on a row opens Compare and moves focus to its heading; `Esc` returns to the row. Shortcut `Ctrl/⌘+Enter` in textarea = Check.
- Live region `aria-live="polite"` announces "Citation 3 of 6: Not supported".
- Canvas `aria-hidden="true"`; all scene information duplicated in the UI.
- Touch targets ≥ 44 px. Layout works at 200% zoom.

## 11. Demo-video framing notes
Record at 1920×1080, browser zoom 100%. Shots: (1) empty state 3 s with scene; (2) Load sample → Check → lens sweep; (3) completion banner; (4) click a red row → compare panel highlight; (5) NOT_FOUND with nearest real papers; (6) fault demo with "Simulated fault" badge, showing earlier rows preserved and Retry failed only.
