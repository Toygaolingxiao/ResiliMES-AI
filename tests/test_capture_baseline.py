"""Screenshot-baseline capture tool: lib.mjs behaviour + capture.mjs pins.

The capture tool itself runs against a live demo server (see
tools/screenshot-baseline/README.md); these tests pin the parts that
do not need a browser: the pure helpers in lib.mjs (shot naming,
page readiness predicates, partial-manifest semantics) and the
structural guarantees of capture.mjs (no network-idle wait, a fresh
page per shot, failures recorded, manifest written once the loop
starts). Structural assertions are anchored on the shot() function
body itself (sliced out by its braces), not on substrings anywhere
in the file: a comment or a hoisted call elsewhere must not satisfy
them.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "tools" / "screenshot-baseline"
LIB = BASELINE / "lib.mjs"

CAPTURE_DRIVER = r"""
import { pathToFileURL } from "node:url";
const libPath = process.argv[2];
const { shotName, pageIsReady, buildManifest, READY_KINDS } = await import(
  pathToFileURL(libPath).href
);
const failures = [];
function check(name, cond, extra) {
  if (!cond) failures.push(extra === undefined ? name : `${name}: ${JSON.stringify(extra)}`);
}
function stubDoc(nodes) {
  return { querySelector: (sel) => (sel in nodes ? nodes[sel] : null) };
}
check(
  "shotName basic",
  shotName({ id: "console" }, "en", "light", 1440, false) === "console__en__light__1440w",
);
check(
  "shotName pseudo",
  shotName({ id: "console" }, "en", "light", 1440, true) ===
    "console__en__light__1440w__pseudo",
);
globalThis.document = stubDoc({ "#version": { textContent: " v1.2.3 ", children: [] } });
check("text non-empty", pageIsReady({ kind: "text", selector: "#version" }) === true);
globalThis.document = stubDoc({ "#version": { textContent: "  \n ", children: [] } });
check("text whitespace-only", pageIsReady({ kind: "text", selector: "#version" }) === false);
globalThis.document = stubDoc({});
check("text missing node", pageIsReady({ kind: "text", selector: "#version" }) === false);
globalThis.document = stubDoc({ ".tl-labels": { textContent: "", children: [{}, {}] } });
check(
  "children present",
  pageIsReady({ kind: "children", selector: ".tl-labels" }) === true,
);
globalThis.document = stubDoc({ ".tl-labels": { textContent: "", children: [] } });
check(
  "children empty",
  pageIsReady({ kind: "children", selector: ".tl-labels" }) === false,
);
globalThis.document = stubDoc({ ".tl-labels": { textContent: "label", children: [] } });
check(
  "children ignores text",
  pageIsReady({ kind: "children", selector: ".tl-labels" }) === false,
);
globalThis.document = stubDoc({ ".tl-labels": { textContent: "", children: [] } });
check("unknown kind", pageIsReady({ kind: "bogus", selector: ".tl-labels" }) === false);
check(
  "ready kinds",
  JSON.stringify(READY_KINDS) ===
    JSON.stringify(["text", "children", "console", "timeline"]),
);
globalThis.document = stubDoc({
  "#version": { textContent: "1.0.0", children: [] },
  "#panel-fab": { hidden: true },
});
check(
  "console fab hidden",
  pageIsReady({ kind: "console", selector: "#version" }) === true,
);
globalThis.document = stubDoc({
  "#version": { textContent: "1.0.0", children: [] },
  "#panel-fab": { hidden: false },
});
check(
  "console fab shown without body",
  pageIsReady({ kind: "console", selector: "#version" }) === false,
);
globalThis.document = stubDoc({
  "#version": { textContent: "1.0.0", children: [] },
  "#panel-fab": { hidden: false },
  "#panel-fab .fx-body": {},
});
check(
  "console fab shown with body",
  pageIsReady({ kind: "console", selector: "#version" }) === true,
);
globalThis.document = stubDoc({
  "#version": { textContent: "  ", children: [] },
  "#panel-fab": { hidden: true },
});
check(
  "console version empty",
  pageIsReady({ kind: "console", selector: "#version" }) === false,
);
globalThis.document = stubDoc({
  ".tl-labels": { textContent: "", children: [{}] },
  ".tl-empty": { textContent: "", hidden: true },
});
check(
  "timeline labels present",
  pageIsReady({ kind: "timeline", selector: ".tl-labels" }) === true,
);
globalThis.document = stubDoc({
  ".tl-labels": { textContent: "", children: [] },
  ".tl-empty": { textContent: "No work matches these filters.", hidden: false },
});
check(
  "timeline empty state shown",
  pageIsReady({ kind: "timeline", selector: ".tl-labels" }) === true,
);
globalThis.document = stubDoc({
  ".tl-labels": { textContent: "", children: [] },
  ".tl-empty": { textContent: "", hidden: true },
});
check(
  "timeline empty state hidden",
  pageIsReady({ kind: "timeline", selector: ".tl-labels" }) === false,
);
const full = buildManifest({
  base: "http://127.0.0.1:8000",
  shots: [{ id: "a", ready: { kind: "text", selector: "#version" } }],
  failures: [],
  expectedShotCount: 1,
  matrixVersion: 2,
  readyTimeoutMs: 300000,
  playwright: "1.65.1",
  browser: "125.0.0.0",
});
check("manifest complete", full.complete === true);
check(
  "manifest fields",
  full.base === "http://127.0.0.1:8000" &&
    full.expected_shot_count === 1 &&
    full.matrix_version === 2 &&
    full.ready_timeout_ms === 300000 &&
    full.playwright === "1.65.1" &&
    full.browser === "125.0.0.0" &&
    typeof full.captured_at === "string" &&
    full.shots[0].ready.kind === "text",
);
const partial = buildManifest({
  base: "http://127.0.0.1:8000",
  shots: [],
  failures: [{ id: "a", stage: "ready" }],
  expectedShotCount: 1,
  matrixVersion: 2,
  readyTimeoutMs: 300000,
  playwright: "1.65.1",
  browser: "125.0.0.0",
});
check("manifest partial", partial.complete === false && partial.failures.length === 1);
const short = buildManifest({
  base: "http://127.0.0.1:8000",
  shots: [{ id: "a" }],
  failures: [],
  expectedShotCount: 2,
  matrixVersion: 2,
  readyTimeoutMs: 300000,
  playwright: "1.65.1",
  browser: "125.0.0.0",
});
check("manifest short without failures", short.complete === false);
const failedButFull = buildManifest({
  base: "http://127.0.0.1:8000",
  shots: [{ id: "a" }],
  failures: [{ id: "b", stage: "goto" }],
  expectedShotCount: 1,
  matrixVersion: 2,
  readyTimeoutMs: 300000,
  playwright: "1.65.1",
  browser: "125.0.0.0",
});
check("manifest complete needs no failures", failedButFull.complete === false);
console.log(JSON.stringify({ failures }));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_capture_baseline_lib_parity(tmp_path: Path) -> None:
    driver = tmp_path / "capture_lib_driver.mjs"
    driver.write_text(CAPTURE_DRIVER, encoding="utf-8")
    result = subprocess.run(
        ["node", str(driver), str(LIB)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    report = json.loads(result.stdout.strip().splitlines()[-1])
    assert report["failures"] == []


def _shot_function_body() -> str:
    """Return the text of capture.mjs's shot() function, braces to braces.

    shot() is the only top-level function whose body lines are indented,
    so its closing brace is the first column-0 ``}`` after its header.
    """
    src = (BASELINE / "capture.mjs").read_text(encoding="utf-8")
    start = src.index("async function shot(")
    end = src.index("\n}\n", start)
    return src[start : end + 3]


def test_capture_does_not_wait_on_networkidle() -> None:
    src = (BASELINE / "capture.mjs").read_text(encoding="utf-8")
    shot_fn = _shot_function_body()
    # F6: anchor on the goto call itself, not on the word appearing
    # anywhere — the word is legitimate in prose comments.
    assert 'waitUntil: "networkidle"' not in src
    goto = re.search(
        r"await page\.goto\(base \+ pageSpec\.path, "
        r'\{ waitUntil: "domcontentloaded" \}\)',
        shot_fn,
    )
    assert goto, "goto must wait only for domcontentloaded, inside shot()"
    # A 404/500 page must fail at goto, never burn the ready timeout:
    # the ok() check follows the goto call inside the same function.
    after_goto = shot_fn[goto.end() :]
    assert re.search(r"if \(!response \|\| !response\.ok\(\)\)", after_goto), (
        "goto response must be checked before the ready wait"
    )
    # F10: the fresh page must be created inside shot(), once per shot.
    # Exactly one newPage() call in the whole file, and it is the
    # assignment inside shot() — hoisting it to the main loop would
    # leave shot() without it.
    assert src.count("browser.newPage()") == 1
    assert "page = await browser.newPage();" in shot_fn
    assert "context.newPage()" not in src
    # The setup stage is set before the page exists, so a newPage()
    # failure is a setup failure, never "unknown".
    assert shot_fn.index('let stage = "setup"') < shot_fn.index("browser.newPage()")
    # F7 bite: the stretch must run only after the ready wait proves
    # paint() finished — order inside shot(), not just co-occurrence.
    assert shot_fn.index("waitForFunction(pageIsReady") < shot_fn.index(
        "page.evaluate(stretchText)"
    )
    assert "buildManifest" in src
    assert "failures" in src
    # F8: exit 1 only on the incomplete branch, never on success.
    assert re.search(
        r"if \(manifest\.complete\) \{[\s\S]*?else \{[\s\S]*?process\.exitCode = 1",
        src,
    )


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_capture_rejects_bare_cli_flags() -> None:
    """A bare --base / --out / --ready-timeout-ms must exit 2, not fall back.

    The guard runs before the preflight, so no server or browser is
    needed: the script exits while parsing argv.
    """
    capture = BASELINE / "capture.mjs"
    for flag in ("--base", "--out", "--ready-timeout-ms"):
        result = subprocess.run(
            ["node", str(capture), flag],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 2, (flag, result.returncode, result.stderr)
        assert f"{flag} requires {flag}=<value>" in result.stderr
    bad_value = subprocess.run(
        ["node", str(capture), "--ready-timeout-ms=abc"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert bad_value.returncode == 2


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_capture_preflight_failure_drops_stale_manifest(tmp_path: Path) -> None:
    """A failed preflight must delete a stale manifest, never keep it.

    A complete:true manifest from an earlier run in the same --out
    directory would otherwise be mistaken for this run's result.
    The preflight fails fast against a closed port, so this is quick.
    """
    out_dir = tmp_path / "baselines"
    out_dir.mkdir()
    stale = out_dir / "manifest.json"
    stale.write_text('{"complete": true}', encoding="utf-8")
    result = subprocess.run(
        [
            "node",
            str(BASELINE / "capture.mjs"),
            "--base=http://127.0.0.1:1",
            f"--out={out_dir}",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)
    assert not stale.exists(), "stale manifest must be removed on preflight failure"


def test_capture_matrix_ready_selectors_are_pinned() -> None:
    matrix = json.loads((BASELINE / "matrix.json").read_text(encoding="utf-8"))
    assert matrix["version"] == 2
    assert matrix["expected_shot_count"] == 49
    for page in matrix["pages"]:
        assert "ready_selector" not in page
        ready = page["ready"]
        assert ready["kind"] in ("text", "children", "console", "timeline")
        assert ready["selector"] not in ("", "body")
    package = json.loads((BASELINE / "package.json").read_text(encoding="utf-8"))
    assert package["devDependencies"]["playwright"] == "1.65.1"
    lockfile = json.loads((BASELINE / "package-lock.json").read_text(encoding="utf-8"))
    assert lockfile["lockfileVersion"] == 3
    packages = lockfile["packages"]
    # Version alone is not a pin: integrity + resolved URL + the
    # playwright-core twin must match the recorded 1.65.1 exactly.
    playwright = packages["node_modules/playwright"]
    assert playwright["version"] == "1.65.1"
    assert playwright["resolved"].endswith("playwright-1.65.1.tgz")
    assert (
        playwright["integrity"]
        == "sha512-vJ1FuoOrNwOKHUIVEvSt3jT1L+wjjDpwhwIstKtfvTh8XIG4FG4bIFuvNdMxi81LGfAhUgUZleVFaOLY4RIUUw=="
    )
    core = packages["node_modules/playwright-core"]
    assert core["version"] == "1.65.1"
    assert (
        core["integrity"]
        == "sha512-hqPpz7blSMPxWVdoeE1yiBSzXsKiVOd2k+kjCvmUywD2GPO2Dd9HfcWnq9NN0GHbNZDFgZ9JfBFr+X5/BLo0qw=="
    )
