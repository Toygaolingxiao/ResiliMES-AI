from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "docs" / "design" / "CONSTRAINT_SEMANTICS.md"


def test_all_33_constraint_classes_are_specified() -> None:
    text = DOC.read_text(encoding="utf-8")
    for number in range(1, 34):
        assert f"### C{number:02d} " in text


def test_semantics_contract_keeps_unknown_explicit() -> None:
    text = DOC.read_text(encoding="utf-8")
    assert "allowed`, `denied`, or" in text
    assert "Missing master data is never silently treated as allowed" in text
    assert "One feasibility API" in text


def test_public_semantics_doc_has_no_site_specific_system_names() -> None:
    text = DOC.read_text(encoding="utf-8")
    forbidden = [
        "Schedule_Viewer",
        "SiView",
        "Pathfinder",
        "NEO_RESULT",
        "CSS_Info",
        "RTSScheduleUnionAll",
        "S_SCHED_FLAG",
        "T_BAS_",
        "RTS_",
    ]
    for term in forbidden:
        assert term not in text
