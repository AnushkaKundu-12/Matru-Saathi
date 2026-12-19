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

## Multilingual interviews

Choose **Report a Symptom** and select **English** or **हिन्दी**. This changes the question and speech language. The local text parser accepts English, Devanagari Hindi and Hinglish on every turn regardless of this choice. The rest of the portal and the warning-sign reference are primarily in English.

Type directly, use **Choose symptoms instead**, or tap **Speak** on localhost or HTTPS. Allow microphone permission if prompted. Stop to finish or cancel to keep your previous draft. The app appends speech to existing text. **Re-record** replaces the last voice segment before manual editing. Correct and explicitly confirm the transcript before continuing. Clear the text to use a quick answer instead. Review or edit earlier answers during the interview. Revising a finished assessment saves a separate report.

### Speech and privacy

- Voice input requires internet. Use current Google Chrome on [localhost](http://127.0.0.1:8001/) or HTTPS. Choose **English** or **हिन्दी**, tap **Speak**, then **Allow online once** and allow the browser microphone prompt. Wait for **Listening online** before speaking. The app passes the microphone's [live audio track](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/start) to the browser recognizer for en-IN or hi-IN. It does not check or install language packs.
- Each recording requires fresh consent. The browser may send the audio, including health details, to its speech provider. The browser controls [where recognition runs](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/processLocally) and the provider controls its retention policy. Cancel or choose the keyboard to decline.
- If the speech connection drops, your original text remains unchanged. **Try again online** requests consent for a new recording. **Review incomplete words** is available if partial words were received. Carefully check any missing words before confirming. If the service is still unreachable, check the internet connection, site microphone permission and selected input device in Chrome. Try typing or choosing symptoms while voice is unavailable.
- **Listen** reads only the displayed question. It requires a matching [local speech synthesis voice](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesisVoice/localService). A device may support listening without recognition or the reverse.
- The app sends no audio to FastAPI and stores no audio files. The submitted, possibly corrected words are the source of the saved assessment. No paid API, external generative model or new Python package is needed. [Vosk](https://alphacephei.com/vosk/models) is another local option with Hindi and English models, but would require model distribution, an audio capture pipeline and another runtime dependency.

### Offline behaviour

Typing, symptom choices, local language processing, the guide, sign-in and report storage work without public internet while the local FastAPI server remains reachable. Installed local read-aloud voices can also work offline. External references and microphone input need connectivity. Emergency instructions in the loaded page are independent of the API. After one successful visit with a supported service worker, a failed navigation to the app root shows bilingual emergency instructions. This does not cache private data, submit reports or provide an offline copy of the whole application.

## Storage and privacy

- Startup creates `matru.sqlite3` beside `app.py`. To change the location, set `$env:MATRU_DB` to a writable database file path before starting the server. Keep it outside `static`, which is public. Keep the database and any backups private.
- Passwords use salted scrypt hashes. Random, revocable sessions last eight hours. The server stores session token digests and sends an HttpOnly, SameSite=Strict cookie with Secure enabled on HTTPS. The application checks request origins, uses session-bound CSRF tokens and limits authentication attempts.
- Profile and report queries use the authenticated patient ID. Terminal assessment requests from the browser carry an idempotency key so a retry does not duplicate a completed report. Saved results include the original assessment input, ordered follow-ups, findings, advice and time.
- The SQLite file itself is unencrypted. Anyone with access to the file can read medical records. Keep this demo on loopback. Before real-world use, arrange clinical validation, privacy and security review, HTTPS, protected storage and backups, and appropriate identity, consent and retention controls.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

`test_app.py` covers the original symptom rules and warning cues plus multilingual input, timing, negation, measurements and follow-ups. `test_patients.py` runs an HTTP server on a temporary loopback port with a separate disposable database. It checks authentication, profile changes, report persistence, Hindi conversation history, isolation between accounts, retries, expiry and validation. These checks measure software behaviour only.

For a manual check, use fictional examples on a device with microphone permission.

1. Select हिन्दी. Say or type “मुझे कल रात से सिर में दर्द हो रहा है।” Check for headache and onset. Switch languages before continuing and confirm the draft stays visible.
2. Try Stop, Cancel and Re-record. Check that silence or denied permission leaves previous text intact. Only confirm a transcript after checking every word, including negatives. Try **Listen** with an installed voice.
3. Confirm the headache. Answer the vision question with “नहीं”. Edit that answer to “नहीं, लेकिन कमज़ोरी है”. Add chest pain to the next reply. Check the urgent result and reopen it under Previous Health Reports.
4. Compare “Mujhe ulti jaisa feel ho raha hai” with “I feel nauseous but I have not vomited”. Both should identify nausea without asserting vomiting. Check that “मुझे बुखार नहीं है लेकिन सिर दर्द है” denies fever.
5. Disconnect internet while keeping FastAPI running. Confirm that Speak requests reconnection and typing and symptom choices remain available. Stop the server to check the emergency dialog and reload fallback. Restart FastAPI before continuing.

## Code map

- `index.html` and `static/` contain the landing page, account screens and the original interview UI adapted for saved reports.
- `app.py` serves the site. Authenticated POST requests to `/suggest` preview the extraction. `/step` runs the original assessment and saves terminal results. `/guide` provides the public warning-sign reference.
- `static/assessment.js` handles the editable conversation. `static/speech.js` manages speech controls and consent. `static/emergency-worker.js` handles failed page loads.
- `hindi.py` and `nlp.py` map common Hindi forms and digits into the local cue bank, separate clauses and extract symptoms, timing, frequency, severity, progression, readings and denials. `warning_signs.json` contains 30 groups, bilingual questions and references. This limited vocabulary can miss dialects and misinterpret spelling, negation, context, timelines and conflicting replies. The rules do not use the medical profile to change triage.
- `patients.py` manages SQLite, registration, login, logout, sessions, profiles and report retrieval under `/api`.
