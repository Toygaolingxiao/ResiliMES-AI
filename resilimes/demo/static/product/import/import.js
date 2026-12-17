// Import one MES event log. The page says which evidence tier the file can
// reach, and shows the lateness report when the file is complete enough.
(function () {
  const IDLE_REASON = "a tool was idle and the record has no cause (pin, gate or wake latency)";
  const DUE_REASON = "the log has no due time";
  const state = { lang: localStorage.getItem("resilimes.lang") || "ja", catalog: null, result: null, contents: null };
  const $ = (id) => document.getElementById(id);

  function langCopy() {
    return state.catalog[state.lang] || state.catalog.ja || {};
  }
  function copy() {
    return langCopy().import || {};
  }
  function reportCopy() {
    return langCopy().report || {};
  }

  function text(node, value) {
    node.textContent = value == null ? "" : String(value);
  }
  function el(tag, className, value) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (value !== undefined) text(node, value);
    return node;
  }
  function fill(template, params) {
    let out = template || "";
    for (const [name, value] of Object.entries(params || {})) {
      out = out.replaceAll("{" + name + "}", value == null ? "" : String(value));
    }
    return out;
  }

  function paintChrome() {
    const c = copy();
    document.documentElement.lang = state.lang === "zh" ? "zh-Hans" : state.lang;
    document.title = c.title || "イベントログの取り込み";
    text($("title"), c.title);
    text($("lead"), c.lead);
    text($("format"), c.format);
    text($("file-label"), c.file);
    text($("submit"), c.submit);
    text(document.querySelector(".back"), c.back || "Back to the console");
    const table = langCopy();
    const peers = {
      timeline: (table.timeline && table.timeline.link) || "Timeline",
      report: (table.report && table.report.link) || "Report",
      import: c.link || "Import",
    };
    document.querySelectorAll("[data-nav]").forEach((node) => {
      const key = node.getAttribute("data-nav");
      text(node, peers[key] || "");
    });
    document.querySelectorAll("[data-lang]").forEach((button) => {
      button.setAttribute("aria-pressed", button.getAttribute("data-lang") === state.lang ? "true" : "false");
    });
    if (state.result) render(state.result);
    if (state.contents) renderContents();
  }

  function tierName(tier) {
    return reportCopy()[tier] || tier;
  }
  function bucketName(key) {
    const report = reportCopy();
    const buckets = report.buckets || {};
    const bare = key.includes(":") ? key.slice(key.indexOf(":") + 1) : key;
    const lot = key.includes(":") ? `${key.slice(0, key.indexOf(":"))} ` : "";
    let name = bare;
    if (bare === "lateness" || bare.startsWith("lateness.")) name = report.lateness || bare;
    else if (bare.startsWith("overrun.")) name = buckets[bare.slice("overrun.".length)] || bare;
    return `${lot}${name}`;
  }
  function reasonText(reason) {
    const reasons = reportCopy().reasons || {};
    if (reason === IDLE_REASON) return reasons.idleNoCause || reason;
    if (reason === DUE_REASON) return copy().noDue || reason;
    return reason || "";
  }

  function statementNode(row) {
    const block = el("section", "statement");
    const head = el("p");
    const report = reportCopy();
    const unit = row.unit === "sec" ? report.seconds || row.unit : row.unit || "";
    const value = row.value === null || row.value === undefined ? "" : unit ? `${row.value} ${unit}` : String(row.value);
    head.append(document.createTextNode(`${bucketName(row.key)}${value ? "  " + value : ""}`));
    head.append(el("span", `tier tier-${row.tier}`, tierName(row.tier)));
    block.appendChild(head);
    const sources = el("div", "sources");
    sources.append(el("span", "", `${report.sources || ""}:`));
    const list = el("ul");
    const items = row.sources || [];
    if (!items.length) list.append(el("li", "", report.none || ""));
    for (const source of items) list.append(el("li", "", source));
    sources.appendChild(list);
    block.appendChild(sources);
    if (row.tier === "unknown") {
      block.appendChild(el("p", "reason", `${report.missing || ""}: ${reasonText(row.reason)}`));
    }
    return block;
  }

  function render(result) {
    const c = copy();
    const host = $("result");
    host.hidden = false;
    host.replaceChildren();
    const ceilingText = {
      recorded: c.ceilingRecorded,
      attributed: c.ceilingAttributed,
      unknown: c.ceilingUnknown,
    }[result.ceiling] || result.ceiling;
    host.appendChild(el("h2", "", c.ceiling));
    host.appendChild(el("p", `tier tier-${result.ceiling}`, ceilingText));
    const meta = el("dl", "meta");
    const pairs = [
      [c.rows, String(result.rows ?? 0)],
      [c.decisions, String(result.decision_rows ?? 0)],
    ];
    for (const [name, value] of pairs) meta.append(el("dt", "", name), el("dd", "", value));
    host.appendChild(meta);
    if ((result.missing || []).length) {
      host.appendChild(el("h2", "", c.missing));
      const list = el("ul");
      for (const item of result.missing) list.append(el("li", "", item));
      host.appendChild(list);
    }
    if ((result.unrecognised || []).length) {
      host.appendChild(el("h2", "", c.unrecognised));
      const list = el("ul");
      for (const item of result.unrecognised) list.append(el("li", "", item));
      host.appendChild(list);
    }
    const report = result.report;
    if (!report) return;
    host.appendChild(el("h2", "", c.reportTitle));
    host.appendChild(el("p", "hash", report.content_hash || ""));
    const percent = (report.coverage && report.coverage.percent) || {};
    const coverage = el("ul", "coverage");
    for (const tier of ["recorded", "attributed", "unknown"]) {
      coverage.append(el("li", `tier-${tier}`, `${tierName(tier)} ${percent[tier] ?? 0}%`));
    }
    host.appendChild(coverage);
    for (const row of report.statements || []) host.appendChild(statementNode(row));
  }

  // The dropped file itself, parsed in the browser so the reader can see
  // what was actually in it — not only the verdict the import returned.
  const MAX_SHOWN = 100;
  const MAX_CELL = 120;
  const MAX_COLUMNS = 20;

  // One file-size gate for the whole page. The limit is the server's:
  // POST /api/explain/import takes at most 2,000,000 characters
  // (ImportBody.text), and the docs say the file is at most 2 MB — so a
  // byte count of 2,000,000 is the conservative equivalent (in UTF-8
  // every character is at least one byte, so a file within the byte
  // limit always fits the character limit). The quality and cases pages
  // cap at 5 MiB, but those files are never POSTed as raw text; import
  // files are, so this page follows the server, not the sibling pages.
  const IMPORT_MAX_FILE_BYTES = 2_000_000;

  function isFileTooLarge(sizeBytes) {
    return sizeBytes > IMPORT_MAX_FILE_BYTES;
  }

  // A quote only opens a quoted field at the start of a field (row start
  // or just after a comma). A stray quote mid-field — `5" long` in a real
  // log — is literal text, so it can no longer swallow the rest of the
  // file. An unclosed quoted field is a parse failure (null), not a
  // silently truncated row. A lone CR ends a row (old-Mac line endings).
  function parseCsv(text) {
    const rows = [];
    let row = [];
    let field = "";
    let quoted = false;
    let fieldStart = true;
    const endRow = () => {
      row.push(field);
      field = "";
      rows.push(row);
      row = [];
      fieldStart = true;
    };
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (quoted) {
        if (ch === '"') {
          if (text[i + 1] === '"') {
            field += '"';
            i++;
          } else quoted = false;
        } else field += ch;
      } else if (ch === '"' && fieldStart) {
        quoted = true;
        fieldStart = false;
      } else if (ch === ",") {
        row.push(field);
        field = "";
        fieldStart = true;
      } else if (ch === "\n") {
        endRow();
      } else if (ch === "\r") {
        if (text[i + 1] !== "\n") endRow();
        // A CR before LF is part of the CRLF pair; the LF ends the row.
      } else {
        field += ch;
        fieldStart = false;
      }
    }
    if (quoted) return null;
    if (field !== "" || row.length) {
      row.push(field);
      rows.push(row);
    }
    return rows;
  }

  function cellText(value) {
    if (value === null || value === undefined) return "";
    if (typeof value === "object") return JSON.stringify(value);
    return String(value);
  }

  function isTableRow(item) {
    return item && typeof item === "object" && !Array.isArray(item);
  }

  // Columns are discovered over every item (a key that first appears
  // after item 200 is no longer silently dropped), but only the first
  // MAX_COLUMNS are shown and only the first MAX_SHOWN rows are
  // materialised, so a wide file can no longer build millions of cells.
  // `total` is the full row count; `columnsTotal` the full distinct-key
  // count; the shown prefix is what the meta line reports against.
  function tableFromObjects(items) {
    const seen = new Set();
    const columns = [];
    for (const item of items) {
      if (!isTableRow(item)) continue;
      for (const key of Object.keys(item)) {
        if (!seen.has(key)) {
          seen.add(key);
          columns.push(key);
        }
      }
    }
    if (!columns.length) return null;
    const shownColumns = columns.slice(0, MAX_COLUMNS);
    const rows = items.slice(0, MAX_SHOWN).map((item) =>
      shownColumns.map((key) => cellText(isTableRow(item) ? item[key] : null))
    );
    return { columns: shownColumns, rows, total: items.length, columnsTotal: columns.length };
  }

  // One JSON object per line. `minObjects` is the evidence bar for
  // treating the input as JSONL: a JSON-smelling file (first character
  // `{`/`[`) needs one object line, anything else needs two, so a real
  // CSV that happens to contain a single JSON-looking line is not
  // hijacked. Lines that fail to parse, or parse to a non-object, are
  // skipped and counted — never folded into a CSV table. Only a line
  // starting with `{` is ever parsed: a CSV file reaches this function
  // first, and a quoted field can hold millions of newlines — trying
  // JSON.parse on each of those lines cost about 11µs apiece (about
  // 27 s for a 5 MB file), while the CSV parse itself is about 1 s.
  // The skipped count is unchanged: a non-`{` line could only ever
  // have been skipped, never a table row.
  function jsonLinesTable(trimmed, minObjects) {
    const items = [];
    let skipped = 0;
    for (const line of trimmed.split(/\r\n|\r|\n/)) {
      if (!line.trim()) continue;
      if (!line.trimStart().startsWith("{")) {
        skipped++;
        continue;
      }
      try {
        const value = JSON.parse(line);
        if (isTableRow(value)) items.push(value);
        else skipped++;
      } catch (lineError) {
        skipped++;
      }
    }
    if (items.length < minObjects) return null;
    const table = tableFromObjects(items);
    if (table && skipped) table.skipped = skipped;
    return table;
  }

  // A CSV file may or may not carry a header row. The first row counts
  // as a header only when it looks like labels over values: every cell
  // is non-empty text, no cell reads as a value — a finite number, an
  // ISO date-time with a time component, or a bare clock time (a
  // timestamp log's first row is data, not a header: its cells are
  // values, not labels) — the cells are distinct, and the first data
  // row holds a value — a finite number, an ISO date-time with a time
  // component, or a bare clock time (the page's own format carries
  // timestamp columns, which Number() cannot see). A date without a time
  // component does not count. The last condition is the positive evidence — without it, two text rows are indistinguishable
  // from a header over one data row. The rule fails safe toward "data"
  // whenever the first data row holds no value: a header mistaken for
  // data only gets numbered columns, while data mistaken for a header
  // would lose its first row.
  // Known residual, disclosed in the PR: a headerless file whose first
  // row is all text and whose first data row already holds a value
  // (e.g. LOT-001,T1,OK over LOT-002,T1,7) is still read as a header
  // and loses its first row — two rows carry no signal to tell the two
  // readings apart. The note under the table makes that misread visible.
  const ISO_DATETIME = /^\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}(:\d{2})?([.,]\d+)?([Zz]|[+-]\d{2}(:?\d{2})?)?$/;
  // A bare clock time is a value too (a timestamp log may split date and
  // time into two columns); a date without a time component is not.
  const TIME_ONLY = /^\d{2}:\d{2}(:\d{2})?([.,]\d+)?$/;

  function isNumericCell(cell) {
    if (typeof cell !== "string") return false;
    const trimmed = cell.trim();
    return trimmed !== "" && Number.isFinite(Number(trimmed));
  }

  function isValueCell(cell) {
    if (typeof cell !== "string") return false;
    const trimmed = cell.trim();
    return isNumericCell(cell) || ISO_DATETIME.test(trimmed) || TIME_ONLY.test(trimmed);
  }

  function hasHeaderRow(rows) {
    const head = rows[0];
    if (!head || !head.length) return false;
    const seen = new Set();
    for (const cell of head) {
      if (typeof cell !== "string") return false;
      const trimmed = cell.trim();
      if (trimmed === "" || isValueCell(cell)) return false;
      if (seen.has(trimmed)) return false;
      seen.add(trimmed);
    }
    const firstData = rows[1];
    return !!firstData && firstData.some((cell) => isValueCell(cell));
  }

  // The CSV branch carries the same preview bounds as tableFromObjects:
  // only the first MAX_COLUMNS columns and MAX_SHOWN rows are shown,
  // `total` is the full data-row count and `columnsTotal` the widest
  // row's full column count, so the meta line and the truncation note
  // report against the whole file, not the shown prefix. The width is
  // the maximum over ALL rows, not the first row's: a ragged file (a
  // 2-column header over 22-column data rows) used to report
  // columnsTotal 2 and render 2 <th> against 20 <td>, silently dropping
  // the 21st/22nd columns — the same silent-drop shape fixed for the
  // JSON branch in PR 141. Data columns wider than the header get numbered
  // names (the same `Column N` the headerless branch uses);
  // `generatedFrom` records where the generated names start so the page
  // can re-localise exactly those on a language switch.
  function tableFromCsvRows(rows, columnName) {
    if (rows.length < 2) return null;
    const hasHeader = hasHeaderRow(rows);
    const name = typeof columnName === "function" ? columnName : (n) => `Column ${n}`;
    let widest = 0;
    for (const row of rows) if (row.length > widest) widest = row.length;
    let allColumns;
    let generatedFrom;
    if (hasHeader) {
      allColumns = rows[0].slice();
      if (widest > rows[0].length) {
        generatedFrom = rows[0].length;
        for (let i = rows[0].length; i < widest; i++) allColumns.push(name(i + 1));
      }
    } else {
      generatedFrom = 0;
      allColumns = [];
      for (let i = 0; i < widest; i++) allColumns.push(name(i + 1));
    }
    const data = hasHeader ? rows.slice(1) : rows;
    return {
      columns: allColumns.slice(0, MAX_COLUMNS),
      rows: data.slice(0, MAX_SHOWN).map((row) => row.slice(0, MAX_COLUMNS)),
      total: data.length,
      columnsTotal: widest,
      hasHeader,
      generatedFrom,
    };
  }

  function headerNote(hasHeader, c) {
    if (hasHeader === true) return (c && c.contentsHeaderNote) || "";
    if (hasHeader === false) return (c && c.contentsNoHeaderNote) || "";
    return "";
  }

  function parseContents(text, columnName) {
    const body = text.replace(/^\uFEFF+/, "");
    const trimmed = body.trim();
    if (!trimmed) return null;
    const jsonSmell = trimmed.startsWith("[") || trimmed.startsWith("{");
    if (jsonSmell) {
      try {
        const data = JSON.parse(trimmed);
        return tableFromObjects(Array.isArray(data) ? data : [data]);
      } catch (error) {
        // Not one JSON document; try JSON lines below.
      }
      const linesTable = jsonLinesTable(trimmed, 1);
      if (linesTable) return linesTable;
      return null;
    }
    const linesTable = jsonLinesTable(trimmed, 2);
    if (linesTable) return linesTable;
    const rows = parseCsv(body);
    if (!rows) return null;
    const dataRows = rows.filter(
      (row) => row.length > 1 || (row.length === 1 && row[0] !== "")
    );
    if (dataRows.length < 2) return null;
    return tableFromCsvRows(dataRows, columnName);
  }

  // One short line per fact the numbers hide: truncated columns, skipped
  // lines. Rendered next to the meta line, never as disclaimer prose.
  // Empty templates (a stale catalogue without the new keys) produce no
  // note at all, never an empty paragraph.
  function contentsNotes(table, c) {
    const notes = [];
    if (table.columnsTotal > table.columns.length) {
      const note = fill(c.contentsColumnsNote, { shown: table.columns.length, total: table.columnsTotal });
      if (note) notes.push(note);
    }
    if (table.skipped) {
      const note = fill(c.contentsSkippedNote, { skipped: table.skipped });
      if (note) notes.push(note);
    }
    return notes;
  }

  // Cell preview truncation, by code point so a surrogate pair is never
  // split (a 120-emoji cell stays 120 characters, not 121 with a lone
  // surrogate). Length is likewise counted in code points.
  function truncateCell(value) {
    const points = Array.from(value);
    if (points.length <= MAX_CELL) return value;
    return points.slice(0, MAX_CELL).join("") + "…";
  }

  function renderContents() {
    const c = copy();
    const host = $("contents");
    host.replaceChildren();
    if (!state.contents) {
      host.hidden = true;
      return;
    }
    host.hidden = false;
    host.appendChild(el("h2", "", c.contentsTitle));
    const table = state.contents.table;
    if (!table) {
      host.appendChild(el("p", "reason", c.contentsUnparsed));
      return;
    }
    const shown = table.rows.length;
    host.appendChild(
      el("p", "hash", fill(c.contentsMeta, { name: state.contents.name, total: table.total, shown }))
    );
    for (const note of contentsNotes(table, c)) {
      host.appendChild(el("p", "hash", note));
    }
    // Say which way the first row was read, so a misread header is visible
    // instead of silently dropping a data row or numbering real headers.
    // The note uses .hint, not the mono .hash of the meta line above, so
    // the two lines cannot be read as one block of status text.
    const headerLine = headerNote(table.hasHeader, c);
    if (headerLine) host.appendChild(el("p", "hint", headerLine));
    const tableNode = el("table", "contents-table");
    const thead = el("thead");
    const headRow = el("tr");
    // Numbered columns are re-localised on every render: they were built
    // from the language at submit time, and must follow a language switch
    // like the note does. Real header names come from the file and stay.
    // A ragged header table mixes both: `generatedFrom` marks the first
    // generated position, and only those are re-localised.
    const columns = table.columns.map((column, i) =>
      table.hasHeader === false || (table.generatedFrom !== undefined && i >= table.generatedFrom)
        ? fill(c.contentsColumn || "Column {n}", { n: i + 1 })
        : column);
    for (const column of columns) headRow.append(el("th", "", column));
    thead.appendChild(headRow);
    tableNode.appendChild(thead);
    const tbody = el("tbody");
    for (const row of table.rows) {
      const tr = el("tr");
      for (const value of row) {
        tr.append(el("td", "", truncateCell(value)));
      }
      tbody.appendChild(tr);
    }
    tableNode.appendChild(tbody);
    const wrap = el("div", "contents-wrap");
    wrap.appendChild(tableNode);
    host.appendChild(wrap);
  }

  async function submit(event) {
    event.preventDefault();
    const c = copy();
    const file = $("file").files && $("file").files[0];
    if (!file) {
      // An empty submit clears the previous submission's view — the file
      // table and the verdict alike — so no stale conclusion sits under
      // a "choose a file" status. The status style is reset too: a
      // previous failed submit leaves `status warn` behind.
      state.contents = null;
      state.result = null;
      $("contents").hidden = true;
      $("result").hidden = true;
      $("status").className = "status";
      text($("status"), c.empty);
      return;
    }
    if (isFileTooLarge(file.size)) {
      // Refused before file.text(): nothing is read, parsed, or posted,
      // and the previous submission's view is cleared like the empty
      // submit does, so no stale verdict sits under the refusal.
      // state.result is cleared too: paintChrome re-renders it on a
      // language switch, and a hidden-but-set result would resurrect.
      state.contents = null;
      state.result = null;
      $("contents").hidden = true;
      $("result").hidden = true;
      $("status").className = "status warn";
      text($("status"), fill(c.fileTooLarge, { mb: (file.size / 1_000_000).toFixed(1) }));
      return;
    }
    text($("status"), c.loading);
    $("result").hidden = true;
    $("contents").hidden = true;
    state.contents = null;
    let contents;
    try {
      contents = await file.text();
    } catch (error) {
      text($("status"), fill(c.error, { msg: error.message || error }));
      $("status").className = "status warn";
      return;
    }
    state.contents = {
      name: file.name,
      table: parseContents(contents, (n) => fill(copy().contentsColumn || "Column {n}", { n })),
    };
    renderContents();
    try {
      const response = await fetch("/api/explain/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: contents, filename: file.name }),
      });
      if (!response.ok) throw new Error(String(response.status));
      state.result = await response.json();
    } catch (error) {
      text($("status"), fill(c.error, { msg: error.message || error }));
      $("status").className = "status warn";
      return;
    }
    $("status").className = "status";
    text($("status"), "");
    render(state.result);
  }

  async function init() {
    const response = await fetch("/assets/i18n.json?v=10");
    state.catalog = await response.json();
    paintChrome();
    $("form").addEventListener("submit", submit);
    document.querySelectorAll("[data-lang]").forEach((button) => {
      button.addEventListener("click", () => {
        state.lang = button.getAttribute("data-lang");
        localStorage.setItem("resilimes.lang", state.lang);
        paintChrome();
      });
    });
  }
  // Pure parser functions, exposed for the node parity tests (same
  // pattern as window.ResiliTimeline); the page itself only uses them
  // through submit/renderContents.
  window.ResiliImport = { parseCsv, parseContents, tableFromObjects, hasHeaderRow, tableFromCsvRows, headerNote, isNumericCell, isValueCell, contentsNotes, truncateCell, isFileTooLarge };
  init();
})();
