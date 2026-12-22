# grade-sync-detective/backend/school.py
"""The made-up school every visitor starts from. No real people, schools or ids."""

COURSE = "Biology"
SECTIONS = ("BIO-1", "BIO-2")
STATES = ("active", "inactive")
FORMATS = ("number", "letter")

# Sofia was enrolled by hand and still syncs, so "added by hand" is a clue that leads nowhere.
_STUDENTS = (
    {"id": "ava", "name": "Ava Moreno", "number": "20417", "section": "BIO-1", "score": 94},
    {"id": "theo", "name": "Theo Lindqvist", "number": "20433", "section": "BIO-1", "score": 88,
     "gradebook": {"section": "BIO-2"}},
    {"id": "priya", "name": "Priya Raman", "number": "20481", "section": "BIO-2", "score": 91,
     "gradebook": {"number": "20418"}},
    {"id": "marcus", "name": "Marcus Bell", "number": "20456", "section": "BIO-2", "score": 76,
     "gradebook": {"state": "inactive"}},
    {"id": "juno", "name": "Juno Park", "number": "20462", "section": "BIO-1", "score": 90,
     "gradebook": {"format": "letter"}},
    {"id": "eli", "name": "Eli Novak", "number": "20475", "section": "BIO-2", "score": None},
    {"id": "sofia", "name": "Sofia Haddad", "number": "20490", "section": "BIO-1", "score": 85,
     "gradebook": {"added_by": "hand"}},
    {"id": "dana", "name": "Dana Whitlock", "number": "20498", "section": "BIO-2", "score": 72},
)

# Made after the first sync, so Dana starts with an old grade in the student records.
LATE_GRADES = {"dana": 79}


def new_students():
    """Fresh copies of the students, each with a records side and a gradebook side."""
    students = {}
    for row in _STUDENTS:
        gradebook = {"number": row["number"], "section": row["section"], "state": "active",
                     "score": row["score"], "format": "number", "added_by": "sync"}
        gradebook.update(row.get("gradebook", {}))
        students[row["id"]] = {
            "id": row["id"], "name": row["name"],
            "records": {"number": row["number"], "section": row["section"], "score": None},
            "gradebook": gradebook,
        }
    return students
