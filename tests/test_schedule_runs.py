"""Quality and checks pages keep a reschedule without the demo console."""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from resilimes import schedule_store
from resilimes.api.app import RecoverBody, create_app
from resilimes.config import HORIZON, ROOT, Settings
from resilimes.schedule_store import (
    list_schedule_runs,
    read_schedule_run,
    record_schedule_run,
)

_UUID_HEX = re.compile(r"^[0-9a-f]{32}$")


def _client(tmp_path: Path, monkeypatch) -> TestClient:
    monkeypatch.setenv("RESILIMES_SCHEDULE_RUN_DIR", str(tmp_path))
    return TestClient(
        create_app(Settings(mode="mock", fab="sample", horizon=HORIZON, scout_signing_secret="x"))
    )


def test_a_page_can_record_and_reload_a_reschedule(monkeypatch, tmp_path: Path) -> None:
    client = _client(tmp_path, monkeypatch)
    assert client.get("/api/schedule-runs/latest").status_code == 404
    before = client.get("/api/scenarios").json()["overview"]["kpis"]
    created = client.post("/api/schedule-runs", json={"scenario": "litho_down"})
    assert created.status_code == 200
    body = created.json()
    assert body["scenario"] == "litho_down"
    assert body["report"]["verdict"]["verdict"] == "accept"
    assert body["report"]["kpis"]
    assert client.get("/api/scenarios").json()["overview"]["kpis"] == before
    assert client.get("/api/schedule-runs").json()["runs"][0]["id"] == body["id"]
    loaded = client.get(f"/api/schedule-runs/{body['id']}")
    assert loaded.status_code == 200
    assert loaded.json()["report"]["verdict"]["verdict"] == "accept"
    assert client.get("/api/schedule-runs/latest").json()["id"] == body["id"]
    # The plain ``..`` form never reaches the guard: httpx normalises it
    # away before the request is sent, so the encoded form is the assertion
    # that actually exercises ``_safe``.
    assert client.get("/api/schedule-runs/%2e%2e%5csecrets").status_code == 404
    assert client.post("/api/schedule-runs", json={"scenario": "nope"}).status_code == 404
    quality = client.get("/quality").text
    verify = client.get("/verify").text
    assert 'id="run-bar"' in quality and 'id="run-bar"' in verify
    assert "mountScheduleRuns(paintAnalyze)" in quality
    assert "mountScheduleRuns(paintVerify)" in verify
    source = (ROOT / "resilimes" / "smt" / "simulate.py").read_text(encoding="utf-8")
    assert "schedule_store" not in source


class _FrozenClock:
    """datetime stand-in whose ``now`` never advances."""

    _FROZEN = datetime(2026, 12, 5, 12, 0, 0, 123456, tzinfo=UTC)

    @classmethod
    def now(cls, tz=None):
        return cls._FROZEN


def _seed_owned(tmp_path: Path, stem: str, *, stored_id: str | None = None) -> Path:
    record = {
        "id": stored_id if stored_id is not None else stem,
        "at": "",
        "actor": "",
        "scenario": "",
    }
    path = tmp_path / f"{stem}.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def test_two_runs_under_a_frozen_clock_get_distinct_ids(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(schedule_store, "datetime", _FrozenClock)
    first = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    second = record_schedule_run(tmp_path, {"n": 2}, actor="a", scenario="s")
    assert _UUID_HEX.match(first["id"])
    assert _UUID_HEX.match(second["id"])
    assert first["id"] != second["id"]
    assert first["seq"] == 1
    assert second["seq"] == 2
    assert (tmp_path / f"{first['id']}.json").is_file()
    assert (tmp_path / f"{second['id']}.json").is_file()
    assert read_schedule_run(tmp_path, first["id"])["report"] == {"n": 1}
    assert read_schedule_run(tmp_path, second["id"])["report"] == {"n": 2}
    # Pin the order with explicit mtimes: the list order must not depend
    # on filesystem timestamp granularity. (The order is pinned by seq
    # as well; the mtimes only break ties within one sequence.)
    os.utime(tmp_path / f"{first['id']}.json", ns=(1_000_000_000, 1_000_000_000))
    os.utime(tmp_path / f"{second['id']}.json", ns=(2_000_000_000, 2_000_000_000))
    assert [run["id"] for run in list_schedule_runs(tmp_path)] == [
        second["id"],
        first["id"],
    ]


def test_record_leaves_no_temporary_file_behind(tmp_path: Path) -> None:
    record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == [f"{list_schedule_runs(tmp_path)[0]['id']}.json"]


def test_retention_keeps_only_the_newest_runs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(schedule_store, "MAX_RUNS", 3)
    ids = [record_schedule_run(tmp_path, {"n": n}, actor="a", scenario="s")["id"] for n in range(5)]
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        f"{run_id}.json" for run_id in ids[2:]
    )
    assert [run["id"] for run in list_schedule_runs(tmp_path)] == [
        ids[4],
        ids[3],
        ids[2],
    ]


def test_retention_enforces_the_total_byte_cap(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(schedule_store, "MAX_TOTAL_BYTES", 400)
    first = record_schedule_run(tmp_path, {"pad": "x" * 100}, actor="a", scenario="s")
    second = record_schedule_run(tmp_path, {"pad": "y" * 100}, actor="a", scenario="s")
    assert [run["id"] for run in list_schedule_runs(tmp_path)] == [second["id"]]
    assert not (tmp_path / f"{first['id']}.json").exists()


def test_retention_never_deletes_a_foreign_file(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(schedule_store, "MAX_RUNS", 1)
    foreign = tmp_path / "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.json"
    foreign.write_text(json.dumps({"id": "spoofed", "report": {}}), encoding="utf-8")
    record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert foreign.is_file()
    assert json.loads(foreign.read_text(encoding="utf-8"))["id"] == "spoofed"


def test_list_and_read_ignore_a_record_whose_id_disagrees_with_its_name(
    tmp_path: Path,
) -> None:
    real = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    _seed_owned(tmp_path, "20261205T000000000000Z", stored_id="spoofed-id")
    assert [run["id"] for run in list_schedule_runs(tmp_path)] == [real["id"]]
    assert read_schedule_run(tmp_path, "spoofed-id") is None
    assert read_schedule_run(tmp_path, "20261205T000000000000Z") is None


def test_latest_ignores_a_spoofed_only_folder(monkeypatch, tmp_path: Path) -> None:
    _seed_owned(tmp_path, "20261205T000000000000Z", stored_id="spoofed-id")
    client = _client(tmp_path, monkeypatch)
    assert client.get("/api/schedule-runs").json() == {"runs": []}
    assert client.get("/api/schedule-runs/latest").status_code == 404


def test_list_and_read_skip_symbolic_links(tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    outside = elsewhere / "outside.json"
    outside.write_text(
        json.dumps({"id": "outside", "at": "", "actor": "", "scenario": "", "report": {}}),
        encoding="utf-8",
    )
    link = tmp_path / "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb.json"
    link.symlink_to(outside)
    assert list_schedule_runs(tmp_path) == []
    assert read_schedule_run(tmp_path, "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb") is None


def test_relative_run_dir_resolves_against_the_repo_root_not_the_cwd(
    monkeypatch, tmp_path: Path
) -> None:
    from resilimes.schedule_store import schedule_run_dir

    monkeypatch.setenv("RESILIMES_SCHEDULE_RUN_DIR", "rel-runs")
    monkeypatch.chdir(tmp_path)
    first = schedule_run_dir()
    monkeypatch.chdir(tmp_path / "..")
    assert schedule_run_dir() == first == ROOT / "rel-runs"


def test_actor_id_length_is_capped(monkeypatch, tmp_path: Path) -> None:
    from resilimes.api.intents import IntentBody

    with pytest.raises(ValidationError, match="actor_id"):
        RecoverBody(scenario="litho_down", actor_id="A" * 65)
    assert RecoverBody(scenario="litho_down", actor_id="A" * 64).actor_id == "A" * 64
    with pytest.raises(ValidationError, match="actor_id"):
        IntentBody(incident="x", actor_id="A" * 65)
    client = _client(tmp_path, monkeypatch)
    accepted = client.post(
        "/api/schedule-runs",
        json={"scenario": "litho_down", "actor_id": "A" * 64},
    )
    assert accepted.status_code == 200
    assert accepted.json()["actor"] == "A" * 64
    rejected = client.post(
        "/api/schedule-runs", json={"scenario": "litho_down", "actor_id": "A" * 100000}
    )
    assert rejected.status_code == 422
    assert len(list(tmp_path.iterdir())) == 1


def test_record_reports_the_ids_pruning_deleted(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(schedule_store, "MAX_RUNS", 1)
    first = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert first["pruned"] == []
    assert "pruned" not in json.loads(
        (tmp_path / f"{first['id']}.json").read_text(encoding="utf-8")
    )
    second = record_schedule_run(tmp_path, {"n": 2}, actor="a", scenario="s")
    assert second["pruned"] == [first["id"]]
    assert not (tmp_path / f"{first['id']}.json").exists()


def test_legacy_timestamp_file_with_matching_id_stays_readable(tmp_path: Path) -> None:
    stem = "20261205T120000123456Z"
    _seed_owned(tmp_path, stem)
    assert [run["id"] for run in list_schedule_runs(tmp_path)] == [stem]
    assert read_schedule_run(tmp_path, stem)["id"] == stem


def test_files_that_are_not_runs_are_invisible(tmp_path: Path) -> None:
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps({"id": "notes", "report": {}}), encoding="utf-8")
    no_id = tmp_path / "cccccccccccccccccccccccccccccccc.json"
    no_id.write_text(json.dumps({"report": {}}), encoding="utf-8")
    non_string = tmp_path / "dddddddddddddddddddddddddddddddd.json"
    non_string.write_text(json.dumps({"id": 7, "report": {}}), encoding="utf-8")
    assert list_schedule_runs(tmp_path) == []
    assert read_schedule_run(tmp_path, "notes") is None
    assert read_schedule_run(tmp_path, "cccccccccccccccccccccccccccccccc") is None
    assert read_schedule_run(tmp_path, "dddddddddddddddddddddddddddddddd") is None


def test_non_utf8_file_breaks_nothing(tmp_path: Path, monkeypatch) -> None:
    broken = tmp_path / "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee.json"
    broken.write_bytes(b"\xff\xfe\x00not json at all")
    real = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert [run["id"] for run in list_schedule_runs(tmp_path)] == [real["id"]]
    assert read_schedule_run(tmp_path, "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee") is None
    assert broken.is_file()
    client = _client(tmp_path, monkeypatch)
    created = client.post("/api/schedule-runs", json={"scenario": "litho_down"})
    assert created.status_code == 200
    assert created.json()["pruned"] == []
    assert broken.is_file()


def test_latest_returns_the_real_run_when_a_spoofed_file_is_present(
    monkeypatch, tmp_path: Path
) -> None:
    _seed_owned(tmp_path, "20261205T000000000000Z", stored_id="spoofed-id")
    client = _client(tmp_path, monkeypatch)
    created = client.post("/api/schedule-runs", json={"scenario": "litho_down"})
    assert created.status_code == 200
    assert client.get("/api/schedule-runs").json()["runs"][0]["id"] == created.json()["id"]
    assert client.get("/api/schedule-runs/latest").json()["id"] == created.json()["id"]
    assert client.get("/api/schedule-runs/spoofed-id").status_code == 404


def test_post_rejects_unavailable_storage_before_running_recover(
    monkeypatch, tmp_path: Path
) -> None:
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("RESILIMES_SCHEDULE_RUN_DIR", str(blocker))
    client = TestClient(
        create_app(Settings(mode="mock", fab="sample", horizon=HORIZON, scout_signing_secret="x"))
    )
    assert client.post("/api/schedule-runs", json={"scenario": "litho_down"}).status_code == 503
    assert client.get("/api/schedule-runs").json() == {"runs": []}


def test_safe_rejects_traversal_ids(tmp_path: Path) -> None:
    from resilimes.schedule_store import _safe

    assert _safe("../secrets") is None
    assert _safe("..\\secrets") is None
    assert _safe("") is None
    assert _safe(".hidden") is None
    assert _safe("abc") is not None
    assert read_schedule_run(tmp_path, "../secrets") is None
    assert read_schedule_run(tmp_path, "..\\secrets") is None


def test_failed_replace_leaves_no_target_and_no_temp_file(tmp_path: Path, monkeypatch) -> None:
    from unittest.mock import patch

    with (
        patch("os.replace", side_effect=OSError("boom")),
        pytest.raises(OSError, match="boom"),
    ):
        record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert list(tmp_path.iterdir()) == []


def test_deeply_nested_file_breaks_nothing(tmp_path: Path) -> None:
    nested = tmp_path / ("e" * 32 + ".json")
    nested.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
    assert list_schedule_runs(tmp_path) == []
    assert read_schedule_run(tmp_path, "e" * 32) is None
    real = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert [run["id"] for run in list_schedule_runs(tmp_path)] == [real["id"]]
    assert nested.is_file()


def test_fifo_file_does_not_hang_reads(tmp_path: Path) -> None:
    os.mkfifo(tmp_path / ("f" * 32 + ".json"))
    code = (
        "import json, sys; from pathlib import Path; "
        "from resilimes.schedule_store import list_schedule_runs, read_schedule_run; "
        "folder = Path(sys.argv[1]); "
        "print(json.dumps({'list': list_schedule_runs(folder), "
        "'read': read_schedule_run(folder, 'f' * 32)}))"
    )
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    completed = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=15,
        env=env,
        cwd=str(ROOT),
    )
    assert completed.returncode == 0
    assert json.loads(completed.stdout) == {"list": [], "read": None}


def test_incident_length_is_capped(monkeypatch, tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="incident"):
        RecoverBody(incident="A" * 4001)
    assert RecoverBody(incident="A" * 4000).incident == "A" * 4000
    client = _client(tmp_path, monkeypatch)
    rejected = client.post("/api/schedule-runs", json={"incident": "A" * 200000})
    assert rejected.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_unknown_scenario_detail_does_not_echo_the_whole_input(monkeypatch, tmp_path: Path) -> None:
    client = _client(tmp_path, monkeypatch)
    resp = client.post("/api/schedule-runs", json={"scenario": "S" * 100000})
    assert resp.status_code == 404
    assert len(resp.json()["detail"]) <= 302


def test_latest_follows_sequence_not_modification_time(tmp_path: Path) -> None:
    first = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    second = record_schedule_run(tmp_path, {"n": 2}, actor="a", scenario="s")
    assert first["seq"] == 1
    assert second["seq"] == 2
    # Backdate the newer file: with sequences, "latest" is the largest
    # seq, not the largest mtime. A tampered or restored mtime no
    # longer misdirects it -- this is the M-R2 fix.
    os.utime(tmp_path / f"{second['id']}.json", ns=(0, 0))
    runs = list_schedule_runs(tmp_path)
    assert [run["id"] for run in runs] == [second["id"], first["id"]]
    assert [run["seq"] for run in runs] == [2, 1]
    assert read_schedule_run(tmp_path, second["id"])["seq"] == 2


def test_legacy_files_without_a_sequence_still_sort_by_modification_time(
    tmp_path: Path,
) -> None:
    _seed_owned(tmp_path, "20261205T120000123456Z")
    _seed_owned(tmp_path, "20261205T120001123456Z")
    first = tmp_path / "20261205T120000123456Z.json"
    second = tmp_path / "20261205T120001123456Z.json"
    os.utime(first, ns=(2_000_000_000, 2_000_000_000))
    os.utime(second, ns=(1_000_000_000, 1_000_000_000))
    runs = list_schedule_runs(tmp_path)
    assert [run["id"] for run in runs] == [
        "20261205T120000123456Z",
        "20261205T120001123456Z",
    ]
    assert [run["seq"] for run in runs] == [None, None]
    # A sequenced run sorts above every legacy file whatever its mtime.
    new = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert new["seq"] == 1
    os.utime(tmp_path / f"{new['id']}.json", ns=(0, 0))
    assert list_schedule_runs(tmp_path)[0]["id"] == new["id"]


def test_sequence_continues_after_pruning(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(schedule_store, "MAX_RUNS", 2)
    ids = [record_schedule_run(tmp_path, {"n": n}, actor="a", scenario="s") for n in range(3)]
    assert [run["seq"] for run in list_schedule_runs(tmp_path)] == [3, 2]
    fourth = record_schedule_run(tmp_path, {"n": 3}, actor="a", scenario="s")
    assert fourth["seq"] == 4
    assert fourth["pruned"] == [ids[1]["id"]]
    assert [run["seq"] for run in list_schedule_runs(tmp_path)] == [4, 3]


def test_invalid_sequence_values_are_treated_as_unsequenced(tmp_path: Path) -> None:
    for stem, seq in [
        ("a" * 32, "5"),
        ("b" * 32, 0),
        ("c" * 32, -1),
        ("d" * 32, True),
        ("e" * 32, 1.5),
    ]:
        path = tmp_path / f"{stem}.json"
        path.write_text(
            json.dumps({"id": stem, "at": "", "actor": "", "scenario": "", "seq": seq}),
            encoding="utf-8",
        )
    new = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert new["seq"] == 1
    runs = list_schedule_runs(tmp_path)
    assert runs[0]["id"] == new["id"]
    assert runs[0]["seq"] == 1
    assert [run["seq"] for run in runs[1:]] == [None] * 5


def test_retention_prunes_the_lowest_sequence_first(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(schedule_store, "MAX_RUNS", 3)
    ids = [record_schedule_run(tmp_path, {"n": n}, actor="a", scenario="s")["id"] for n in range(5)]
    # Backdate the newest files: pruning must follow seq, not mtime.
    os.utime(tmp_path / f"{ids[4]}.json", ns=(0, 0))
    os.utime(tmp_path / f"{ids[3]}.json", ns=(0, 0))
    sixth = record_schedule_run(tmp_path, {"n": 5}, actor="a", scenario="s")
    assert sixth["seq"] == 6
    assert sixth["pruned"] == [ids[2]]
    assert [run["id"] for run in list_schedule_runs(tmp_path)] == [
        sixth["id"],
        ids[4],
        ids[3],
    ]


def test_sequence_lock_is_held_during_assignment(tmp_path: Path) -> None:
    fcntl = pytest.importorskip("fcntl")
    from resilimes.schedule_store import _sequence_lock

    folder = tmp_path
    lock_path = folder.with_name(folder.name + ".lock")
    with _sequence_lock(folder):
        assert lock_path.is_file()
        with open(lock_path, "a+b") as probe, pytest.raises(BlockingIOError):
            fcntl.flock(probe.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    # After release the lock can be taken again.
    with open(lock_path, "a+b") as probe:
        fcntl.flock(probe.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(probe.fileno(), fcntl.LOCK_UN)
    # The lock file is a sibling of the run folder, never inside it.
    assert lock_path.parent == tmp_path.parent
    assert lock_path.name == tmp_path.name + ".lock"
    assert sorted(p.name for p in tmp_path.iterdir()) == []


def _write_runs_in_process(args: tuple[str, int]) -> list[int]:
    folder, count = args
    return [
        record_schedule_run(Path(folder), {"n": i}, actor="a", scenario="s")["seq"]
        for i in range(count)
    ]


def test_concurrent_processes_get_distinct_sequence_numbers(tmp_path: Path) -> None:
    from concurrent.futures import ProcessPoolExecutor

    workers, per_worker = 4, 5
    with ProcessPoolExecutor(max_workers=workers) as pool:
        batches = list(pool.map(_write_runs_in_process, [(str(tmp_path), per_worker)] * workers))
    seqs = [seq for batch in batches for seq in batch]
    assert sorted(seqs) == list(range(1, workers * per_worker + 1))
    assert [run["seq"] for run in list_schedule_runs(tmp_path)] == list(
        range(workers * per_worker, 0, -1)
    )


def test_a_poison_integer_file_does_not_break_list_or_record(tmp_path: Path) -> None:
    first = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert first["seq"] == 1
    # A foreign file carrying an integer past CPython's 4300-digit
    # conversion limit: json.loads raises bare ValueError, not
    # JSONDecodeError. Written by hand -- json.dumps refuses it too.
    (tmp_path / "notes.json").write_text('{"note": ' + "9" * 5000 + "}", encoding="utf-8")
    runs = list_schedule_runs(tmp_path)
    assert [run["id"] for run in runs] == [first["id"]]
    second = record_schedule_run(tmp_path, {"n": 2}, actor="a", scenario="s")
    assert second["seq"] == 2
    assert [run["seq"] for run in list_schedule_runs(tmp_path)] == [2, 1]
    # A run-shaped poison file is invisible, not a 500 either: it
    # fails the same _load and is skipped like any unreadable file.
    stem = "c" * 32
    (tmp_path / f"{stem}.json").write_text(
        '{"id": "'
        + stem
        + '", "at": "", "actor": "", "scenario": "", "report": {"x": '
        + "9" * 5000
        + "}}",
        encoding="utf-8",
    )
    assert [run["id"] for run in list_schedule_runs(tmp_path)] == [second["id"], first["id"]]
    third = record_schedule_run(tmp_path, {"n": 3}, actor="a", scenario="s")
    assert third["seq"] == 3


def test_lock_fallback_is_logged_when_the_lock_file_cannot_be_created(
    tmp_path: Path, caplog
) -> None:
    # A directory in place of the lock file makes open() raise
    # IsADirectoryError: the write falls back to an unlocked scan
    # and logs one warning instead of failing the run.
    (tmp_path.with_name(tmp_path.name + ".lock")).mkdir()
    with caplog.at_level(logging.WARNING, logger="resilimes.schedule_store"):
        record = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert record["seq"] == 1
    assert "cannot create lock file" in caplog.text


def test_lock_fallback_is_logged_when_locking_fails(tmp_path: Path, monkeypatch, caplog) -> None:
    import fcntl

    def _boom(fd, op):
        raise OSError("flock unavailable")

    monkeypatch.setattr(fcntl, "flock", _boom)
    with caplog.at_level(logging.WARNING, logger="resilimes.schedule_store"):
        record = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert record["seq"] == 1
    assert "cannot lock" in caplog.text


def test_an_absurd_magnitude_sequence_is_treated_as_unsequenced(tmp_path: Path) -> None:
    # 10**4300 - 1 parses (4300 digits of 9, at CPython's limit) but
    # its successor has 4301 digits and fails in json.dumps: without
    # the magnitude cap one such file would block every later write.
    stem = "a" * 32
    (tmp_path / f"{stem}.json").write_text(
        '{"id": "' + stem + '", "at": "", "actor": "", "scenario": "", "seq": ' + "9" * 4300 + "}",
        encoding="utf-8",
    )
    new = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert new["seq"] == 1
    runs = list_schedule_runs(tmp_path)
    assert runs[0]["id"] == new["id"]
    assert [run["seq"] for run in runs[1:]] == [None]


def test_a_large_integer_sequence_is_accepted(tmp_path: Path) -> None:
    # A well-formed integer seq within the 63-bit cap is accepted even
    # when it comes from a foreign file: it occupies latest until
    # pruned, and later writes continue from above it.
    stem = "b" * 32
    (tmp_path / f"{stem}.json").write_text(
        json.dumps({"id": stem, "at": "", "actor": "", "scenario": "", "seq": 10**9}),
        encoding="utf-8",
    )
    new = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert new["seq"] == 10**9 + 1
    assert list_schedule_runs(tmp_path)[0]["id"] == new["id"]


def test_pruning_deletes_a_foreign_file_that_looks_exactly_like_a_run(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(schedule_store, "MAX_RUNS", 1)
    mimic = tmp_path / ("f" * 32 + ".json")
    mimic.write_text(
        json.dumps({"id": "f" * 32, "at": "", "actor": "", "scenario": "", "report": {}}),
        encoding="utf-8",
    )
    record = record_schedule_run(tmp_path, {"n": 1}, actor="a", scenario="s")
    assert not mimic.exists()
    assert record["pruned"] == ["f" * 32]
