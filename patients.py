"""Local accounts and assessment records for the Matru Saathi prototype."""
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
from threading import BoundedSemaphore
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator


router = APIRouter(prefix="/api")
DATABASE = Path(os.environ.get("MATRU_DB", Path(__file__).with_name("matru.sqlite3")))
IST = timezone(timedelta(hours=5, minutes=30))
SESSION_SECONDS = 8 * 3600
COOKIE = "matru_session"
hash_slots = BoundedSemaphore(2)


@contextmanager
def database():
    with closing(sqlite3.connect(DATABASE, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            yield db


def initialize():
    with database() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY, mobile TEXT UNIQUE NOT NULL,
                salt BLOB NOT NULL, password_hash BLOB NOT NULL, profile TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                digest BLOB PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients,
                expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS attempts (mobile TEXT, address TEXT, at INTEGER);
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients,
                request_id TEXT, created TEXT NOT NULL, status TEXT NOT NULL,
                story TEXT NOT NULL, assessment TEXT NOT NULL, result TEXT NOT NULL,
                UNIQUE(patient_id, request_id)
            );
            CREATE INDEX IF NOT EXISTS patient_reports ON reports(patient_id, id DESC);
        """)


def today():
    return datetime.now(IST).date()


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80)
    age: int | None = Field(default=None, ge=1, le=120)
    delivery_date: date
    delivery_type: Literal["Vaginal", "Assisted vaginal", "Caesarean", "Other / unsure"]
    medical_history: str = Field(default="", max_length=2000)
    allergies: str = Field(default="", max_length=1000)
    conditions: str = Field(default="", max_length=1000)

    @field_validator("delivery_date")
    @classmethod
    def check_delivery(cls, value):
        if value > today():
            raise ValueError("Delivery date cannot be in the future.")
        return value


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mobile: str = Field(max_length=25)
    password: str = Field(min_length=1, max_length=128, repr=False)

    @field_validator("mobile")
    @classmethod
    def indian_mobile(cls, value):
        digits = re.sub(r"[\s()-]", "", value)
        if not re.fullmatch(r"(?:(?:\+?91)|0)?[6-9][0-9]{9}", digits):
            raise ValueError("Enter a valid 10-digit Indian mobile number.")
        return digits[-10:]


class Registration(Credentials):
    profile: Profile


def derive(password, salt):
    # Limit simultaneous memory-intensive password operations on this laptop.
    with hash_slots:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**17, r=8, p=1,
                              maxmem=160 * 1024**2, dklen=32)


def throttle(request, mobile):
    address = request.client.host if request.client else ""
    now = int(time.time())
    with database() as db:
        db.execute("DELETE FROM attempts WHERE at <= ?", (now - 300,))
        counts = db.execute(
            "SELECT count(*) FILTER (WHERE mobile=?), count(*) FILTER (WHERE address=?) FROM attempts",
            (mobile, address)
        ).fetchone()
        if counts[0] >= 8 or counts[1] >= 40:
            raise HTTPException(429, "Too many attempts. Try again in five minutes.")
        db.execute("INSERT INTO attempts VALUES (?, ?, ?)", (mobile, address, now))


def digest(token):
    return hashlib.sha256(token.encode()).digest()


def session_data(patient, token, expires):
    profile = json.loads(patient["profile"])
    days = (today() - date.fromisoformat(profile["delivery_date"])).days
    return {"profile": profile, "mobile": patient["mobile"], "days": days,
            "expires": expires, "csrf": digest("csrf:" + token).hex()}


def new_session(db, request, response, patient):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    expires = now + SESSION_SECONDS
    db.execute("DELETE FROM attempts WHERE mobile=?", (patient["mobile"],))
    db.execute("DELETE FROM sessions WHERE expires <= ? OR digest=?",
               (now, digest(request.cookies.get(COOKIE, ""))))
    db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (digest(token), patient["id"], expires))
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=request.url.scheme == "https", samesite="strict")
    return session_data(patient, token, expires)


@router.post("/register", status_code=201)
def register(data: Registration, request: Request, response: Response):
    if len(data.password) < 15 or not data.password.strip():
        raise HTTPException(422, "Use a password of at least 15 characters.")
    throttle(request, data.mobile)
    salt = secrets.token_bytes(16)
    hashed = derive(data.password, salt)
    with database() as db:
        inserted = db.execute("""
            INSERT INTO patients(mobile,salt,password_hash,profile) VALUES (?,?,?,?)
            ON CONFLICT(mobile) DO NOTHING
        """, (data.mobile, salt, hashed, data.profile.model_dump_json()))
        if not inserted.rowcount:
            raise HTTPException(409, "Unable to register this number. If you have an account, log in.")
        patient = db.execute("SELECT * FROM patients WHERE id=?", (inserted.lastrowid,)).fetchone()
        return new_session(db, request, response, patient)


@router.post("/login")
def login(data: Credentials, request: Request, response: Response):
    throttle(request, data.mobile)
    with database() as db:
        patient = db.execute("SELECT * FROM patients WHERE mobile=?", (data.mobile,)).fetchone()
        hashed = derive(data.password, patient["salt"] if patient else bytes(16))
        if not patient or not secrets.compare_digest(hashed, patient["password_hash"]):
            raise HTTPException(401, "Incorrect mobile number or password.")
        return new_session(db, request, response, patient)


def lookup(request):
    with database() as db:
        return db.execute("""
            SELECT p.id, p.mobile, p.profile, s.expires FROM sessions s
            JOIN patients p ON s.patient_id=p.id WHERE digest=? AND expires>?
        """, (digest(request.cookies.get(COOKIE, "")), time.time())).fetchone()


@router.get("/session")
def session(request: Request):
    patient = lookup(request)
    if patient:
        return session_data(patient, request.cookies[COOKIE], patient["expires"])
    return None


def current_patient(request: Request):
    patient = lookup(request)
    if not patient:
        raise HTTPException(401, "Please log in again.")
    # Also reject stale tabs after someone switches accounts in this browser.
    expected = digest("csrf:" + request.cookies[COOKIE]).hex()
    if not secrets.compare_digest(request.headers.get("X-CSRF-Token", "").encode(), expected.encode()):
        raise HTTPException(403, "Your session changed. Please refresh.")
    return patient["id"]


@router.post("/logout")
def logout(request: Request, response: Response, patient=Depends(current_patient)):
    with database() as db:
        db.execute("DELETE FROM sessions WHERE digest=?", (digest(request.cookies[COOKIE]),))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.put("/profile")
def update_profile(profile: Profile, request: Request, patient=Depends(current_patient)):
    with database() as db:
        db.execute("UPDATE patients SET profile=? WHERE id=?", (profile.model_dump_json(), patient))
    return session(request)


def save_report(patient, assessment, result, request_id):
    created = datetime.now(timezone.utc).isoformat()
    payload = assessment.model_dump_json()
    with database() as db:
        inserted = db.execute("""
            INSERT INTO reports(patient_id,request_id,created,status,story,assessment,result)
            VALUES (?,?,?,?,?,?,?) ON CONFLICT(patient_id, request_id) DO NOTHING
        """, (patient, request_id, created, result["status"], assessment.story, payload, json.dumps(result)))
        if inserted.rowcount:
            return {**result, "id": inserted.lastrowid, "created": created}
        previous = db.execute("SELECT * FROM reports WHERE patient_id=? AND request_id=?",
                              (patient, request_id)).fetchone()
        if previous["assessment"] != payload:
            raise HTTPException(409, "This assessment was already saved. Start a new report.")
        return report_data(previous)


def report_data(row):
    return {**json.loads(row["result"]), "id": row["id"], "created": row["created"]}


@router.get("/reports")
def reports(patient=Depends(current_patient)):
    with database() as db:
        rows = db.execute("""
            SELECT id, created, status, substr(story,1,120) AS story FROM reports
            WHERE patient_id=? ORDER BY id DESC
        """, (patient,))
        return [dict(row) for row in rows]


@router.get("/reports/{report_id}")
def report(report_id: int, patient=Depends(current_patient)):
    if not 1 <= report_id <= 2**63 - 1:
        raise HTTPException(404, "Report unavailable.")
    with database() as db:
        row = db.execute("SELECT * FROM reports WHERE patient_id=? AND id=?",
                         (patient, report_id)).fetchone()
    if not row:
        raise HTTPException(404, "Report unavailable.")
    return report_data(row)
