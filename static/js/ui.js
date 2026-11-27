// Rendering: rows, summary, compare panel. Pure DOM, no framework.
export const VERDICTS = {
  SUPPORTED: { icon: "✓", word: "Supported", say: "Supported" },
  PARTIAL: { icon: "≈", word: "Partial", say: "Partly supported" },
  NOT_SUPPORTED: { icon: "✕", word: "Not supported", say: "Not supported" },
  UNVERIFIABLE: { icon: "?", word: "Can't verify", say: "Can't verify" },
  NOT_FOUND: { icon: "⌀", word: "Not found", say: "Not found" },
};
export const ORDER = ["SUPPORTED", "PARTIAL", "NOT_SUPPORTED", "UNVERIFIABLE", "NOT_FOUND"];
export const GROUPS = [
  ["Needs attention", ["NOT_SUPPORTED", "NOT_FOUND"]],
  ["Check manually", ["UNVERIFIABLE", "PARTIAL"]],
  ["Looks good", ["SUPPORTED"]],
];
export const VERDICT_HEX = { SUPPORTED: "#2FE08A", PARTIAL: "#FFC233", NOT_SUPPORTED: "#FF4D6D", UNVERIFIABLE: "#B9A7C2", NOT_FOUND: "#B9A7C2" };

export function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null) n.append(k.nodeType ? k : document.createTextNode(k));
  return n;
}

export function chip(verdict, suffix) {
  const v = VERDICTS[verdict];
  return el("span", { class: `chip v-${verdict}` }, el("span", { "aria-hidden": "true", text: v.icon }), v.word + (suffix ? ` — ${suffix}` : ""));
}

/** Short reason shown after "Can't verify" so the cause is never hidden behind colour alone. */
export function causeLabel(r) {
  if (r.verdict !== "UNVERIFIABLE") return null;
  switch (r.reason_code) {
    case "sources_unavailable": return r.retryable ? "sources busy" : "not in demo data";
    case "llm_invalid_json": return "AI answer was unreadable, we didn't guess";
    case "no_abstract": return "no abstract available";
    case "abstract_too_short": return "abstract too short";
    case "llm_unavailable": return r.retryable ? "AI busy" : "AI not available";
    case "evidence_not_in_abstract": return "AI evidence not found in abstract";
    case "low_confidence": return "AI not sure enough";
    default: return null;
  }
}

export const isSimulated = (r) => (r.trace || []).some((t) => t.status === "injected_fault");

const STEP_TEXT = { resolve: "Looking up paper…", abstract: "Reading abstract…", judge: "Comparing…", parse: "Finding citations…" };

export function renderSummary(root, counts) {
  root.replaceChildren(...ORDER.map((k) => el("div", { class: `sum v-${k}`, title: VERDICTS[k].word },
    el("b", { text: String(counts?.[k] ?? 0) }), el("span", { text: `${VERDICTS[k].icon} ${VERDICTS[k].word}` }))));
}

function pendingRow(c, stepText) {
  return el("button", { class: "row pending", type: "button", "data-id": c.id, disabled: true, "aria-label": `Citation ${c.id.slice(1)}: checking` },
    el("span", { class: "sent", text: `${c.id.slice(1)}. ${c.sentence}` }),
    el("span", { class: "meta" }, el("span", { class: "skel", style: "display:block;width:70%" })),
    el("span", { class: "side" }, el("span", { class: "badge", text: "checking" })),
    el("span", { class: "step", text: stepText || "Waiting…" }));
}

function resultRow(r, handlers) {
  const cause = causeLabel(r);
  const title = r.paper ? `${r.paper.title}${r.paper.year ? ` (${r.paper.year})` : ""}` : (r.verdict === "NOT_FOUND" ? "No matching paper" : "Paper not identified");
  const badges = [];
  if (isSimulated(r)) badges.push(el("span", { class: "badge sim", text: "Simulated fault (demo)" }));
  if (r.seeded) badges.push(el("span", { class: "badge seed", text: "seeded" }));
  else if (r.cached) badges.push(el("span", { class: "badge", text: "cached" }));
  const side = el("span", { class: "side" }, chip(r.verdict, cause),
    r.confidence != null ? el("span", { class: "conf", text: `${Math.round(r.confidence * 100)}%` }) : null);
  const row = el("button", { class: "row", type: "button", "data-id": r.id, "data-verdict": r.verdict,
    "aria-label": `Citation ${r.id.slice(1)}: ${VERDICTS[r.verdict].say}${cause ? ", " + cause : ""}. ${r.citation.sentence}`,
    onclick: () => handlers.open(r.id) },
    el("span", { class: "sent", text: `${r.id.slice(1)}. ${r.citation.sentence}` }),
    el("span", { class: "meta", text: title }), side,
    badges.length ? el("span", { class: "meta" }, ...badges) : null);
  if (!r.retryable) return row;
  const retry = el("button", { class: "retry", type: "button", "aria-label": `Retry citation ${r.id.slice(1)}`, title: "Retry", text: "\u21BB Retry", onclick: () => handlers.retry([r.id]) });
  return el("div", { class: "rw" }, row, retry);
}

/** Render list. results: Map id->result, parsed: array, steps: Map id->text. FLIP-animates reorders. */
export function renderList(root, parsed, results, steps, handlers, animate) {
  const before = new Map();
  if (animate) root.querySelectorAll(".row").forEach((n) => before.set(n.dataset.id, n.getBoundingClientRect().top));
  const kids = [];
  const pend = parsed.filter((c) => !results.has(c.id));
  if (pend.length) {
    kids.push(el("h3", { class: "group-h", text: "Checking" }));
    pend.forEach((c) => kids.push(pendingRow(c, steps.get(c.id))));
  }
  for (const [name, vs] of GROUPS) {
    const rs = parsed.map((c) => results.get(c.id)).filter((r) => r && vs.includes(r.verdict));
    if (!rs.length) continue;
    kids.push(el("h3", { class: "group-h", text: name }));
    rs.forEach((r) => kids.push(resultRow(r, handlers)));
  }
  const active = document.activeElement?.dataset?.id;
  root.replaceChildren(...kids);
  if (active) root.querySelector(`.row[data-id="${active}"]`)?.focus({ preventScroll: true });
  if (animate && before.size) {
    root.querySelectorAll(".row").forEach((n) => {
      const prev = before.get(n.dataset.id);
      if (prev == null) return;
      const dy = prev - n.getBoundingClientRect().top;
      if (Math.abs(dy) > 2) n.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], { duration: 250, easing: "cubic-bezier(.22,.8,.2,1)" });
    });
  }
}

export function apaLine(c) {
  const doi = c.doi ? ` https://doi.org/${c.doi}` : "";
  return `${c.title}${c.year ? ` (${c.year})` : ""}.${doi}`;
}

export function renderCompare(titleEl, body, r, copy) {
  const cause = causeLabel(r);
  titleEl.replaceChildren(`Citation ${r.id.slice(1)} `, chip(r.verdict, cause));
  const kids = [];
  const abs = r.abstract;
  const claim = el("div", { class: "cmp-col" }, el("h3", { text: "Your sentence" }), el("div", { class: "cmp-box", text: r.citation.sentence }));
  kids.push(claim);
  if (abs) {
    kids.push(el("div", { class: "connector", "aria-hidden": "true" }));
    const box = el("div", { class: "cmp-box", id: "abs-box", tabindex: "0", "aria-label": "Abstract text" });
    const sp = r.evidence_span;
    if (sp && sp[0] < sp[1]) {
      box.append(abs.slice(0, sp[0]), el("mark", { class: "ev", id: "ev-mark", text: abs.slice(sp[0], sp[1]) }), abs.slice(sp[1]));
    } else box.append(abs);
    kids.push(el("div", { class: "cmp-col" }, el("h3", { text: "What the abstract says" }), box));
  }
  kids.push(el("p", { class: "reason", text: r.reason }));
  if (r.why) kids.push(el("details", { class: "why" }, el("summary", { text: "Why this label?" }), el("p", { text: r.why })));
  if (r.verdict === "NOT_FOUND") {
    kids.push(el("div", { class: "caveat", text: "Check this reference by hand. If one of the nearest real papers below is what you meant, copy its details." }));
    if (r.candidates?.length) {
      kids.push(el("h3", { class: "group-h", text: "Nearest real papers" }));
      kids.push(el("ul", { class: "cands" }, ...r.candidates.map((c) => el("li", {},
        el("div", {}, el("strong", { text: c.title }), ` (${c.year ?? "n.d."})`),
        c.doi ? el("div", {}, el("a", { href: c.url, target: "_blank", rel: "noopener", text: c.doi })) : null,
        el("button", { class: "btn ghost small", type: "button", text: "Use this reference", onclick: () => copy(apaLine(c)) })))));
    }
  }
  if (r.paper && (r.reason_code === "no_abstract" || r.reason_code === "abstract_too_short")) {
    kids.push(el("a", { class: "btn ghost", href: r.paper.url, target: "_blank", rel: "noopener" }, "Open paper ↗"));
  }
  const meta = el("div", { class: "metarow" });
  if (r.paper) {
    meta.append(el("span", { class: "badge", text: `found via ${r.paper.source.replace("_", " ")}` }));
    if (r.paper.doi) meta.append(el("a", { href: r.paper.url, target: "_blank", rel: "noopener", text: r.paper.doi }));
  }
  if (r.abstract_source) meta.append(el("span", { class: "badge", text: `abstract: ${r.abstract_source.replace("_", " ")}` }));
  if (r.seeded) meta.append(el("span", { class: "badge seed", text: "seeded demo data" }));
  else if (r.cached) meta.append(el("span", { class: "badge", text: "cached" }));
  if (isSimulated(r)) meta.append(el("span", { class: "badge sim", text: "Simulated fault (demo)" }));
  if (r.confidence != null) meta.append(el("span", { class: "conf", text: `${Math.round(r.confidence * 100)}% sure` }));
  kids.push(meta);
  if (r.paper) kids.push(el("p", { class: "fine", style: "text-align:left", text: `${r.paper.title}${r.paper.venue ? ` · ${r.paper.venue}` : ""}` }));
  body.replaceChildren(...kids);
  requestAnimationFrame(() => {
    const box = document.getElementById("abs-box"), mk = document.getElementById("ev-mark");
    if (box && mk) box.scrollTop = Math.max(0, mk.offsetTop - box.clientHeight / 2 + mk.offsetHeight / 2);
  });
}

export function reportMarkdown(parsed, results, summary) {
  const L = ["# SourceProof report", ""];
  if (summary?.data_mode === "demo_seed") L.push("> Seeded demo data, not live.", "");
  for (const c of parsed) {
    const r = results.get(c.id);
    if (!r) continue;
    L.push(`${c.id.slice(1)}. **${VERDICTS[r.verdict].word}**${r.confidence != null ? ` (${Math.round(r.confidence * 100)}%)` : ""} - ${c.sentence}`);
    L.push(`   - ${r.reason}`);
    if (r.paper) L.push(`   - ${r.paper.title} (${r.paper.year ?? "n.d."}) ${r.paper.url}`);
    if (r.evidence_quote) L.push(`   - Evidence: "${r.evidence_quote}"`);
  }
  L.push("", "SourceProof reads abstracts, not full papers. Always read the paper before you rely on it.");
  return L.join("\n");
}
