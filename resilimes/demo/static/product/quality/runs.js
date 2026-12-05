/* Load or record a reschedule for the quality and checks pages.

The demo console is not required. Results stay on the server.
*/
function mountScheduleRuns(paint) {
  const bar = document.getElementById("run-bar");
  const scenario = document.getElementById("run-scenario");
  const saved = document.getElementById("run-saved");
  const button = document.getElementById("run-go");
  const status = document.getElementById("run-status");
  const panel = document.querySelector(".panel");
  if (!bar || !scenario || !saved || !button || typeof paint !== "function") return;

  function say(key) {
    if (status) status.textContent = t()[key] || "";
  }

  function busy(on) {
    button.disabled = on;
    scenario.disabled = on;
    saved.disabled = on;
    if (panel) panel.setAttribute("aria-busy", on ? "true" : "false");
  }

  function fillSaved(runs, selected) {
    saved.replaceChildren();
    const empty = document.createElement("option");
    empty.value = "";
    empty.textContent = t().runEmptyOption || "";
    saved.appendChild(empty);
    for (const run of runs) {
      const option = document.createElement("option");
      option.value = run.id;
      option.textContent = `${run.at || run.id} ${run.scenario || ""}`.trim();
      if (run.id === selected) option.selected = true;
      saved.appendChild(option);
    }
  }

  async function showRecord(record) {
    state.report = record && record.report ? record.report : null;
    paint();
    say(state.report ? "runReady" : "runEmpty");
  }

  async function loadSaved(id) {
    if (!id) {
      state.report = null;
      paint();
      say("runEmpty");
      return;
    }
    busy(true);
    say("runLoading");
    try {
      const record = await getJson(`/api/schedule-runs/${encodeURIComponent(id)}`);
      await showRecord(record);
      saved.value = id;
    } catch (err) {
      say("runFailed");
    } finally {
      busy(false);
    }
  }

  bar.addEventListener("submit", async (event) => {
    event.preventDefault();
    const chosen = scenario.value;
    if (!chosen) return;
    busy(true);
    say("runWorking");
    try {
      const response = await fetch("/api/schedule-runs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario: chosen, actor_id: "planner.ops", actor_role: "planner" }),
      });
      if (!response.ok) {
        say("runFailed");
        return;
      }
      const record = await response.json();
      try {
        const runs = (await getJson("/api/schedule-runs")).runs || [];
        fillSaved(runs, record.id);
      } catch (err) {
        fillSaved([record], record.id);
      }
      await showRecord(record);
    } catch (err) {
      say("runFailed");
    } finally {
      busy(false);
    }
  });

  saved.addEventListener("change", () => {
    loadSaved(saved.value);
  });

  return (async function open() {
    busy(true);
    say("runLoading");
    if (panel && !state.report) panel.replaceChildren(emptyLine(t().runLoading || ""));
    try {
      const scenarios = await getJson("/api/scenarios");
      const copy = t();
      scenario.replaceChildren();
      for (const item of scenarios.scenarios || []) {
        const option = document.createElement("option");
        option.value = item.id;
        const named = copy.scenarios && copy.scenarios[item.id];
        option.textContent = (named && named[0]) || item.title || item.id;
        scenario.appendChild(option);
      }
      const runs = (await getJson("/api/schedule-runs")).runs || [];
      if (!runs.length) {
        fillSaved([], "");
        state.report = null;
        paint();
        say("runEmpty");
        return;
      }
      fillSaved(runs, runs[0].id);
      await showRecord(await getJson("/api/schedule-runs/latest"));
    } catch (err) {
      state.report = null;
      paint();
      say("runFailed");
    } finally {
      busy(false);
    }
  })();
}
