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

window.ResiliBoot = {
  ready: (async function ready() {
    try {
      state.lang = localStorage.getItem("resilimes.lang") || "ja";
    } catch (err) {
      state.lang = "ja";
    }
    if (state.lang !== "ja" && state.lang !== "zh" && state.lang !== "en") state.lang = "ja";
    try {
      COPY = await getJson("/assets/i18n.json?v=6");
    } catch (err) {
      COPY = { en: {}, zh: {}, ja: {} };
    }
  })(),
};
