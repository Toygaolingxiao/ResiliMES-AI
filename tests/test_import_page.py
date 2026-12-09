"""Import page: the dropped file itself is shown under the result.

The page parses the file in the browser (CSV / JSON / JSON lines) and
renders the first rows as a table, so the reader sees what was in the
file, not only the verdict. The parser itself is browser JS; its
behaviour, including the header heuristic, is pinned by a node driver
below (vm sandbox, same pattern as
the timeline scope/whyHref parity tests), not by substring hooks alone.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from resilimes.api.app import create_app
from resilimes.config import HORIZON, Settings
from resilimes.i18n import catalog

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "resilimes" / "demo" / "static"
IMPORT = STATIC / "product" / "import"
IMPORT_JS = IMPORT / "import.js"

# The driver runs import.js in a vm sandbox and exercises the pure
# parser functions it exposes as window.ResiliImport. init() fetches the
# catalogue at load; the stub fetch never resolves, so init stays pending
# and can neither throw nor paint with the stub document.
IMPORT_DRIVER = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf-8");
// Minimal DOM for the submit() behaviour test below: every id returns
// the same stub element; the form and the language buttons capture their
// listeners so the test can invoke submit and a language switch; fetch
// records calls and serves the catalogue plus a canned verdict.
function makeEl() {
  return {
    hidden: false, className: "", textContent: "", children: [],
    appendChild(c) { this.children.push(c); return c; },
    append(...cs) { this.children.push(...cs); },
    replaceChildren(...cs) { this.children = [...cs]; },
    setAttribute() {},
    addEventListener(type, fn) { (this._listeners = this._listeners || {})[type] = fn; },
    getAttribute(name) { return (this._attrs && this._attrs[name]) || null; },
  };
}
const els = {};
const formEl = makeEl();
const langButtons = ["ja", "zh", "en"].map((lang) => {
  const b = makeEl();
  b._attrs = { "data-lang": lang };
  return b;
});
const fetchCalls = [];
let fileTextCalls = 0;
let currentFile = null;
const fileInput = makeEl();
Object.defineProperty(fileInput, "files", { get: () => (currentFile ? [currentFile] : []) });
const catalog = { ja: { import: { title: "T", lead: "L", format: "F", file: "Fi", submit: "S", back: "B", link: "I", empty: "E", fileTooLarge: "TOO BIG {mb} MB", contentsColumn: "Column {n}", contentsTitle: "CT", contentsMeta: "{name}", contentsUnparsed: "U", contentsHeaderNote: "H", contentsNoHeaderNote: "N", loading: "...", error: "ERR {msg}" }, report: {}, timeline: {} }, en: { import: {}, report: {}, timeline: {} }, zh: { import: {}, report: {}, timeline: {} } };
const sandbox = {
  window: {},
  document: {
    getElementById: (id) => {
      if (id === "form") return formEl;
      if (id === "file") return fileInput;
      return (els[id] = els[id] || makeEl());
    },
    querySelector: () => makeEl(),
    querySelectorAll: (sel) => (sel === "[data-lang]" ? langButtons : []),
    documentElement: {},
    createElement: (tag) => { const e = makeEl(); e.tagName = tag; return e; },
  },
  localStorage: { getItem: () => null, setItem: () => {} },
  fetch: (url) => {
    fetchCalls.push(String(url));
    if (String(url).includes("i18n.json")) return Promise.resolve({ json: async () => catalog });
    if (String(url).includes("/api/explain/import")) return Promise.resolve({ ok: true, status: 200, json: async () => ({ ceiling: "unknown", missing: [], unrecognised: [], report: null }) });
    return Promise.resolve({ ok: false, status: 404, json: async () => ({}) });
  },
  console,
};
vm.createContext(sandbox);
vm.runInContext(src, sandbox);
const F = sandbox.window.ResiliImport;
const failures = [];
function check(name, cond, extra) {
  if (!cond) failures.push(extra === undefined ? name : `${name}: ${JSON.stringify(extra)}`);
}
function eq(actual, expected) {
  return JSON.stringify(actual) === JSON.stringify(expected);
}

// Header heuristic: the first CSV row is a header only when it looks like
// labels over values (all text, distinct, and the FIRST data row holds a
// value — a finite number or an ISO date-time with a time component);
// otherwise the row stays data and the columns are numbered.
const headerCsv = F.parseContents("lot,tool,start\nLOT-1,T1,0\nLOT-2,T2,5\n");
check("text header over numeric rows is a header",
  headerCsv && headerCsv.hasHeader === true && eq(headerCsv.columns, ["lot", "tool", "start"])
    && headerCsv.total === 2 && eq(headerCsv.rows, [["LOT-1", "T1", "0"], ["LOT-2", "T2", "5"]]),
  headerCsv);
const noHeaderCsv = F.parseContents("LOT-1,T1,0\nLOT-2,T2,5\n");
check("headerless rows keep the first row as data with numbered columns",
  noHeaderCsv && noHeaderCsv.hasHeader === false && eq(noHeaderCsv.columns, ["Column 1", "Column 2", "Column 3"])
    && noHeaderCsv.total === 2 && eq(noHeaderCsv.rows[0], ["LOT-1", "T1", "0"]),
  noHeaderCsv);
check("all-text rows are data: no number means no positive header evidence",
  (() => { const t = F.parseContents("a,b\nc,d\n"); return t && t.hasHeader === false && t.total === 2; })());
check("numeric-looking header cells are data, not headers",
  (() => { const t = F.parseContents("2023,2024\n100,200\n"); return t && t.hasHeader === false && t.total === 2; })());
check("duplicate header cells are data",
  F.parseContents("a,a\n1,2\n").hasHeader === false);
check("an empty header cell is data",
  F.parseContents("a,,c\n1,2,3\n").hasHeader === false);
check("single text column over numbers is a header",
  (() => { const t = F.parseContents("n\n1\n2\n"); return t && t.hasHeader === true && eq(t.columns, ["n"]) && t.total === 2; })());
check("single numeric column is data",
  (() => { const t = F.parseContents("1\n2\n3\n"); return t && t.hasHeader === false && t.total === 3; })());
check("quoted header cell with a comma still needs numeric evidence",
  F.parseContents('"lot,id",tool\n"LOT,1",T1\n').hasHeader === false);
check("hasHeaderRow is the pure predicate",
  F.hasHeaderRow([["a", "b"], ["1", "2"]]) === true
    && F.hasHeaderRow([["1", "2"], ["3", "4"]]) === false
    && F.hasHeaderRow([["a", "b"], ["c", "d"]]) === false
    && F.hasHeaderRow([["a", "a"], ["1", "2"]]) === false);
check("columnName function is honoured, default is Column N",
  eq(F.tableFromCsvRows([["1", "2"], ["3", "4"]], (n) => `C${n}`).columns, ["C1", "C2"])
    && eq(F.tableFromCsvRows([["1", "2"], ["3", "4"]]).columns, ["Column 1", "Column 2"]));
check("tableFromCsvRows refuses a single row",
  F.tableFromCsvRows([["a", "b"]]) === null);
check("headerNote picks the matching line and stays silent without a key",
  F.headerNote(true, { contentsHeaderNote: "H", contentsNoHeaderNote: "N" }) === "H"
    && F.headerNote(false, { contentsHeaderNote: "H", contentsNoHeaderNote: "N" }) === "N"
    && F.headerNote(undefined, { contentsHeaderNote: "H" }) === ""
    && F.headerNote(true, {}) === "");
check("JSON tables carry no header decision",
  (() => { const t = F.parseContents('[{"a":1},{"a":2}]'); return t && eq(t.columns, ["a"]) && t.hasHeader === undefined; })());

// Review follow-ups (2026-11-29): NaN/Infinity are text, not numbers;
// the positive evidence comes from the FIRST data row only; ISO
// date-times count as values; parseContents honours the columnName
// function it is given.
check("NaN header cell is text, so the row is a header",
  F.parseContents("NaN,tool\n1,2\n").hasHeader === true);
check("Infinity header cell is text, so the row is a header",
  F.parseContents("Infinity,tool\n1,2\n").hasHeader === true);
check("a number only in a later row is not header evidence",
  (() => { const t = F.parseContents("a,b\nc,d\nx,1\n"); return t && t.hasHeader === false && t.total === 3; })());
check("header over a numeric first data row stays a header when later rows are text",
  (() => { const t = F.parseContents("lot,tool,start\nLOT-1,T1,0\nLOT-2,T2,ok\n"); return t && t.hasHeader === true && t.total === 2; })());
check("a header over a text-only first data row is data, not a header",
  (() => { const t = F.parseContents("lot,tool\nLOT-1,T1\nLOT-2,5\n"); return t && t.hasHeader === false && t.total === 3; })());
check("single text column over a text first row is data",
  (() => { const t = F.parseContents("name\nLOT-1\n5\n"); return t && t.hasHeader === false && t.total === 3; })());
check("parseContents honours the columnName function it is given",
  eq(F.parseContents("LOT-1,T1,0\nLOT-2,T2,5\n", (n) => `第${n}列`).columns, ["第1列", "第2列", "第3列"]));
check("an ISO date-time in the first data row is header evidence",
  (() => { const t = F.parseContents("lot,step,tool,event_type,timestamp\nLOT-1,S1,T1,start,2026-11-29T09:11:00\nLOT-2,S1,T1,end,2026-11-29T09:12:00\n"); return t && t.hasHeader === true && eq(t.columns, ["lot", "step", "tool", "event_type", "timestamp"]) && t.total === 2; })());
check("a date without a time component is not header evidence",
  (() => { const t = F.parseContents("lot,tool\nLOT-1,2026-11-29\nLOT-2,2026-11-30\n"); return t && t.hasHeader === false; })());
// Known residual (disclosed in the PR): a two-row headerless file whose
// second row already holds a value is still read as a header — two rows
// carry no signal to tell the readings apart.
check("known limit: two-row headerless file with a value in row two reads as a header",
  (() => { const t = F.parseContents("LOT-1,T1\nLOT-2,5\n"); return t && t.hasHeader === true && t.total === 1; })());
check("a +5 header cell is numeric, so the row is data",
  F.parseContents("+5,tool\n1,2\n").hasHeader === false);
check("full-width digits are not numeric evidence",
  (() => { const t = F.parseContents("lot,tool\nLOT-1,\uFF11\uFF12\uFF13\n"); return t && t.hasHeader === false; })());
check("header distinctness is case-sensitive",
  F.parseContents("Lot,lot\n1,2\n").hasHeader === true);
check("header names keep their raw spelling, untrimmed",
  eq(F.parseContents(" lot , tool \n1,2\n").columns, [" lot ", " tool "]));
// H2: a stray quote mid-field is literal text, not a quoted field.
check("inch mark does not swallow the next row",
  eq(F.parseCsv('name,size\nnail,5" long\nbolt,3\n'),
    [["name", "size"], ["nail", '5" long'], ["bolt", "3"]]),
  F.parseCsv('name,size\nnail,5" long\nbolt,3\n'));
check("stray quote inside a number keeps the row",
  eq(F.parseCsv('a,b\n1,2"3\n4,5\n'), [["a", "b"], ["1", '2"3'], ["4", "5"]]),
  F.parseCsv('a,b\n1,2"3\n4,5\n'));
check("quoted field with a comma still parses",
  eq(F.parseCsv('"a, b",c\n1,2\n'), [["a, b", "c"], ["1", "2"]]));
check("doubled quote inside a quoted field is one quote",
  eq(F.parseCsv('"a""b",c\n'), [['a"b', "c"]]));
check("newline inside a quoted field is kept",
  eq(F.parseCsv('"a\nb",c\n1,2\n'), [["a\nb", "c"], ["1", "2"]]));
check("unclosed quote fails the parse instead of swallowing rows",
  F.parseCsv('"abc\ndef') === null && F.parseContents('"abc\ndef') === null,
  F.parseCsv('"abc\ndef'));
check("CR-only line endings still split rows",
  eq(F.parseCsv("a,b\rc,d\r"), [["a", "b"], ["c", "d"]]));
check("CRLF still splits rows",
  eq(F.parseCsv("a,b\r\n1,2\r\n"), [["a", "b"], ["1", "2"]]));
check("missing trailing newline still flushes the last row",
  eq(F.parseCsv("a,b\n1,2"), [["a", "b"], ["1", "2"]]));

// H1: columns and rows are bounded; totals stay honest.
const wide = [];
for (let i = 0; i < 200; i++) {
  const o = {};
  for (let k = 0; k < 100; k++) o[`k${i}_${k}`] = 1;
  wide.push(o);
}
const wideTable = F.tableFromObjects(wide);
check("wide JSON shows 20 columns of 20000",
  wideTable.columns.length === 20 && wideTable.columnsTotal === 20000, wideTable.columnsTotal);
check("wide JSON materialises 100 rows of 200",
  wideTable.rows.length === 100 && wideTable.total === 200 && wideTable.rows[0].length === 20,
  [wideTable.rows.length, wideTable.total]);
const lateKey = Array.from({ length: 250 }, (_, i) => (i === 249 ? { a: 1, late: 1 } : { a: 1 }));
const lateTable = F.tableFromObjects(lateKey);
check("a key first seen after item 200 is no longer dropped",
  eq(lateTable.columns, ["a", "late"]) && lateTable.columnsTotal === 2, lateTable.columns);
const wideCsv = "h0,h1,h2,h3,h4,h5,h6,h7,h8,h9,h10,h11,h12,h13,h14,h15,h16,h17,h18,h19,h20,h21,h22,h23,h24,h25,h26,h27,h28,h29\n"
  + "0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29\n"
  + "0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29\n";
const wideCsvTable = F.parseContents(wideCsv);
check("wide CSV header is cut to 20 columns with the true count kept",
  wideCsvTable.columns.length === 20 && wideCsvTable.columnsTotal === 30 && wideCsvTable.total === 2
    && wideCsvTable.rows[0].length === 20,
  wideCsvTable);
const manyRows = Array.from({ length: 250 }, (_, i) => ({ a: i }));
const manyTable = F.tableFromObjects(manyRows);
check("250 rows materialise 100 with total 250",
  manyTable.rows.length === 100 && manyTable.total === 250, [manyTable.rows.length, manyTable.total]);

// Ragged rows: the widest row sets the column count, not the first row.
const raggedNote = { contentsColumnsNote: "first {shown} of {total}", contentsSkippedNote: "skipped {skipped}" };
const row22 = Array.from({ length: 22 }, (_, i) => i).join(",");
const raggedTable = F.parseContents(`a,b\n${row22}\n${row22}\n`);
check("ragged header keeps the true column count and aligns cells",
  raggedTable && raggedTable.hasHeader === true && raggedTable.columnsTotal === 22
    && raggedTable.columns.length === 20 && raggedTable.rows[0].length === 20
    && eq(raggedTable.columns.slice(0, 2), ["a", "b"]) && raggedTable.columns[2] === "Column 3"
    && raggedTable.generatedFrom === 2 && raggedTable.total === 2,
  raggedTable);
check("ragged header shows the truncation note",
  eq(F.contentsNotes(raggedTable, raggedNote), ["first 20 of 22"]));
const ragged5 = F.parseContents("a,b\n0,1,2,3,4\n0,1,2,3,4\n");
check("ragged header within the cap shows all columns, numbered past the header",
  ragged5 && ragged5.hasHeader === true && ragged5.columnsTotal === 5
    && eq(ragged5.columns, ["a", "b", "Column 3", "Column 4", "Column 5"])
    && ragged5.generatedFrom === 2 && ragged5.rows[0].length === 5,
  ragged5);
check("ragged header within the cap hides nothing, so no note",
  eq(F.contentsNotes(ragged5, raggedNote), []));
const raggedNoHeader = F.parseContents(`0,1\n${row22}\n${row22}\n`);
check("ragged headerless rows count columns from the widest row",
  raggedNoHeader && raggedNoHeader.hasHeader === false && raggedNoHeader.columnsTotal === 22
    && raggedNoHeader.columns.length === 20 && raggedNoHeader.generatedFrom === 0
    && raggedNoHeader.total === 3,
  raggedNoHeader);
check("generated column names honour the columnName function",
  eq(F.parseContents("a,b\n0,1,2,3,4\n0,1,2,3,4\n", (n) => `第${n}列`).columns,
    ["a", "b", "第3列", "第4列", "第5列"]));
check("tableFromCsvRows records where generated names start",
  F.tableFromCsvRows([["a", "b"], ["0", "1", "2"]]).generatedFrom === 2
    && F.tableFromCsvRows([["a", "b"], ["0", "1"]]).generatedFrom === undefined
    && F.tableFromCsvRows([["0", "1"], ["2", "3", "4"]]).generatedFrom === 0);
check("a wider header than the data still sets the column count",
  (() => { const t = F.tableFromCsvRows([["h0", "h1", "h2", "h3", "h4"], ["0", "1"], ["2", "3"]]);
    return t && t.hasHeader === true && t.columnsTotal === 5 && eq(t.columns, ["h0", "h1", "h2", "h3", "h4"])
      && t.generatedFrom === undefined && t.total === 2; })());
check("the widest row counts even past the 100-row window",
  (() => {
    const first100 = Array.from({ length: 100 }, () => "0,1").join("\n");
    const t = F.parseContents(`a,b\n${first100}\n${row22}\n0,1\n`);
    return t && t.hasHeader === true && t.columnsTotal === 22 && t.total === 102
      && t.rows.length === 100 && eq(F.contentsNotes(t, raggedNote), ["first 20 of 22"]);
  })());

// An ISO date-time or bare clock time is a value, so a timestamp log's first row stays data.
check("timestamp log keeps its first row as data",
  (() => { const t = F.parseContents("2026-12-01T09:00:00,OK\n2026-12-01T09:01:00,OK\n");
    return t && t.hasHeader === false && t.total === 2
      && eq(t.rows[0], ["2026-12-01T09:00:00", "OK"]); })());
check("single-column timestamp log keeps every row",
  (() => { const t = F.parseContents("2026-12-01T09:00:00\n2026-12-01T09:01:00\n2026-12-01T09:02:00\n");
    return t && t.hasHeader === false && t.total === 3; })());
check("space-separated timestamp is a value too",
  F.parseContents("2026-12-01 09:00:00,OK\n2026-12-01 09:01:00,OK\n").hasHeader === false);
check("hasHeaderRow rejects ISO date-time header cells",
  F.hasHeaderRow([["2026-12-01T09:00:00", "OK"], ["2026-12-01T09:01:00", "OK"]]) === false
    && F.hasHeaderRow([["lot", "at"], ["LOT-1", "2026-12-01T09:00:00"]]) === true);
check("a date without a time component is still text, not a value",
  (() => { const t = F.parseContents("2026-12-01,OK\n2026-12-02,OK\n");
    return t && t.hasHeader === false && t.total === 2; })());
check("lowercase t/z timestamps are values too",
  F.hasHeaderRow([["2026-12-01t09:00:00", "OK"], ["2026-12-01t09:01:00", "OK"]]) === false
    && F.hasHeaderRow([["2026-12-01T09:00:00z", "OK"], ["2026-12-01T09:01:00z", "OK"]]) === false);
check("an hour-only offset is a value",
  (() => { const t = F.parseContents("2026-12-01T09:00:00+09,OK\n2026-12-01T09:01:00+09,OK\n");
    return t && t.hasHeader === false && t.total === 2; })());
check("an offset timestamp in the first data row is header evidence",
  (() => { const t = F.parseContents("lot,at\nLOT-1,2026-12-01T09:00:00+09\nLOT-2,2026-12-01T09:01:00+09\n");
    return t && t.hasHeader === true && t.total === 2; })());
check("a comma decimal second is a value",
  (() => { const t = F.parseContents('"2026-12-01T09:00:00,5",OK\n"2026-12-01T09:01:00,5",OK\n');
    return t && t.hasHeader === false && t.total === 2; })());
check("bare clock times are values, including date/time split columns",
  F.hasHeaderRow([["09:00:00", "OK"], ["09:01:00", "OK"]]) === false
    && F.hasHeaderRow([["2026-12-01", "09:00:00"], ["2026-12-02", "5"]]) === false
    && F.parseContents("2026-12-01,09:00:00\n2026-12-02,09:01:00\n").hasHeader === false);
check("a pure-date header over a numeric row is a header",
  F.hasHeaderRow([["2026-12-01", "lot"], ["2026-12-02", "5"]]) === true);

// H3: a broken JSONL line is skipped and counted, never folded into CSV.
const partial = F.parseContents('{"a":1}\nBAD\n{"a":2}\n');
check("broken JSONL line renders the good rows with a skip count",
  partial && eq(partial.columns, ["a"]) && eq(partial.rows, [["1"], ["2"]])
    && partial.total === 2 && partial.skipped === 1,
  partial);
const scalarLine = F.parseContents('{"a":1}\n42\n{"a":2}');
check("a scalar JSONL line is skipped, not rendered as a blank row",
  scalarLine && scalarLine.total === 2 && scalarLine.skipped === 1 && scalarLine.rows.length === 2,
  scalarLine);
check("all-bad JSONL is unparsed, not a CSV table",
  F.parseContents('{"a":}\n{bad}') === null);
check("JSON-smelling input never falls through to CSV",
  F.parseContents("{bad}\nmore bad") === null);
check("whole-document JSON still works",
  eq(F.parseContents('[{"a":1},{"a":2,"b":9}]').columns, ["a", "b"])
    && F.parseContents('[{"a":1},{"a":2,"b":9}]').total === 2);
check("JSONL key union still works",
  eq(F.parseContents('{"a":1}\n{"a":2,"b":9}').columns, ["a", "b"]));
// H3, second half: a bad FIRST line must not resurrect the fake table.
// The JSONL attempt runs before the CSV fallback for every input; a
// JSON-smelling file needs one object line, anything else needs two,
// so a real CSV with a single JSON-looking line is not hijacked.
const badFirst = F.parseContents('BAD\n{"a":1}\n{"a":2}\n');
check("bad first JSONL line renders the good rows with a skip count",
  badFirst && eq(badFirst.columns, ["a"]) && eq(badFirst.rows, [["1"], ["2"]])
    && badFirst.total === 2 && badFirst.skipped === 1,
  badFirst);
check("scalar first line is skipped, not the header",
  eq(F.parseContents('42\n{"a":1}\n{"a":2}\n').columns, ["a"])
    && F.parseContents('42\n{"a":1}\n{"a":2}\n').skipped === 1);
check("leading log line is skipped, not the header",
  eq(F.parseContents('log start 2026-11-25\n{"a":1}\n{"a":2}\n').columns, ["a"]));
check("comment first line is skipped, not the header",
  F.parseContents('# header\n{"a":1}\n{"a":2}\n').skipped === 1);
check("CR-only JSONL still splits rows",
  eq(F.parseContents('{"a":1}\r{"a":2}\r').rows, [["1"], ["2"]]));
check("a CSV with one JSON-looking line stays a CSV",
  eq(F.parseContents('a,b\n1,2\n{"x":9}\n3,4').columns, ["a", "b"])
    && F.parseContents('a,b\n1,2\n{"x":9}\n3,4').total === 3);
check("ghost empty row from CR CR LF is filtered",
  F.parseContents("a,b\r\r\n1,2").total === 1);

// M4: a leading BOM does not leak into the first column name.
check("BOM is stripped from the first header",
  eq(F.parseContents("\uFEFFa,b\n1,2\n").columns, ["a", "b"]));

// Unchanged behaviour: empty, single-line, and non-tabular JSON stay unparsed.
check("empty and blank files are unparsed",
  F.parseContents("") === null && F.parseContents("   \n  ") === null);
check("single-line CSV is unparsed",
  F.parseContents("only,one\n") === null);
check("JSON scalar array is unparsed",
  F.parseContents("[1,2,3]") === null);
check("JSON array of arrays is unparsed",
  F.parseContents("[[1,2],[3,4]]") === null);

// contentsNotes: one short line per hidden fact, none when nothing hides.
const noteCopy = { contentsColumnsNote: "first {shown} of {total}", contentsSkippedNote: "skipped {skipped}" };
check("column truncation note names shown and total",
  eq(F.contentsNotes({ columns: ["a"], columnsTotal: 5 }, noteCopy), ["first 1 of 5"]));
check("skipped-lines note names the count",
  eq(F.contentsNotes({ columns: ["a"], columnsTotal: 1, skipped: 2 }, noteCopy), ["skipped 2"]));
check("both notes appear together, columns first",
  eq(F.contentsNotes({ columns: ["a"], columnsTotal: 5, skipped: 2 }, noteCopy),
    ["first 1 of 5", "skipped 2"]));
check("no note when nothing is hidden",
  eq(F.contentsNotes({ columns: ["a"], columnsTotal: 1 }, noteCopy), []));
check("missing catalogue keys produce no note, not an empty paragraph",
  eq(F.contentsNotes({ columns: ["a"], columnsTotal: 5, skipped: 2 }, {}), []));

// truncateCell: code-point truncation, never a split surrogate pair.
check("short cell is unchanged",
  F.truncateCell("abc") === "abc");
check("120 code points are unchanged",
  F.truncateCell("a".repeat(120)) === "a".repeat(120));
check("121 code points are cut to 120 plus an ellipsis",
  F.truncateCell("a".repeat(200)) === "a".repeat(120) + "…");
check("a surrogate pair at the cut stays whole",
  F.truncateCell("a".repeat(119) + "\u{1F600}" + "b") === "a".repeat(119) + "\u{1F600}" + "…"
    && Array.from(F.truncateCell("a".repeat(119) + "\u{1F600}" + "b")).length === 121);
// File-size gate: 2,000,000 bytes, the conservative equivalent of the
// server's 2,000,000-character ImportBody.text limit (in UTF-8 every
// character is at least one byte). The boundary is strict: exactly
// 2,000,000 bytes is accepted, one byte more is not.
check("exactly 2,000,000 bytes is not too large",
  F.isFileTooLarge(2_000_000) === false);
check("one byte over 2,000,000 is too large",
  F.isFileTooLarge(2_000_001) === true);
check("empty and small files are not too large",
  F.isFileTooLarge(0) === false && F.isFileTooLarge(1024) === false);
// jsonLinesTable only ever parses lines starting with `{`: a CSV file
// reaches it first, and a quoted field can hold millions of newlines —
// trying JSON.parse on each of those lines cost about 11µs apiece
// (about 27 s for a 5 MB file). The skipped count is unchanged: a
// non-`{` line could only ever have been skipped, never a table row.
check("non-object lines are skipped and counted without a parse attempt",
  (() => { const t = F.parseContents('{"a":1}\n42\n"str"\n[1,2]\nplain\n{"a":2}\n');
    return t && t.total === 2 && t.skipped === 4 && eq(t.rows, [["1"], ["2"]]); })());
check("an object line with leading whitespace still parses",
  (() => { const t = F.parseContents('  {"a":1}\n{"a":2}\n'); return t && t.total === 2 && (t.skipped || 0) === 0; })());
check("a quoted field holding many newlines still parses as one cell",
  (() => {
    const text = 'lot,note\nLOT-1,"' + 'x\n'.repeat(2000) + '"\nLOT-2,ok\n';
    const t = F.parseContents(text);
    return t && t.total === 3 && t.rows[1][1].split('\n').length - 1 === 2000;
  })());

// submit() behaviour: the size gate must be wired into submit, not only
// defined as a pure function — deleting the `return` in the gate used
// to leave every test green. Runs async after the sync checks above;
// the report prints when it settles.
const submitBehaviour = (async () => {
  const tick = () => new Promise((r) => setTimeout(r, 0));
  await tick(); await tick(); await tick();
  const submit = formEl._listeners && formEl._listeners.submit;
  check("submit listener is attached by init", typeof submit === "function");
  if (typeof submit !== "function") return;
  const event = { preventDefault() {} };
  const posts = () => fetchCalls.filter((u) => u.includes("/api/explain/import")).length;
  // A small file goes through: read once, POSTed once, verdict shown.
  currentFile = { name: "small.csv", size: 100, text: async () => { fileTextCalls++; return "a,b\n1,2\n"; } };
  await submit(event);
  await tick(); await tick();
  check("small file is read once", fileTextCalls === 1, fileTextCalls);
  check("small file is POSTed once", posts() === 1, posts());
  check("small file shows its verdict", els.result.hidden === false, els.result.hidden);
  // An oversize file is refused before any read or POST.
  const readsBefore = fileTextCalls;
  currentFile = { name: "big.csv", size: 2_000_001, text: async () => { fileTextCalls++; return "x"; } };
  await submit(event);
  await tick(); await tick();
  check("oversize file is never read", fileTextCalls === readsBefore, fileTextCalls);
  check("oversize file is never POSTed", posts() === 1, posts());
  check("oversize file shows the refusal", els.status.textContent.includes("TOO BIG"), els.status.textContent);
  check("oversize file warns", els.status.className.includes("warn"), els.status.className);
  check("oversize file hides the contents", els.contents.hidden === true, els.contents.hidden);
  check("oversize file hides the verdict", els.result.hidden === true, els.result.hidden);
  // A language switch after the refusal must not resurrect the verdict:
  // paintChrome re-renders a set state.result, so the refusal has to
  // clear it, not only hide the element.
  langButtons[1]._listeners.click();
  await tick(); await tick();
  check("no stale verdict after a language switch", els.result.hidden === true, els.result.hidden);
})();
submitBehaviour.then(() => console.log(JSON.stringify({ failures })));
"""


def test_import_page_has_a_contents_section_under_the_result() -> None:
    html = (IMPORT / "import.html").read_text(encoding="utf-8")
    assert 'id="contents"' in html
    assert html.index('id="result"') < html.index('id="contents"')
    # Anchor to the closing quote: a bare "?v=4" substring would also
    # match "?v=40" / "?v=400" and silently pass a drifted version.
    # Anchor to `src="` as well: without it a rewritten URL whose path
    # merely contains the target (e.g. `//assets/...` or a foreign
    # origin) would pass. The count pins the reference to exactly one
    # <script> tag: a second copy (e.g. a pasted duplicate with another
    # version) must fail.
    assert 'src="/assets/product/import/import.js?v=6"' in html
    assert '/assets/product/import/import.js"' not in html
    assert html.count("/assets/product/import/import.js") == 1


def test_import_script_parses_and_renders_the_file() -> None:
    script = (IMPORT / "import.js").read_text(encoding="utf-8")
    for hook in (
        "function parseContents",
        "function parseCsv",
        "function tableFromObjects",
        "function hasHeaderRow",
        "function tableFromCsvRows",
        "function headerNote",
        "function isNumericCell",
        "function isValueCell",
        "function renderContents",
        "window.ResiliImport",
        "contentsTitle",
        "contentsMeta",
        "contentsColumn",
        "contentsHeaderNote",
        "contentsNoHeaderNote",
        "function jsonLinesTable",
        "function renderContents",
        "function contentsNotes",
        "function truncateCell",
        "function isFileTooLarge",
        "IMPORT_MAX_FILE_BYTES = 2_000_000",
        "c.fileTooLarge",
        "window.ResiliImport",
        "contentsTitle",
        "contentsMeta",
        "contentsColumnsNote",
        "contentsSkippedNote",
        "contentsUnparsed",
    ):
        assert hook in script
    # The preview is a preview: rows, cells and columns are capped.
    assert "MAX_SHOWN = 100" in script
    assert "MAX_CELL = 120" in script
    assert "MAX_COLUMNS = 20" in script
    # The size gate runs before the file is read: refusing after
    # file.text() would already have paid the read, and refusing after
    # the POST would have paid the verdict too.
    assert script.index("isFileTooLarge(file.size)") < script.index("await file.text()")
    assert script.index("isFileTooLarge(file.size)") < script.index('fetch("/api/explain/import"')
    # Both branches that hide the verdict (empty submit, oversize
    # refusal) clear state.result: paintChrome re-renders it on a
    # language switch, and a hidden-but-set result would resurrect.
    assert script.count("state.result = null") == 2


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_import_parser_behaviour_parity(tmp_path: Path) -> None:
    driver = tmp_path / "import_parser_driver.cjs"
    driver.write_text(IMPORT_DRIVER, encoding="utf-8")
    result = subprocess.run(
        ["node", str(driver), str(IMPORT_JS)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    report = json.loads(result.stdout.strip().splitlines()[-1])
    assert report["failures"] == []


def test_contents_strings_exist_in_every_language() -> None:
    data = catalog()
    for lang in ("en", "zh", "ja"):
        section = data[lang]["import"]
        assert section["contentsTitle"].strip()
        assert "{total}" in section["contentsMeta"]
        assert "{shown}" in section["contentsMeta"]
        assert "{name}" in section["contentsMeta"]
        assert "{n}" in section["contentsColumn"]
        assert section["contentsHeaderNote"].strip()
        assert section["contentsNoHeaderNote"].strip()
        assert "{shown}" in section["contentsColumnsNote"]
        assert "{total}" in section["contentsColumnsNote"]
        assert "{skipped}" in section["contentsSkippedNote"]
        assert section["contentsUnparsed"].strip()
        assert "{mb}" in section["fileTooLarge"]
        assert section["fileTooLarge"].strip()


def test_import_route_still_serves_the_page() -> None:
    settings = Settings(
        mode="mock", fab="sample", horizon=HORIZON, scout_signing_secret="<redacted>"
    )
    client = TestClient(create_app(settings))
    response = client.get("/import")
    assert response.status_code == 200
    assert 'id="contents"' in response.text
    # Served page must carry the same versioned script as the file on
    # disk; the disk-only pin above cannot catch a serving-layer drift.
    assert 'src="/assets/product/import/import.js?v=6"' in response.text
