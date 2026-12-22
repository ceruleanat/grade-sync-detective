# grade-sync-detective/tests/test_engine.py
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.engine import EditError, view_after  # noqa: E402

FIXABLE = {"theo": "section", "priya": "account", "marcus": "enrollment", "juno": "format"}
SYNC = {"type": "sync"}


def student(edits, student_id):
    return next(s for s in view_after(edits)["students"] if s["id"] == student_id)


def failed(found):
    return [check["id"] for check in found["checks"] if check["result"] == "fail"]


def test_starting_school_has_one_of_each_problem():
    statuses = {s["id"]: s["status"] for s in view_after([])["students"]}
    assert statuses == {
        "ava": "delivered", "sofia": "delivered", "dana": "ready", "eli": "waiting",
        "theo": "blocked", "priya": "blocked", "marcus": "blocked", "juno": "blocked",
    }


@pytest.mark.parametrize("student_id, check", FIXABLE.items())
def test_fix_then_sync_delivers_the_grade(student_id, check):
    before = student([], student_id)
    assert failed(before) == [check]
    assert before["fix"], "a blocked student is offered a fix"

    fix = {"type": "fix", "student": student_id}
    assert student([fix], student_id)["status"] == "ready", "a fix alone does not move the grade"

    after = student([fix, SYNC], student_id)
    assert after["status"] == "delivered"
    assert after["records"]["score"] == after["gradebook"]["score"]


def test_sync_without_a_fix_delivers_nothing_new_to_a_blocked_student():
    after = student([SYNC], "theo")
    assert after["status"] == "blocked"
    assert after["records"]["score"] is None


def test_checks_after_the_failed_one_are_not_reached():
    results = [check["result"] for check in student([], "priya")["checks"]]
    assert results == ["fail"] + ["skipped"] * 5


def test_a_visitor_can_break_a_working_student():
    broken = student([{"type": "set", "student": "ava", "field": "section", "value": "BIO-2"}], "ava")
    assert broken["status"] == "blocked"
    assert failed(broken) == ["section"]


def test_ungraded_work_is_waiting_and_has_no_fix():
    assert student([], "eli")["fix"] is None
    with pytest.raises(EditError):
        view_after([{"type": "fix", "student": "eli"}])
    graded = [{"type": "set", "student": "eli", "field": "score", "value": 81}, SYNC]
    assert student(graded, "eli")["records"]["score"] == 81


def test_each_run_reports_what_it_sent_and_stopped():
    runs = view_after([{"type": "fix", "student": "juno"}, SYNC])["runs"]
    assert [run["number"] for run in runs] == [2, 1], "newest run first"
    assert {line["student"] for line in runs[0]["lines"] if line["sent"]} == {"Juno Park", "Dana Whitlock"}
    assert any("not a number" in line["text"] for line in runs[1]["lines"])


@pytest.mark.parametrize("edits", [
    "sync", [1], [{}], [{"type": "erase"}], [{"type": "fix", "student": "nobody"}],
    [{"type": "fix", "student": ["ava"]}],
    [{"type": "set", "student": "ava", "field": "name", "value": "x"}],
    [{"type": "set", "student": "ava", "field": "section", "value": "GYM-9"}],
    [{"type": "set", "student": "ava", "field": "section", "value": {}}],
    [{"type": "set", "student": "ava", "field": "score", "value": 101}],
    [{"type": "set", "student": "ava", "field": "score", "value": float("nan")}],
    [{"type": "set", "student": "ava", "field": "score", "value": True}],
    [{"type": "set", "student": "ava", "field": "number", "value": "<b>"}],
])
def test_unknown_edits_are_refused(edits):
    with pytest.raises(EditError):
        view_after(edits)


def test_edits_never_change_the_starting_school():
    first = view_after([])
    view_after([{"type": "fix", "student": "theo"}, SYNC])
    assert view_after([]) == first
