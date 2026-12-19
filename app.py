"""Matru Saathi. Fictional cases only. No dispatch or remote AI."""
from contextlib import asynccontextmanager
from pathlib import Path
import re
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import patients
from nlp import DATA, LABELS, SIGNS, extract, normalize


@asynccontextmanager
async def lifespan(app):
    patients.initialize()
    yield


ROOT = Path(__file__).parent
app = FastAPI(title="Matru Saathi", lifespan=lifespan, docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
app.include_router(patients.router)


@app.middleware("http")
async def protect(request: Request, call_next):
    response = None
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            response = JSONResponse({"detail": "Invalid request origin."}, 403)
        elif request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            response = JSONResponse({"detail": "Expected JSON."}, 415)
    if response is None:
        response = await call_next(request)
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    # Never echo raw fields (including passwords) in validation responses.
    error = exc.errors()[0]
    message = error["msg"] if error["type"] == "value_error" else "Please check your entries and try again."
    return JSONResponse({"detail": message.removeprefix("Value error, ")}, 422)


URGENT = "Seek immediate medical care now. Tell the hospital she recently gave birth. Call emergency services if needed. Do not wait for an ASHA callback."
REVIEW = "Contact a maternity professional or health facility without delay. This demo cannot rule out a complication."
QUESTIONS = {q["flag"]: q for q in DATA["questions"]}
# Only a full negative response to a question should suppress all of its subparts.
# Denying one feature of a compound question does not exclude its other features.
TOPICS = {k: v for k,v in LABELS.items() if k not in SIGNS or SIGNS[k]["level"] == "contact"}
Language = Literal["en", "hi"]
ONSET = {"prompt": "When did the first concern start?", "prompt_hi": "पहली परेशानी कब शुरू हुई?"}


class Opening(BaseModel):
    story: str = Field(min_length=1,max_length=1500,pattern=r"\S")


class Reply(BaseModel):
    key: str = Field(max_length=60)
    text: str = Field(min_length=1,max_length=800,pattern=r"\S")
    language: Language = "en"


class History(Opening):
    language: Language = "en"
    topic: str = ""
    selected: list[str] | None = None
    started: str = Field(default="",max_length=100)
    answers: dict[str,str] = Field(default_factory=dict)
    additional: str = Field(default="",max_length=1500)
    replies: list[Reply] = Field(default_factory=list,max_length=50)


@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")


@app.get("/emergency-worker.js", include_in_schema=False)
def emergency_worker():
    return FileResponse(ROOT / "static" / "emergency-worker.js", media_type="text/javascript")


@app.get("/guide")
def guide():
    return DATA


def classify_reply(text):
    value = normalize(text).strip(".,! ")
    if re.search(r"\b(?:unsure|maybe|shayad|not certain)\b", value):
        return "Unsure"
    if re.match(r"^(yes|haan|han|ha|ji haan|yeah|yep)\b", value):
        return "Yes"
    if value in {"no","nahi","nope","ji nahi","nahi hai","nahi ji","bilkul nahi"} or re.match(r"^(?:no|nahi)(?: hai)?[, ]+(?:but|par|lekin|magar|aur|and)\b",value):
        return "No"
    return "Unsure"


def check(h):
    parts = [h.story] + [r.text for r in h.replies]
    if h.additional:
        parts.append(h.additional)
    if h.started:
        parts.append(h.started)
    # Compatibility with the first UI's free-text temperature and legacy answers.
    parts.extend(h.answers.values())
    findings = [extract(part) for part in parts]
    mentions = [dict(m, turn=i) for i,f in enumerate(findings) for m in f["mentions"]]
    readings = [r for f in findings for r in f["readings"]]
    topics, warnings, denied = set(),set(),set()
    onset = h.started or next((t for f in findings for t in f["times"]), "")
    for index, finding in enumerate(findings):
        for item in finding["mentions"]:
            key = item["id"]
            if item["polarity"] == "denied":
                denied.add(key)
                continue
            if key not in TOPICS:
                warnings.add(key)
                continue
            if index or h.selected is None or key in h.selected:
                topics.add(key)
            if key == "headache" and item["modifiers"]:
                warnings.add("head")
            if key == "pain" and item["modifiers"]:
                warnings.add("abd")
            if key == "bleed" and ("worsening" in item["modifiers"] or "severe" in item["modifiers"]):
                warnings.add("loss")
    if h.selected is not None:
        topics.update(set(h.selected).intersection(TOPICS))
    if h.topic in {"Headache","Bleeding"}:
        topics.add({"Headache":"headache","Bleeding":"bleed"}[h.topic])
    if h.topic == "Feeling feverish":
        warnings.add("temp")
    if any(f["worse"] for f in findings):
        for topic, flag in (("headache","head"),("bleed","loss"),("pain","abd")):
            if topic in topics:
                warnings.add(flag)
    for reading in readings:
        if reading["kind"] == "temperature":
            if reading["value"] >= (38 if reading["unit"] == "C" else 100.4):
                warnings.add("temp")
        if reading["kind"] == "bp":
            if reading["top"] >= 160 or reading["bottom"] >= 110:
                warnings.add("pressure")
            elif reading["top"] >= 140 or reading["bottom"] >= 90:
                topics.add("bp")
    answered = set()
    # A full denial of the topic covers the question. "No blurred vision"
    # alone still leaves other visual changes to ask about.
    full_denials = {"eyes":{"vision changes"}, "breath":{"difficulty breathing","trouble breathing","breathing problems",
                    "saans lene mein dikkat", "saans lene mein takleef"}}
    for item in mentions:
        if item["polarity"] == "denied" and item["phrase"] in full_denials.get(item["id"], set()):
            answered.add(item["id"])
    # A single denial of fever doesn't answer the chills part of the prompt.
    denied_temp = {m["phrase"] for m in mentions if m["id"] == "temp" and m["polarity"] == "denied"}
    if denied_temp & {"fever","feverish","bukhar","bukhaar"} and denied_temp & {"chills","shaking chills","kapkapi"}:
        answered.add("temp")
    uncertain = any(r["kind"] == "unknown_unit" for r in readings)
    for idx, reply in enumerate(h.replies, 1):
        if reply.key == "started":
            onset = findings[idx]["times"][0] if findings[idx]["times"] else reply.text
            if "unsure" in findings[idx]["normalized"]:
                uncertain = True
        elif reply.key in QUESTIONS:
            value = classify_reply(reply.text)
            if value == "Yes":
                warnings.add(reply.key)
            elif value == "No":
                answered.add(reply.key)
            elif not findings[idx]["mentions"]:
                uncertain = True
            elif reply.key in answered:
                continue
            elif not any(m["id"] in TOPICS for m in findings[idx]["mentions"]):
                uncertain = True
            elif sum(r.key == reply.key for r in h.replies[:idx]) > 1:
                uncertain = True
        else:
            uncertain = True
    for key,value in h.answers.items():
        if value == "Yes" and key in QUESTIONS:
            warnings.add(key)
        if value == "No":
            answered.add(key)
        if value == "Unsure":
            uncertain = True
    if h.answers.get("Headache trend") == "Getting worse":
        warnings.add("head")
    for legacy, code in (("Vision","eyes"),("Bleeding","loss"),("Warning sign confirmed","unspecified")):
        if h.answers.get(legacy) == "Yes":
            warnings.add(code)
    if h.additional and not findings[1 + len(h.replies)]["mentions"]:
        uncertain = True
    observations = [
        dict(turn=i, original=part, **{k: finding[k] for k in
             ("normalized","times","durations","frequencies","severities","progressions","readings")})
        for i,(part,finding) in enumerate(zip(parts,findings))
    ]
    return dict(mentions=mentions,readings=readings,topic_ids=sorted(topics),onset=onset,
                observations=observations,language=h.language,
                warnings=sorted(warnings),answered=sorted(answered),denied=sorted(denied),
                uncertain=uncertain,possible_warning=bool(warnings))


@app.post("/suggest", dependencies=[Depends(patients.current_patient)])
def suggest(data: Opening):
    result = check(History(story=data.story))
    labels = [TOPICS[k] for k in result["topic_ids"]]
    if "temp" in result["warnings"]:
        labels.append("Feeling feverish")
    return {**result,"topics":labels,"choices":TOPICS}


def step(h: History):
    result = check(h)
    topics = set(result["topic_ids"])
    def finish(urgent=False):
        history = {"Family’s words":h.story}
        if topics:
            history["Concerns"] = ", ".join(TOPICS[k] for k in sorted(topics))
        if result["onset"]:
            history["First reported onset"] = result["onset"]
        if result["readings"]:
            history["Readings"] = ", ".join(r["raw"] for r in result["readings"])
        for n,reply in enumerate(h.replies,1):
            prompt = QUESTIONS.get(reply.key, ONSET)["prompt_hi" if reply.language == "hi" else "prompt"]
            history[f"{n}. {prompt}"] = reply.text
        if h.additional:
            history["Update"] = h.additional
        if h.answers:
            history["Earlier answers"] = " · ".join(f"{k} — {v}" for k,v in h.answers.items())
        if result["warnings"]:
            history["Possible warning signs"] = ", ".join(LABELS.get(k,"Reported warning") for k in result["warnings"])
        if result["uncertain"]:
            history["Needs clarification"] = "Unclear reply or missing measurement unit. Please seek professional review now."
        return {**result,"action":URGENT if urgent else REVIEW,"history":history,
                "status":"urgent" if urgent else "review"}

    if result["warnings"]:
        return finish(True)
    if result["uncertain"] or not topics:
        return finish()
    def ask(key, q, choices):
        prompts = {"en": q["prompt"], "hi": q["prompt_hi"]}
        return {**result, "key":key, "prompt":prompts[h.language], "prompts":prompts,
                "choices":choices, "status":"ask"}

    for key,q in QUESTIONS.items():
        if key in result["answered"] or not topics.intersection(q["topics"]):
            continue
        return ask(key, q, ["Yes","No","Unsure"])
    if not result["onset"]:
        return ask("started", ONSET, ["Today","Yesterday","Earlier","Unsure"])
    return finish()


@app.post("/step")
def assess(h: History, patient=Depends(patients.current_patient),
           idempotency_key: UUID | None = Header(default=None)):
    result = step(h)
    if result["status"] == "ask":
        return result
    key = str(idempotency_key) if idempotency_key else None
    return patients.save_report(patient, h, result, key)
