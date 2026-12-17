/* Shared shell for the product pages. The legacy console keeps its own paint. */
(function () {
  "use strict";

  const PANELS = {
    "/": "home",
    "/planning": "planning",
    "/dispatch": "dispatch",
    "/priority": "priority",
    "/mdm": "mdm",
    "/report": "report",
    "/import": "import",
    "/timeline": "timeline",
    "/cases": "cases",
    "/quality": "quality",
    "/verify": "verify",
    "/ai": "ai",
    "/workshop": "workshop",
  };
  const OWNED = new Set(["home", "planning", "dispatch", "priority", "mdm"]);
  const TITLES = {
    home: "shell.home",
    planning: "shell.p1",
    dispatch: "shell.p3",
    priority: "shell.p4",
    mdm: "shell.mdm",
  };
  const LEADS = {
    home: "shell.homeLead",
    planning: "shell.planningLead",
    dispatch: "shell.dispatchLead",
    priority: "shell.priorityLead",
    mdm: "shell.mdmLead",
  };

  let copy = {};
  let lang = "ja";

  function stored(key) {
    try {
      return localStorage.getItem(key);
    } catch (err) {
      return null;
    }
  }

  function store(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (err) {
      /* private mode */
    }
  }

  function text(key) {
    let node = copy;
    for (const part of key.split(".")) {
      if (!node || typeof node !== "object") return "";
      node = node[part];
    }
    return typeof node === "string" ? node : "";
  }

  function locale() {
    if (lang === "zh") return "zh-CN";
    if (lang === "en") return "en";
    return "ja";
  }

  function count(value) {
    if (typeof value !== "number" || !Number.isFinite(value)) return "";
    return value.toLocaleString(locale());
  }

  function pct(value) {
    const shown = count(value);
    return shown ? shown + "%" : "";
  }

  function panelId() {
    return PANELS[location.pathname] || "home";
  }

  function applyCopy() {
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-i18n]").forEach((node) => {
      node.textContent = text(node.getAttribute("data-i18n") || "");
    });
    document.querySelectorAll("[data-lang]").forEach((button) => {
      const on = button.getAttribute("data-lang") === lang;
      button.setAttribute("aria-pressed", on ? "true" : "false");
    });
    const theme = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    const themeBtn = document.getElementById("theme");
    if (themeBtn) themeBtn.textContent = theme === "dark" ? text("themeDark") : text("themeLight");
    const panel = panelId();
    const title = document.getElementById("page-title");
    if (title && OWNED.has(panel)) title.textContent = text(TITLES[panel]);
    const status = document.getElementById("page-status");
    if (status && LEADS[panel] && OWNED.has(panel)) status.textContent = text(LEADS[panel]);
    if (OWNED.has(panel)) document.title = "ResiliMES — " + text(TITLES[panel]);
    const path = location.pathname;
    document.querySelectorAll(".app-nav a").forEach((link) => {
      if (link.pathname === path) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    document.querySelectorAll("[data-panel]").forEach((node) => {
      node.hidden = node.getAttribute("data-panel") !== panel;
    });
  }

  function cell(value, className) {
    const td = document.createElement("td");
    if (className) td.className = className;
    td.textContent = value == null ? "" : String(value);
    return td;
  }

  function fill(table, rows) {
    const body = table.querySelector("tbody");
    body.replaceChildren();
    for (const values of rows) {
      const tr = document.createElement("tr");
      tr.tabIndex = 0;
      values.forEach((value, index) => {
        const numeric = table.querySelectorAll("thead th")[index]?.classList.contains("num");
        tr.appendChild(cell(value, numeric ? "num" : ""));
      });
      body.appendChild(tr);
    }
  }

  function stateLabel(value) {
    if (!value) return "";
    const label = text("shell.states." + value);
    return label || String(value);
  }

  function scoreText(score) {
    if (!score) return text("shell.scoreEmpty");
    const parts = [];
    if (typeof score.cr === "number") parts.push("CR " + count(score.cr));
    if (typeof score.slack_min === "number") parts.push(count(score.slack_min));
    if (typeof score.setup_cost_min === "number") parts.push(count(score.setup_cost_min));
    if (typeof score.qtime_risk === "number") parts.push(count(score.qtime_risk));
    return parts.length ? parts.join(" · ") : text("shell.scoreEmpty");
  }

  function showWorkshop(on) {
    document.querySelectorAll("[data-nav='workshop'], [data-nav-row='workshop']").forEach((node) => {
      node.hidden = !on;
    });
  }

  async function getJson(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  }

  function paintHome(overview) {
    const kpis = overview && overview.kpis;
    const table = document.getElementById("home-kpis");
    if (!kpis || !table) {
      if (table) table.hidden = true;
      if (!overview) {
        const status = document.getElementById("page-status");
        if (status) status.textContent = text("shell.noOverview");
      }
      return;
    }
    document.getElementById("kpi-otd").textContent = pct(kpis.on_time_delivery_pct);
    document.getElementById("kpi-risk").textContent = count(kpis.lots_at_risk);
    document.getElementById("kpi-wip").textContent = count(kpis.wip);
    document.getElementById("kpi-util").textContent = pct(kpis.utilization_pct);
    table.hidden = false;
  }

  function paintPlanning(body) {
    const overview = body.overview;
    const tools = (overview && overview.tools) || [];
    const bay = body.bay || [];
    const rows = tools.length
      ? tools.map((tool) => [tool.id, tool.area || "", stateLabel(tool.state || tool.status || ""), tool.lot || ""])
      : bay.map((item) => [item.id, item.kind || "", stateLabel(item.status || ""), ""]);
    fill(document.getElementById("plan-tools"), rows);
    const steps = (overview && overview.wip_steps) || [];
    fill(document.getElementById("plan-wip"), steps.map((step) => [step.step, count(step.lots)]));
    if (!rows.length && !steps.length) {
      document.getElementById("page-status").textContent = text("shell.planningEmpty");
    }
  }

  function paintDispatch() {
    const reasons = (copy.shell && copy.shell.reasons) || {};
    fill(
      document.getElementById("dispatch-reasons"),
      Object.keys(reasons).map((code) => [code, reasons[code]]),
    );
  }

  function paintPriority(overview) {
    const queues = (overview && overview.queues) || [];
    const rows = [];
    for (const queue of queues) {
      const lots = [];
      if (queue.running) lots.push(queue.running);
      if (queue.next) lots.push(queue.next);
      for (const lot of queue.queued || []) lots.push(lot);
      const score = scoreText(queue.score);
      if (!lots.length) {
        rows.push([queue.tool, "", "", stateLabel(queue.state || ""), score]);
        continue;
      }
      for (const lot of lots) {
        rows.push([queue.tool, lot.lot || "", lot.step || "", stateLabel(queue.state || ""), score]);
      }
    }
    fill(document.getElementById("priority-rows"), rows);
    if (!rows.length) document.getElementById("page-status").textContent = text("shell.priorityEmpty");
  }

  function paintMdm(body) {
    const overview = body.overview || {};
    const tools = overview.tools || [];
    const bay = body.bay || [];
    const toolRows = tools.length
      ? tools.map((tool) => [tool.id, stateLabel(tool.state || tool.status || "")])
      : bay.map((item) => [item.id, stateLabel(item.status || "")]);
    fill(document.getElementById("mdm-tools"), toolRows);
    const materials = overview.materials || [];
    fill(
      document.getElementById("mdm-materials"),
      materials.map((item) => [item.id, count(item.on_hand), stateLabel(item.status || "")]),
    );
    if (!toolRows.length && !materials.length) {
      document.getElementById("page-status").textContent = text("shell.mdmEmpty");
    }
  }

  function closeDetail() {
    const detail = document.getElementById("detail");
    if (detail) detail.hidden = true;
    document.querySelectorAll("tr.is-selected").forEach((row) => {
      row.classList.remove("is-selected");
      row.removeAttribute("aria-selected");
    });
  }

  function openDetail(row) {
    document.querySelectorAll("tr.is-selected").forEach((other) => {
      other.classList.remove("is-selected");
      other.removeAttribute("aria-selected");
    });
    row.classList.add("is-selected");
    row.setAttribute("aria-selected", "true");
    const heads = [...row.closest("table").querySelectorAll("thead th")];
    const body = document.getElementById("detail-body");
    body.replaceChildren();
    [...row.children].forEach((item, index) => {
      const dt = document.createElement("dt");
      dt.textContent = heads[index] ? heads[index].textContent : "";
      const dd = document.createElement("dd");
      dd.textContent = item.textContent;
      body.append(dt, dd);
    });
    document.getElementById("detail").hidden = false;
  }

  function bind() {
    document.querySelectorAll("[data-lang]").forEach((button) => {
      button.addEventListener("click", () => {
        store("resilimes.lang", button.getAttribute("data-lang") || "ja");
        location.reload();
      });
    });
    const themeBtn = document.getElementById("theme");
    if (themeBtn) {
      themeBtn.addEventListener("click", () => {
        const dark = document.documentElement.dataset.theme === "dark";
        if (dark) delete document.documentElement.dataset.theme;
        else document.documentElement.dataset.theme = "dark";
        store("resilimes.theme", dark ? "light" : "dark");
        themeBtn.textContent = dark ? text("themeLight") : text("themeDark");
        if (window.ResiliTheme) window.ResiliTheme.invalidate();
      });
    }
    const mdmForm = document.getElementById("mdm-form");
    if (mdmForm) {
      mdmForm.addEventListener("submit", (event) => {
        event.preventDefault();
        submitMdm();
      });
    }
    const releaseForm = document.getElementById("release-form");
    if (releaseForm) {
      releaseForm.addEventListener("submit", (event) => {
        event.preventDefault();
        submitRelease();
      });
    }
    const closer = document.getElementById("detail-close");
    if (closer) closer.addEventListener("click", closeDetail);
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeDetail();
    });
    const content = document.querySelector(".app-content");
    if (!content) return;
    content.addEventListener("click", (event) => {
      if (event.target.closest("a")) return;
      const row = event.target.closest("tbody tr");
      if (!row) return;
      if (row.classList.contains("is-selected")) closeDetail();
      else openDetail(row);
    });
    content.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      const row = event.target.closest("tbody tr");
      if (!row) return;
      event.preventDefault();
      if (row.classList.contains("is-selected")) closeDetail();
      else openDetail(row);
    });
  }

  async function loadMdmHistory() {
    const table = document.getElementById("mdm-versions");
    if (!table) return;
    try {
      const body = await getJson("/api/mdm/versions");
      const versions = body.versions || [];
      const tbody = table.querySelector("tbody");
      tbody.replaceChildren();
      for (const item of versions) {
        const tr = document.createElement("tr");
        const who = `${item.entity || ""} ${item.object_id || ""}`.trim();
        for (const value of [item.at, item.actor, who, item.field, item.before, item.after]) {
          const td = document.createElement("td");
          td.textContent = value == null ? "" : String(value);
          tr.appendChild(td);
        }
        const action = document.createElement("td");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "run quiet";
        button.textContent = text("shell.mdmRevert");
        button.addEventListener("click", () => revertMdm(item.id));
        action.appendChild(button);
        tr.appendChild(action);
        tbody.appendChild(tr);
      }
    } catch (err) {
      const status = document.getElementById("mdm-status");
      if (status) status.textContent = text("shell.loadError");
    }
  }

  async function submitMdm() {
    const status = document.getElementById("mdm-status");
    const payload = {
      actor: "planner",
      entity: document.getElementById("mdm-entity").value,
      object_id: document.getElementById("mdm-id").value,
      field: document.getElementById("mdm-field").value,
      before: document.getElementById("mdm-before").value,
      after: document.getElementById("mdm-after").value,
    };
    try {
      const response = await fetch("/api/mdm/changes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!response.ok) {
        if (status) status.textContent = text("shell.loadError");
        return;
      }
      if (status) status.textContent = "";
      await loadMdmHistory();
    } catch (err) {
      if (status) status.textContent = text("shell.loadError");
    }
  }

  async function revertMdm(versionId) {
    const status = document.getElementById("mdm-status");
    try {
      const response = await fetch("/api/mdm/revert", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ actor: "planner", version_id: versionId }),
      });
      if (!response.ok) {
        if (status) status.textContent = text("shell.loadError");
        return;
      }
      await loadMdmHistory();
    } catch (err) {
      if (status) status.textContent = text("shell.loadError");
    }
  }

  function paintRelease(record) {
    const status = document.getElementById("release-status");
    const table = document.getElementById("release-diff");
    if (!status || !table) return;
    const shown = record.shown ?? (record.changed || []).length;
    const total = record.changed_total ?? shown;
    status.textContent = total
      ? text("shell.releaseChanged").replace("{shown}", String(shown)).replace("{n}", String(total))
      : text("shell.releaseEmpty");
    fill(table, (record.changed || []).map((row) => [row.lot_id, row.previous_h, row.next_h]));
    table.hidden = !total;
  }

  async function submitRelease() {
    const status = document.getElementById("release-status");
    const horizon = document.getElementById("release-horizon");
    const pull = document.getElementById("release-pull");
    const button = document.getElementById("release-run");
    if (button) button.disabled = true;
    if (status) status.textContent = text("shell.loading");
    try {
      const response = await fetch("/api/planning/recompute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          horizon_h: Number(horizon && horizon.value),
          pull_h: Number(pull && pull.value),
          actor: "planner",
        }),
      });
      if (response.status === 404) {
        if (status) status.textContent = text("shell.releaseNeed");
        return;
      }
      if (!response.ok) {
        if (status) status.textContent = text("shell.loadError");
        return;
      }
      paintRelease(await response.json());
    } catch (err) {
      if (status) status.textContent = text("shell.loadError");
    } finally {
      if (button) button.disabled = false;
    }
  }

  function setBusy(on) {
    const content = document.querySelector(".app-content");
    if (content) content.setAttribute("aria-busy", on ? "true" : "false");
  }

  async function load() {
    const panel = panelId();
    let health = null;
    let scenarios = null;
    setBusy(true);
    try {
      try {
        health = await getJson("/api/health");
      } catch (err) {
        const status = document.getElementById("page-status");
        if (status) status.textContent = text("shell.loadError");
      }
      if (health) {
        const source = health.fab === "smt2020" ? text("shell.sourceSmt") : text("shell.sourceSample");
        const mode = health.llm === "mock" ? text("shell.offline") : (health.label || "");
        const context = document.getElementById("app-context");
        if (context) {
          context.textContent = [source, mode, health.horizon || ""].filter(Boolean).join(" · ");
        }
        showWorkshop(health.fab === "smt2020");
      }
      if (panel === "dispatch") {
        paintDispatch();
        return;
      }
      if (!OWNED.has(panel)) return;
      try {
        scenarios = await getJson("/api/scenarios");
      } catch (err) {
        const status = document.getElementById("page-status");
        if (status) status.textContent = text("shell.loadError");
        return;
      }
      if (panel === "home") paintHome(scenarios.overview);
      else if (panel === "planning") paintPlanning(scenarios);
      else if (panel === "priority") paintPriority(scenarios.overview);
      else if (panel === "mdm") {
      paintMdm(scenarios);
      await loadMdmHistory();
    }
    } finally {
      setBusy(false);
    }
  }

  async function init() {
    const saved = stored("resilimes.lang");
    lang = saved === "zh" || saved === "en" || saved === "ja" ? saved : "ja";
    try {
      const catalog = await getJson("/assets/i18n.json?v=10");
      copy = catalog[lang] || catalog.ja || {};
    } catch (err) {
      copy = {};
    }
    applyCopy();
    bind();
    load();
  }

  init();
})();
