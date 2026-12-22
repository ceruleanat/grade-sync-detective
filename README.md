# Grade Sync Detective

Teachers grade in one system, and a nightly sync copies each grade to student records. Some grades never arrive.
In this demo you pick a student, see which check stopped their grade, fix it and run the sync again.

Every student, number and grade is made up.

## Try it

- Open Theo, choose **Move them to BIO-1**, then **Run the sync**.
- Change anything in the gradebook to fix it yourself, or break it on purpose.
- Refresh the page to go back to the start.

## Run it on your computer

You need Python 3.13. From this folder, in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn main:app --port 8000
```

Then open http://127.0.0.1:8000. Press Ctrl+C to stop it.

On a Mac or Linux, use `.venv/bin/python` in place of `.venv\Scripts\python`.

## Run the tests

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m playwright install chromium
.venv\Scripts\python -m pytest tests
```

## How it works

- `backend/school.py` holds the made-up school.
- `backend/engine.py` follows each grade through the checks and finds the first one that stops it.
- `main.py` serves the page and one address, `POST /demo/render`.
- `static/app.js` keeps the visitor's changes in the browser tab.

The server saves nothing. The page sends its list of changes each time, and the server replays them on a fresh
copy of the school. That is why visitors never see each other's changes, and why a refresh starts over.
