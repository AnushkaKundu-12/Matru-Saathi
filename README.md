# Matru Saathi

A local FastAPI and plain HTML, CSS and JavaScript prototype for postpartum symptom histories. Use fictional cases only. The assessment is awaiting clinical and language review. It can miss warning signs. No report or emergency alert is sent to an ASHA worker, clinician or hospital.

## Run on Windows

Open PowerShell in the folder containing `app.py`. The existing virtual environment has the packages needed to run the app.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8001
```

Open [Matru Saathi](http://127.0.0.1:8001/) in a current browser. Stop the server with Ctrl+C. Use the server URL to load the app. Opening the HTML file directly skips the API. No separate database service, JavaScript build or external AI connection is required.

### VS Code Go Live

Open this project folder directly in VS Code. Start FastAPI with the command above. Go Live is optional. It serves static files and cannot run the Python API. This workspace limits Live Server to the public `static` folder. Its start page opens the local FastAPI app when available and shows the startup command otherwise. Restart Live Server after changing its settings.

If you see an error mentioning `<!DOCTYPE` or invalid JSON on port 5500, stop Live Server and use [port 8001](http://127.0.0.1:8001/) directly. Never serve the project root through a static web server because it contains the private SQLite database.

For a fresh setup, use Python 3.10+ with SQLite and OpenSSL scrypt support. Run these commands once before starting the server.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Try a fictional case

1. Register a fictional name, Indian mobile number, password of 15–128 characters, delivery date and delivery type. The mobile number is a login identifier. There is no SMS verification or password recovery.
2. In **Medical Profile**, add a fictional age, medical history, allergies and existing conditions. The dashboard counts calendar days since delivery in India, with the delivery date as day zero.
3. Choose **Report a Symptom**. Enter “Mujhe bukhaar nahi hai, par kal se sar dard hai.” Expand **What the app picked up** to check the denied fever, reported headache and onset. Confirm the topics.
4. Reply “Nahi, lekin ab seene mein dard hai” to the vision question. The existing assessment interrupts the interview and saves an urgent result including the full reply. An unrecognised story such as “I feel unusual” ends with a clinical review result.
5. Visit **Previous Health Reports** and open a report. Log out and back in to see it again. Only completed checks are saved. Leaving an unfinished interview discards it. Revising a completed report creates another record.
6. **Emergency Help** gives instructions and a dial link for [India’s 112 emergency service](https://www.mha.gov.in/emergency-response-support-system-erss). Opening the panel does not call anyone.

## Storage and privacy

- Startup creates `matru.sqlite3` beside `app.py`. To change the location, set `$env:MATRU_DB` to a writable database file path before starting the server. Keep it outside `static`, which is public. Keep the database and any backups private.
- Passwords use salted scrypt hashes. Random, revocable sessions last eight hours. The server stores session token digests and sends an HttpOnly, SameSite=Strict cookie with Secure enabled on HTTPS. The application checks request origins, uses session-bound CSRF tokens and limits authentication attempts.
- Profile and report queries use the authenticated patient ID. Terminal assessment requests from the browser carry an idempotency key so a retry does not duplicate a completed report. Saved results include the original assessment input, ordered follow-ups, findings, advice and time.
- The SQLite file itself is unencrypted. Anyone with access to the file can read medical records. Keep this demo on loopback. Before real-world use, arrange clinical validation, privacy and security review, HTTPS, protected storage and backups, and appropriate identity, consent and retention controls.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

`test_app.py` covers the original symptom rules and warning cues. `test_patients.py` runs an HTTP server on a temporary loopback port with a separate disposable database. It checks authentication, profile changes, report persistence, isolation between accounts, retries, expiry and validation. These checks measure software behaviour only.

## Code map

- `index.html` and `static/` contain the landing page, account screens and the original interview UI adapted for saved reports.
- `app.py` serves the site. Authenticated POST requests to `/suggest` preview the extraction. `/step` runs the original assessment and saves terminal results. `/guide` provides the public warning-sign reference.
- `nlp.py` extracts English and Roman Hindi phrases, timing, modifiers, readings and simple negations. `warning_signs.json` contains 30 groups, shared questions and references. Spelling, negation, context, timelines and conflicting replies can be misinterpreted. The rules do not use the medical profile to change triage.
- `patients.py` manages SQLite, registration, login, logout, sessions, profiles and report retrieval under `/api`.
