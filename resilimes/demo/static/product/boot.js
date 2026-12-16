/* Minimal console helpers for standalone product pages.

The legacy console defines the same names. These pages do not load console.js.
*/
var COPY = { en: {}, zh: {}, ja: {} };
var state = {
  lang: "ja",
  report: null,
  qualityView: "kpi",
  utilSide: "after",
};

function t() {
  return COPY[state.lang] || COPY.ja || {};
}

function $(sel) {
  return document.querySelector(sel);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function emptyLine(text) {
  const p = document.createElement("p");
  p.className = "empty";
  p.textContent = text;
  return p;
}

function cardHead(title, note) {
  const head = document.createElement("div");
  head.className = "card-head";
  const h = document.createElement("h3");
  h.textContent = title;
  const p = document.createElement("p");
  p.textContent = note || "";
  head.append(h, p);
  return head;
}

function formatDuration(minutes) {
  const lang = state.lang;
  const sign = minutes < 0 ? "−" : "";
  const total = Math.round(Math.abs(minutes));
  if (total < 60) {
    if (lang === "zh") return `${sign}${total} 分钟`;
    if (lang === "ja") return `${sign}${total}分`;
    return `${sign}${total} min`;
  }
  if (total < 48 * 60) {
    const hours = Math.floor(total / 60);
    const mins = total % 60;
    if (mins === 0) {
      if (lang === "zh") return `${sign}${hours} 小时`;
      if (lang === "ja") return `${sign}${hours}時間`;
      return `${sign}${hours} h`;
    }
    if (lang === "zh") return `${sign}${hours} 小时 ${mins} 分`;
    if (lang === "ja") return `${sign}${hours}時間${mins}分`;
    return `${sign}${hours} h ${mins} min`;
  }
  let days = Math.floor(total / 1440);
  let hours = Math.round((total % 1440) / 60);
  if (hours === 24) {
    days += 1;
    hours = 0;
  }
  if (hours === 0) {
    if (lang === "zh") return `${sign}${days} 天`;
    if (lang === "ja") return `${sign}${days}日`;
    return `${sign}${days} d`;
  }
  if (lang === "zh") return `${sign}${days} 天 ${hours} 小时`;
  if (lang === "ja") return `${sign}${days}日${hours}時間`;
  return `${sign}${days} d ${hours} h`;
}

function hideTip() {
  const tip = document.getElementById("tip");
  if (tip) tip.hidden = true;
}

function showPlainTip(event, text) {
  const tip = document.getElementById("tip");
  if (!tip) return;
  tip.textContent = text;
  tip.hidden = false;
  const x = event.clientX || event.target.getBoundingClientRect().left;
  const y = event.clientY || event.target.getBoundingClientRect().bottom;
  tip.style.left = `${Math.min(x + 12, window.innerWidth - 340)}px`;
  tip.style.top = `${Math.min(y + 16, window.innerHeight - 80)}px`;
}

function bindTip(node, text) {
  if (!node) return;
  if (node.tagName !== "BUTTON") node.setAttribute("aria-label", text);
  node.addEventListener("pointerenter", (event) => showPlainTip(event, text));
  node.addEventListener("focus", (event) => showPlainTip(event, text));
  node.addEventListener("pointerleave", hideTip);
  node.addEventListener("blur", hideTip);
}

async function getJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json();
}

const ANALYZE_KEYS = [
  ["on_time_delivery_pct", "kpiOtd", "%", 1, "otdTip"],
  ["weighted_tardiness_min", "kpiTardy", "dur", 0, "tardyTip"],
  ["makespan_min", "kpiSpan", "dur", 0, "spanTip"],
  ["mean_lead_min", "kpiLead", "dur", 0, "leadTip"],
  ["mean_wait_min", "kpiWait", "dur", 0, "waitTip"],
  ["mean_x_factor", "kpiX", "x", 2, "xTip"],
  ["utilization_pct", "kpiUtil", "%", 1, "utilTip"],
  ["setup_changes", "kpiChange", "", 0, "changeTip"],
  ["lots_at_risk", "kpiRisk", "", 0, "riskTip"],
];

function optimalityGap(opt) {
  const heuristic = Number(opt.heuristic_tardiness_min) || 0;
  const bound = opt.bound_tardiness_min == null ? null : Number(opt.bound_tardiness_min);
  if (bound == null || heuristic <= 0) return 0;
  return Math.max(0, Math.round((100 * (heuristic - bound)) / heuristic));
}

function optimalityLine(opt, copy) {
  if (!opt || opt.available !== true) return "";
  const seconds = (Number(opt.runtime_ms || 0) / 1000).toFixed(2);
  const delta = formatDuration(opt.delta_min > 0 ? opt.delta_min : opt.makespan_delta_min);
  const fillTemplate = (template) => String(template || "")
    .replaceAll("{delta}", delta)
    .replaceAll("{seconds}", seconds)
    .replaceAll("{gap}", String(optimalityGap(opt)));
  const neighborhood = opt.mode === "lns" || opt.status === "KEPT" || opt.status === "UNKNOWN"
    || opt.status === "INFEASIBLE" || opt.status === "SKIPPED";
  if (neighborhood) {
    if (opt.improved && opt.delta_min > 0) return fillTemplate(copy.optLnsTardy);
    if (opt.improved && opt.makespan_delta_min > 0) return fillTemplate(copy.optLnsSpan);
    return fillTemplate(copy.optKept);
  }
  if (opt.status === "FEASIBLE") {
    if (opt.bound_tardiness_min == null) return fillTemplate(copy.optKept);
    return fillTemplate(copy.optFeasible);
  }
  if (opt.proved && opt.delta_min > 0) return fillTemplate(copy.optProvedTardy);
  if (opt.proved && opt.makespan_delta_min > 0) return fillTemplate(copy.optProvedSpan);
  if (opt.proved) return copy.optProvedZero;
  return fillTemplate(copy.optKept);
}

function describeDown(rows, copy) {
  return (rows || []).map((row) => {
    const word = row.status === "MAINTENANCE" ? copy.maint : copy.down;
    return `${row.equipment_id} · ${word} · ${formatDuration(row.down_min)}`;
  }).join(", ");
}

function downNote(down, copy) {
  const before = describeDown(down.before || [], copy);
  const after = describeDown(down.after || [], copy);
  if (!before && !after) return null;
  const note = document.createElement("p");
  note.className = "down-note";
  const lamp = document.createElement("span");
  lamp.className = "lamp down";
  const label = before === after
    ? `${copy.downWindow}: ${after}`
    : `${copy.before} ${before} · ${copy.after} ${after}`;
  note.append(lamp, document.createTextNode(label));
  bindTip(note, copy.downTip);
  return note;
}

function infoButton(text) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "info";
  button.textContent = "?";
  button.setAttribute("aria-label", text);
  bindTip(button, text);
  return button;
}

function formatMeasure(value, kind, digits) {
  if (kind === "dur") return formatDuration(value);
  if (kind === "%") return `${Number(value).toFixed(digits)}%`;
  if (kind === "x") return Number(value).toFixed(digits);
  return Number(value).toFixed(digits);
}

function signedMeasure(value, kind, digits) {
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return `${sign}${formatMeasure(Math.abs(value), kind, digits)}`;
}

function fill(template, params) {
  let text = String(template || "");
  for (const [key, value] of Object.entries(params || {})) {
    if (value == null) continue;
    const name = key.endsWith("_at") || key.endsWith("_min") ? key.replace(/_(at|min)$/, "") : key;
    const shown = key.endsWith("_min") ? formatDuration(value) : String(value);
    text = text.split(`{${name}}`).join(shown);
  }
  return text;
}

function formatFinding(item) {
  if (!item) return "";
  const template = item.code && t().messages && t().messages[item.code];
  if (template) return fill(template, item.params || {});
  if (state.lang === "en") return item.detail || "";
  return "";
}

function rationaleText(verdict) {
  if (!verdict) return "";
  const template = verdict.rationale_code && t().messages && t().messages[verdict.rationale_code];
  if (template) return fill(template, {});
  if (state.lang === "en") return verdict.rationale || "";
  return "";
}

function closeRoute() {
  const route = document.getElementById("route");
  if (route) route.hidden = true;
}

window.ResiliBoot = {
  ready: (async function ready() {
    try {
      state.lang = localStorage.getItem("resilimes.lang") || "ja";
    } catch (err) {
      state.lang = "ja";
    }
    if (state.lang !== "ja" && state.lang !== "zh" && state.lang !== "en") state.lang = "ja";
    try {
      COPY = await getJson("/assets/i18n.json?v=10");
    } catch (err) {
      COPY = { en: {}, zh: {}, ja: {} };
    }
  })(),
};
