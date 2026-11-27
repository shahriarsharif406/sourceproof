import { getJSON, streamVerify, ApiError } from "./api.js";
import { el, renderSummary, renderList, renderCompare, reportMarkdown, VERDICTS, GROUPS } from "./ui.js";

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
const mobile = matchMedia("(max-width: 759px)");
const mid = matchMedia("(min-width: 760px) and (max-width: 1099px)");
const STORE = "sp:last";
const EXAMPLE = "Coral bleaching events have become more frequent. [Hughes et al., 2017, 10.1038/nature21707]";
const PLACEHOLDERS = {
  essay: "Paste your whole essay, including its References section. We find the citations for you.\n\nExample: ...recall drops after short sleep (Rivera & Chen, 2019).",
  pairs: "One claim per line, with its reference in brackets:\n" + EXAMPLE,
};

const S = { mode: "essay", phase: "empty", parsed: [], results: new Map(), steps: new Map(), summary: null, warnings: [], selected: null, health: null, scene: null };

// ------------------------------------------------------------ helpers
const announce = (t) => { $("live").textContent = ""; setTimeout(() => ($("live").textContent = t), 30); };
function setPhase(p) { S.phase = p; document.body.dataset.state = p; }
function setTab(t) { document.body.dataset.tab = t; document.querySelectorAll("#tabs button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tab === t))); }
function setBanner(html, action) {
  const b = $("banner");
  if (!html) { b.hidden = true; return; }
  b.replaceChildren(html);
  if (action) b.append(el("div", {}, el("button", { type: "button", text: action.label, onclick: action.fn })));
  b.hidden = false;
}
function persist() {
  try {
    localStorage.setItem(STORE, JSON.stringify({ text: $("input-text").value, mode: S.mode, parsed: S.parsed, results: [...S.results.values()], summary: S.summary, warnings: S.warnings }));
  } catch { /* storage full or disabled: work is still on screen */ }
}
function setMode(m) {
  S.mode = m;
  document.querySelectorAll(".seg button").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.mode === m)));
  $("input-text").placeholder = PLACEHOLDERS[m];
}
const idx = (id) => S.parsed.findIndex((c) => c.id === id);

function counts() {
  const c = Object.fromEntries(Object.keys(VERDICTS).map((k) => [k, 0]));
  S.results.forEach((r) => { c[r.verdict] += 1; });
  return c;
}
function render(animate = false) {
  $("explainer").hidden = S.parsed.length > 0;
  $("results").hidden = S.parsed.length === 0;
  if (!S.parsed.length) return;
  renderSummary($("summary"), counts());
  renderList($("list"), S.parsed, S.results, S.steps, { open: openCompare, retry: (ids) => run(ids) }, animate && !reduced);
  $("retry-btn").hidden = ![...S.results.values()].some((r) => r.retryable);
  const w = $("warnings");
  w.hidden = !S.warnings.length;
  w.textContent = S.warnings.join(" · ");
  const done = S.results.size, total = S.parsed.length;
  $("progress").hidden = S.phase !== "progress" && S.phase !== "parsing";
  $("bar-fill").style.width = total ? `${(100 * done) / total}%` : "0";
  $("progress-text").textContent = `Checked ${done} of ${total}`;
}
function doneBanner() {
  const c = counts(), t = S.results.size;
  const good = c.SUPPORTED, attn = c.NOT_SUPPORTED + c.NOT_FOUND, manual = c.UNVERIFIABLE + c.PARTIAL;
  const ms = S.summary ? S.summary.elapsed_ms : null;
  const secs = ms == null ? "?" : ms < 100 ? "<0.1" : (ms / 1000).toFixed(1);
  $("done-text").textContent = `${t} citation${t === 1 ? "" : "s"} checked in ${secs} s — ${good} look${good === 1 ? "s" : ""} good, ${attn} need${attn === 1 ? "s" : ""} attention, ${manual} check manually.`;
  $("done-banner").hidden = false;
  $("fix-btn").hidden = attn + manual === 0;
}
function firstIssue() {
  for (const [, vs] of GROUPS.slice(0, 2)) {
    const r = S.parsed.map((c) => S.results.get(c.id)).find((x) => x && vs.includes(x.verdict));
    if (r) return r;
  }
  return null;
}

// ------------------------------------------------------------ compare panel
let lastRow = null;
function openCompare(id) {
  const r = S.results.get(id);
  if (!r) return;
  S.selected = id;
  lastRow = document.querySelector(`.row[data-id="${id}"]`);
  renderCompare($("compare-title"), $("compare-body"), r, copyText);
  $("dock").hidden = true;
  $("compare").hidden = false;
  $("left").classList.remove("collapsed");
  if (mobile.matches) setTab("compare");
  $("compare-title").focus({ preventScroll: true });
  if (mobile.matches) $("layout").scrollTop = 0;
  S.scene?.focusSheet(idx(id));
}
function closeCompare() {
  $("compare").hidden = true;
  $("dock").hidden = false;
  S.selected = null;
  if (mobile.matches) setTab("input");
  $("input-text").focus({ preventScroll: true });
}
async function copyText(t) {
  try { await navigator.clipboard.writeText(t); announce("Copied"); } catch { announce("Copy failed. Select the text and copy it by hand."); }
}

// ------------------------------------------------------------ running a check
const STEP_TEXT = { resolve: "Looking up paper…", abstract: "Reading abstract…", judge: "Comparing…", parse: "Finding citations…" };
function onEvent(ev, retrying) {
  if (ev.type === "parsed") {
    if (!retrying) {
      S.parsed = ev.citations; S.results = new Map(); S.steps = new Map(); S.summary = null;
      S.warnings = ev.warnings || [];
      S.scene?.setSheets(S.parsed.length);
      setPhase("progress"); setTab("results");
      $("done-banner").hidden = true;
    }
    render();
  } else if (ev.type === "step") {
    let t = STEP_TEXT[ev.step] || "Working…";
    if (ev.status === "retry") t = `Retrying (${ev.attempts + 1}/3)…`;
    if (ev.status === "fallback") t = `${(ev.source || "Source").replace(/^./, (c) => c.toUpperCase()).replace("_", " ")} busy → trying next source`;
    if (ev.status === "injected_fault") t = "Simulated fault injected";
    S.steps.set(ev.id, t);
    if (ev.status === "start" && ev.step === "resolve") S.scene?.focusSheet(idx(ev.id));
    render();
  } else if (ev.type === "result") {
    const r = ev.result;
    S.results.set(r.id, r); S.steps.delete(r.id);
    const i = idx(r.id);
    S.scene?.focusSheet(i); S.scene?.setVerdict(i, r.verdict);
    if (r.retryable) S.scene?.error();
    announce(`Citation ${r.id.slice(1)} of ${S.parsed.length}: ${VERDICTS[r.verdict].say}`);
    render(true);
  } else if (ev.type === "done") {
    S.summary = ev.summary;
    if (!retrying) S.summary = ev.summary;
    else S.summary = { ...ev.summary, total: S.results.size };
  } else if (ev.type === "error") {
    throw new ApiError(ev.error.code, ev.error.message, 500);
  }
}

async function run(onlyIds) {
  const text = $("input-text").value;
  const retrying = Array.isArray(onlyIds);
  setBanner(null);
  if (text.trim().length < 10) { setBanner("Paste some text first (at least a sentence with a citation)."); return; }
  const btn = $("check-btn");
  btn.disabled = true; $("check-label").textContent = "Finding citations…";
  $("input-text").readOnly = true;
  if (!retrying) { setPhase("parsing"); }
  S.scene?.begin?.();
  if (mid.matches) { $("left").classList.add("collapsed"); $("drawer-toggle").setAttribute("aria-expanded", "false"); setTimeout(() => dispatchEvent(new Event("resize")), 260); }
  const body = { text, mode: S.mode, use_cache: true };
  if (retrying) { body.only_ids = onlyIds; body.citations = S.parsed; }
  const faults = retrying ? null : $("fault-select").value || null;
  if (retrying) setPhase("progress");
  try {
    await streamVerify(body, (ev) => onEvent(ev, retrying), faults);
    setPhase("done");
    doneBanner(); render(); persist();
    S.scene?.complete(counts());
  } catch (e) {
    S.scene?.error();
    if (e instanceof ApiError) {
      if (e.code === "no_citations") {
        setBanner(e.message.includes("Accepted") ? "We couldn't find citations. Try one per line like: Sentence [Author, Year, DOI]" : e.message,
          { label: "Show example", fn: () => { setMode("pairs"); $("input-text").value = EXAMPLE; setBanner(null); } });
      } else setBanner(e.message);
      setPhase(S.parsed.length ? "done" : "empty");
    } else {
      setBanner("You're offline or the server is unreachable. Your input is saved.");
      persist();
      setPhase(S.results.size ? "done" : "empty");
    }
    render();
  } finally {
    btn.disabled = false; $("check-label").textContent = S.results.size ? "Check again" : "Check citations";
    $("input-text").readOnly = false;
    $("progress").hidden = true;
  }
}

// ------------------------------------------------------------ scene (lazy, with poster fallback)
function webgl2() { try { return !!document.createElement("canvas").getContext("webgl2"); } catch { return false; } }
async function loadScene() {
  if (params.has("nowebgl") || !webgl2()) { return; }
  try {
    const m = await import("./scene.js");
    S.scene = await m.initScene($("scene"), { reducedMotion: reduced, mobile: mobile.matches, getGap });
    $("stage").classList.add("scene-ready");
    if (S.parsed.length) { S.scene.setSheets(S.parsed.length); S.parsed.forEach((c, i) => { const r = S.results.get(c.id); if (r) S.scene.setVerdict(i, r.verdict); }); }
  } catch (e) {
    console.warn("3D scene unavailable, using poster:", e);
    S.scene = null;
  }
}
/** Visible gap between the rails (px, in canvas coordinates) so the subject is centred there. */
function getGap() {
  if (mobile.matches) return { left: 0, right: innerWidth };
  const l = $("left").getBoundingClientRect(), r = $("right").getBoundingClientRect();
  return { left: l.right, right: r.left };
}

// ------------------------------------------------------------ wiring
async function init() {
  setMode("essay");
  try {
    S.health = await getJSON("/api/health");
    const chip = $("mode-chip");
    chip.hidden = false;
    if (S.health.mode === "demo_seed") {
      chip.replaceChildren(el("span", { class: "short", text: "DEMO-SEED" }), el("span", { class: "full", text: "DEMO-SEED · seeded demo data, not live" }));
      $("seed-note").textContent = "Demo-seed mode: no API key is set, so results come from a committed seed of invented fixture papers (the sample essay and demo cases), not live lookups. Set GEMINI_API_KEY for live checks.";
      $("seed-honesty").hidden = false;
    } else { chip.textContent = "LIVE"; chip.classList.add("live"); }
    $("fault-box").hidden = !S.health.faults_enabled;
  } catch { setBanner("Can't reach the server. Your input is saved locally."); }

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || "null");
    if (saved?.text) {
      $("input-text").value = saved.text; setMode(saved.mode || "essay");
      if (saved.parsed?.length && saved.results?.length) {
        S.parsed = saved.parsed; S.results = new Map(saved.results.map((r) => [r.id, r])); S.summary = saved.summary; S.warnings = saved.warnings || [];
        setPhase("done"); doneBanner(); render(); $("check-label").textContent = "Check again";
      }
    }
  } catch { /* corrupt saved state: ignore */ }

  document.querySelectorAll(".seg button").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
  document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => {
    setTab(b.dataset.tab);
    if (b.dataset.tab === "compare" && !S.selected) { $("dock").hidden = true; $("compare").hidden = false; $("compare-title").textContent = "Compare"; $("compare-body").replaceChildren(el("p", { text: "Pick a result in the Results tab to compare your sentence with the abstract." })); }
    if (b.dataset.tab === "input" && S.selected) closeCompare();
  }));
  $("sample-btn").addEventListener("click", async () => {
    try {
      const s = await getJSON("/api/sample");
      setMode(s.mode); $("input-text").value = s.text; setBanner(null); announce("Sample loaded");
      if (s.seeded) setBanner("Sample uses invented fixture papers (seeded demo data, not live).");
      $("banner").style.background = "var(--saffron)";
    } catch { setBanner("Could not load the sample."); }
  });
  $("check-btn").addEventListener("click", () => { $("banner").style.background = ""; run(); });
  $("input-text").addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); run(); } });
  $("input-text").addEventListener("input", () => { try { localStorage.setItem(STORE + ":draft", $("input-text").value); } catch { /* ignore */ } });
  $("back-btn").addEventListener("click", closeCompare);
  $("fix-btn").addEventListener("click", () => { const r = firstIssue(); if (r) openCompare(r.id); });
  $("copy-btn").addEventListener("click", () => copyText(reportMarkdown(S.parsed, S.results, S.summary)));
  $("retry-btn").addEventListener("click", () => run([...S.results.values()].filter((r) => r.retryable).map((r) => r.id)));
  $("how-btn").addEventListener("click", () => { const h = $("how-panel"); h.hidden = !h.hidden; $("how-btn").setAttribute("aria-expanded", String(!h.hidden)); });
  $("honesty-btn").addEventListener("click", () => { const b = $("honesty-body"); b.hidden = !b.hidden; $("honesty-btn").setAttribute("aria-expanded", String(!b.hidden)); });
  $("drawer-toggle").addEventListener("click", () => { const c = $("left").classList.toggle("collapsed"); $("drawer-toggle").setAttribute("aria-expanded", String(!c)); setTimeout(() => dispatchEvent(new Event("resize")), 260); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (!$("how-panel").hidden) { $("how-panel").hidden = true; $("how-btn").focus(); return; }
      if (S.selected && lastRow?.isConnected) lastRow.focus();
    }
  });
  $("layout").addEventListener("scroll", () => document.body.classList.toggle("scrolled", mobile.matches && $("layout").scrollTop > 40), { passive: true });
  if (mid.matches && !S.parsed.length) { $("left").classList.remove("collapsed"); }
  if (!reduced) setTimeout(() => { if (!$("input-text").value) { $("sample-btn").classList.add("pulse"); } }, 3000);

  (window.requestIdleCallback || ((f) => setTimeout(f, 200)))(loadScene, { timeout: 1200 });
}
init();
