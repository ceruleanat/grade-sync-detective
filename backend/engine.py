# grade-sync-detective/backend/engine.py
"""Follows each grade from the gradebook to the student records and finds where it stops.

Nothing is stored: a visitor's whole session is a list of edits, replayed on a fresh school each time.
"""
import re

from backend import school

LETTERS = ((93, "A"), (90, "A-"), (87, "B+"), (83, "B"), (80, "B-"), (77, "C+"), (73, "C"),
           (70, "C-"), (67, "D+"), (63, "D"), (60, "D-"))
CHOICES = {"section": school.SECTIONS, "state": school.STATES, "format": school.FORMATS}
CHECK_NAMES = (
    ("account", "Student number matches"),
    ("enrollment", "Enrollment is active"),
    ("section", "Section matches"),
    ("graded", "There is a grade to send"),
    ("format", "Grade is in the right format"),
    ("delivered", "Grade reached student records"),
)
NOT_UNDERSTOOD = "The demo didn't understand that change."


class EditError(ValueError):
    """An edit the demo does not understand; the message is written for the visitor."""


def letter_grade(score):
    return next((name for floor, name in LETTERS if score >= floor), "F")


def shown_grade(gradebook):
    """The grade as the gradebook would write it into the sync file."""
    if gradebook["score"] is None:
        return None
    return letter_grade(gradebook["score"]) if gradebook["format"] == "letter" else gradebook["score"]


def _problem(student):
    """The first thing stopping the grade as (check id, what is wrong, fix or None), or None when it can go."""
    records, book = student["records"], student["gradebook"]
    if book["number"] != records["number"]:
        return ("account", f"The gradebook has student number {book['number'] or 'blank'}, but student records "
                f"has {records['number']}. The sync can't tell they're the same person.",
                {"label": f"Correct the number to {records['number']}", "set": {"number": records["number"]}})
    if book["state"] != "active":
        return ("enrollment", "The gradebook lists this enrollment as inactive, so the sync skips it.",
                {"label": "Reactivate the enrollment", "set": {"state": "active"}})
    if book["section"] != records["section"]:
        return ("section", f"The gradebook has them in {book['section']}, but student records has them in "
                f"{records['section']}. The grade is sent to a class they aren't in.",
                {"label": f"Move them to {records['section']}", "set": {"section": records["section"]}})
    if book["score"] is None:
        return ("graded", "Nothing has been graded yet. This isn't a sync problem: the teacher needs to "
                "enter a grade first.", None)
    if book["format"] != "number":
        return ("format", f"The grade was sent as \"{shown_grade(book)}\", which is not a number. Student records "
                "only accepts numbers, so it rejected the row.",
                {"label": "Send the grade as a number", "set": {"format": "number"}})
    return None


def _passed_text(check, student):
    records, book = student["records"], student["gradebook"]
    return {
        "account": f"Both systems have {records['number']}.",
        "enrollment": f"Active in {school.COURSE}.",
        "section": f"Both systems have {records['section']}.",
        "graded": f"The gradebook has {book['score']}.",
        "format": "Sent as a number.",
        "delivered": f"Student records shows {records['score']}.",
    }[check]


def _diagnose(student):
    problem = _problem(student)
    records, book = student["records"], student["gradebook"]
    delivered = not problem and records["score"] == book["score"]
    stopped_at = problem[0] if problem else None if delivered else "delivered"
    checks, stopped = [], False
    for check, name in CHECK_NAMES:
        if stopped:
            result, text = "skipped", "Not reached yet."
        elif check != stopped_at:
            result, text = "pass", _passed_text(check, student)
        elif problem:
            result, text = ("fail" if problem[2] else "wait"), problem[1]
        elif records["score"] is None:
            result, text = "wait", "Everything is ready. The grade goes over on the next sync."
        else:
            result = "wait"
            text = f"Student records still shows {records['score']}. The new grade goes over on the next sync."
        stopped = stopped or check == stopped_at
        checks.append({"id": check, "name": name, "result": result, "text": text})
    if problem:
        status = "blocked" if problem[2] else "waiting"
    else:
        status = "delivered" if delivered else "ready"
    fix = problem[2]["label"] if problem and problem[2] else None
    return {"checks": checks, "status": status, "fix": fix}


def _run_sync(students, runs):
    lines = []
    for student in students.values():
        problem = _problem(student)
        score = student["gradebook"]["score"]
        if problem:
            lines.append({"student": student["name"], "sent": False, "text": problem[1]})
        elif student["records"]["score"] != score:
            student["records"]["score"] = score
            lines.append({"student": student["name"], "sent": True, "text": f"Grade {score} delivered."})
    runs.insert(0, {"number": len(runs) + 1, "lines": lines})


def _checked_value(field, value):
    if field in CHOICES:
        if not isinstance(value, str) or value not in CHOICES[field]:
            raise EditError(f"Pick one of: {', '.join(CHOICES[field])}.")
        return value
    if field == "number":
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{0,8}", value):
            raise EditError("A student number is up to 8 digits.")
        return value
    if field == "score":
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
            raise EditError("A grade is a number from 0 to 100.")
        return round(value, 1)
    raise EditError("That can't be changed in this demo.")


def _apply(edit, students, runs):
    if not isinstance(edit, dict):
        raise EditError(NOT_UNDERSTOOD)
    if edit.get("type") == "sync":
        _run_sync(students, runs)
        return
    student_id = edit.get("student")
    if edit.get("type") not in ("fix", "set") or not isinstance(student_id, str) or student_id not in students:
        raise EditError(NOT_UNDERSTOOD)
    student = students[student_id]
    if edit["type"] == "set":
        field = edit.get("field")
        if not isinstance(field, str):
            raise EditError(NOT_UNDERSTOOD)
        student["gradebook"][field] = _checked_value(field, edit.get("value"))
        return
    problem = _problem(student)
    if not problem or not problem[2]:
        raise EditError("There's nothing to fix for this student right now.")
    student["gradebook"].update(problem[2]["set"])


def view_after(edits):
    """Everything the page draws, after replaying `edits` on a fresh school."""
    if not isinstance(edits, list):
        raise EditError(NOT_UNDERSTOOD)
    students, runs = school.new_students(), []
    _run_sync(students, runs)
    for student_id, score in school.LATE_GRADES.items():
        students[student_id]["gradebook"]["score"] = score
    for edit in edits:
        _apply(edit, students, runs)
    shown = []
    for student in students.values():
        gradebook = {**student["gradebook"], "shown": shown_grade(student["gradebook"])}
        shown.append({**student, "gradebook": gradebook, **_diagnose(student)})
    return {"course": school.COURSE, "students": shown, "runs": runs,
            "choices": {field: list(values) for field, values in CHOICES.items()}}
