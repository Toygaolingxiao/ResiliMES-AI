"""Wave 0: listed guard tests and doc headings must stay present (#121 / #119)."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from resilimes.config import ROOT

CHECKLIST = ROOT / "docs" / "design" / "GUARD_CHECKLIST.json"


def _load() -> dict:
    return json.loads(CHECKLIST.read_text(encoding="utf-8"))


def _def_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}


def test_guard_checklist_present() -> None:
    data = _load()
    assert data["tests"], "guard checklist tests must not be empty"
    assert data["doc_headings"], "guard checklist doc headings must not be empty"
    # Candidate 18 / R9: entries must not silently shrink; adding a
    # registered test requires raising the floor in the same PR.
    assert len(data["tests"]) >= 39, f"guard checklist tests shrank to {len(data['tests'])}"
    assert len(data["doc_headings"]) >= 8, (
        f"guard checklist doc headings shrank to {len(data['doc_headings'])}"
    )
    # Candidate 21: duplicate entries must not pad the floor — each
    # (file, node) pair and each id may appear only once.
    pairs = [(entry["file"], entry["node"]) for entry in data["tests"]]
    assert len(set(pairs)) == len(pairs), "duplicate guard checklist test entries"
    ids = [entry["id"] for entry in data["tests"]]
    assert len(set(ids)) == len(ids), "duplicate guard checklist ids"

    missing_tests: list[str] = []
    for entry in data["tests"]:
        path = ROOT / entry["file"]
        if not path.is_file():
            missing_tests.append(f"{entry['id']}: missing file {entry['file']}")
            continue
        names = _def_names(path)
        if entry["node"] not in names:
            missing_tests.append(
                f"{entry['id']}: {entry['node']} not in {entry['file']} "
                f"(present={sorted(n for n in names if n.startswith('test_'))[:8]}…)"
            )
    assert not missing_tests, "guard tests disappeared:\n" + "\n".join(missing_tests)

    missing_docs: list[str] = []
    for entry in data["doc_headings"]:
        path = ROOT / entry["file"]
        if not path.is_file():
            missing_docs.append(f"{entry['id']}: missing file {entry['file']}")
            continue
        text = path.read_text(encoding="utf-8")
        if entry["heading"] not in text.splitlines():
            missing_docs.append(
                f"{entry['id']}: heading {entry['heading']!r} missing from {entry['file']}"
            )
    assert not missing_docs, "guard doc headings disappeared:\n" + "\n".join(missing_docs)


def test_tokens_review_matches_generator() -> None:
    from resilimes.design.tokens import REVIEW_PATH, review_markdown

    assert REVIEW_PATH.is_file(), "run python scripts/regen_tokens_review.py"
    text = REVIEW_PATH.read_text(encoding="utf-8")
    expected = review_markdown()
    assert text.startswith(expected), "TOKENS_REVIEW.md drifted from tokens.json"


def test_tokens_css_matches_generator() -> None:
    from resilimes.design.tokens import CSS_PATH, css_text

    assert CSS_PATH.is_file(), "run python scripts/regen_tokens_css.py"
    text = CSS_PATH.read_text(encoding="utf-8")
    assert text == css_text(), "tokens.css drifted from tokens.json"


def test_tokens_js_matches_generator() -> None:
    from resilimes.design.tokens import JS_PATH, js_text

    assert JS_PATH.is_file(), "run python scripts/regen_tokens_js.py"
    text = JS_PATH.read_text(encoding="utf-8")
    assert text == js_text(), "tokens.js drifted from tokens.json"


def test_screenshot_matrix_covers_wave0_scope() -> None:
    matrix = json.loads(
        (ROOT / "tools" / "screenshot-baseline" / "matrix.json").read_text(encoding="utf-8")
    )
    langs = set(matrix["langs"])
    themes = set(matrix["themes"])
    widths = set(matrix["widths_px"])
    assert langs == {"en", "zh", "ja"}
    assert themes == {"light", "dark"}
    assert 1023 in widths
    assert len(widths) == 2
    pages = {p["id"] for p in matrix["pages"]}
    for required in ("console", "report", "import", "timeline"):
        assert required in pages, f"screenshot matrix missing page {required}"
    assert any(p.get("pseudo_l10n") for p in matrix["pages"]), (
        "matrix must include one pseudo-localization page"
    )
    # expected shot count: pages x langs x themes x widths (+ pseudo extras)
    base_pages = [p for p in matrix["pages"] if not p.get("pseudo_l10n")]
    expected = len(base_pages) * len(langs) * len(themes) * len(widths)
    # plus pseudo-l10n variants declared by the matrix
    pseudo = [p for p in matrix["pages"] if p.get("pseudo_l10n")]
    expected += (
        len(pseudo)
        * len(matrix.get("pseudo_langs", ["en"]))
        * len(matrix.get("pseudo_themes", ["light"]))
        * len(matrix.get("pseudo_widths", [max(widths)]))
    )
    assert matrix["expected_shot_count"] == expected

    # Ready must prove the page painted its data, never a bare shell
    # (F7): every page declares a ready predicate, its selector
    # literally occurs in that page's HTML or JS shell source, it is
    # not a statically-filled element, and the element starts empty
    # (or childless) and is only filled by the page's JS.
    static = ROOT / "resilimes" / "demo" / "static"
    page_sources = {
        "console": [
            static / "index.html",
            static / "workshop" / "console" / "console.js",
        ],
        "report": [static / "product" / "report" / "report.html"],
        "import": [static / "product" / "import" / "import.html"],
        "timeline": [static / "product" / "timeline" / "timeline.js"],
    }
    # Statically-filled elements that must never be a ready signal:
    # #title already carries text, .tl-bars exists in the shell.
    banned_selectors = {"#title", ".tl-bars", "h1", ".shell", "html", "body"}
    # The only selectors a ready predicate may name, and the exact
    # empty shape each must have in the static source. The shape is
    # bound to the *declared* selector: swapping in a statically
    # filled element (e.g. report `.back`, timeline `.tl-spacer`,
    # console `.langs`) must fail even though that element occurs in
    # the source. A comment mentioning the id does not match.
    ready_pins = {
        "console": {
            "#version": [r'<button[^>]*id="version"[^>]*>\s*</button>'],
        },
        "report": {
            "#seed-label": [r'<span id="seed-label">\s*</span>'],
        },
        "import": {
            "#file-label": [r'<span id="file-label">\s*</span>'],
        },
        "timeline": {
            ".tl-labels": [r'<div class="tl-labels">\s*</div>'],
        },
    }
    # The timeline empty state is a second branch of the same kind,
    # not a second selector: it must also start empty.
    timeline_empty_shape = r'<p class="tl-empty" hidden>\s*</p>'
    for page in matrix["pages"]:
        assert "ready_selector" not in page, f"{page['id']}: stale ready_selector"
        ready = page.get("ready") or {}
        assert ready.get("kind") in ("text", "children", "console", "timeline"), page["id"]
        selector = ready.get("selector") or ""
        assert selector and selector not in banned_selectors, page["id"]
        base_id = page["id"].removesuffix("-pseudo")
        pins = ready_pins[base_id]
        assert selector in pins, (
            f"{page['id']}: ready selector {selector!r} is not a pinned "
            f"empty-start element (allowed: {sorted(pins)})"
        )
        needle = selector.lstrip("#.")
        sources = page_sources[base_id]
        assert any(needle in source.read_text(encoding="utf-8") for source in sources), (
            f"{page['id']}: ready selector {selector!r} not in page source"
        )
        combined = "\n".join(source.read_text(encoding="utf-8") for source in sources)
        for shape in pins[selector]:
            assert re.search(shape, combined), (
                f"{page['id']}: ready element must start empty, no match for {shape!r}"
            )
        if ready.get("kind") == "timeline":
            assert re.search(timeline_empty_shape, combined), (
                f"{page['id']}: timeline empty state must start empty, "
                f"no match for {timeline_empty_shape!r}"
            )
    assert re.fullmatch(r"[0-9]+", str(matrix["expected_shot_count"]))
