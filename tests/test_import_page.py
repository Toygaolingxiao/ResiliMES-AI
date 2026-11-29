"""Import page: the dropped file itself is shown under the result.

The page parses the file in the browser (CSV / JSON / JSON lines) and
renders the first rows as a table, so the reader sees what was in the
file, not only the verdict. The parser itself is browser JS; the header
heuristic is pinned by a node driver below (vm sandbox, same pattern as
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
const sandbox = {
  window: {},
  document: { getElementById: () => null, querySelector: () => null, querySelectorAll: () => [], documentElement: {} },
  localStorage: { getItem: () => null, setItem: () => {} },
  fetch: () => new Promise(() => {}),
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

// Unchanged behaviour: empty, single-line, and non-tabular JSON stay unparsed.
check("empty and blank files are unparsed",
  F.parseContents("") === null && F.parseContents("   \n  ") === null);
check("single-line CSV is unparsed",
  F.parseContents("only,one\n") === null);
check("JSON scalar array is unparsed",
  F.parseContents("[1,2,3]") === null);
console.log(JSON.stringify({ failures }));
"""


def test_import_page_has_a_contents_section_under_the_result() -> None:
    html = (IMPORT / "import.html").read_text(encoding="utf-8")
    assert 'id="contents"' in html
    assert html.index('id="result"') < html.index('id="contents"')
    # Anchor to the closing quote: a bare "?v=4" substring would also
    # match "?v=40" / "?v=400" and silently pass a drifted version.
    # The count pins the reference to exactly one <script> tag: a second
    # copy (e.g. a pasted duplicate with another version) must fail.
    assert '/assets/product/import/import.js?v=4"' in html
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
        "contentsUnparsed",
    ):
        assert hook in script
    # The preview is a preview: rows and cells are capped.
    assert "MAX_SHOWN = 100" in script
    assert "MAX_CELL = 120" in script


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
        assert section["contentsUnparsed"].strip()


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
    assert '/assets/product/import/import.js?v=4"' in response.text
