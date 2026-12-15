"""#217 docs fast path must not be bypassable by rename or by
markdown files that are not documentation (agent instructions,
generated study artifacts, KPI-claim documents, the build readme).
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from resilimes.config import ROOT

CI = ROOT / ".github" / "workflows" / "ci.yml"

# Mirror of the exclusion pattern in ci.yml; the test below asserts
# the workflow still carries exactly this pattern.
EXCLUDED = r"^(\.agents/|\.cursor/|study_|README\.md$|docs/HARD_QTIME\.md$)"


def _docs_only(files: list[str]) -> bool:
    return (
        bool(files)
        and all(f.endswith(".md") for f in files)
        and not any(re.search(EXCLUDED, f) for f in files)
    )


def test_ci_diff_disables_rename_detection() -> None:
    text = CI.read_text(encoding="utf-8")
    assert "git diff --no-renames --name-only" in text
    assert EXCLUDED in text


def test_rename_of_code_to_markdown_is_not_docs_only(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (repo / "code.py").write_text("x = 1\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD").strip()
    git("mv", "code.py", "notes.md")
    git("commit", "-qm", "rename")
    files = git("diff", "--no-renames", "--name-only", base, "HEAD").split()
    assert sorted(files) == ["code.py", "notes.md"]
    assert not _docs_only(files)


def test_non_documentation_markdown_is_not_docs_only() -> None:
    for path in [
        ".agents/skills/x/SKILL.md",
        ".cursor/skills/x/SKILL.md",
        "study_zero_call/report.md",
        "README.md",
        "docs/HARD_QTIME.md",
    ]:
        assert not _docs_only([path]), path
    assert _docs_only(["docs/design/GUARD.md", "docs/notes.md"])
    assert not _docs_only([])
    assert not _docs_only(["docs/notes.md", "resilimes/core.py"])
