"""End-to-end HTTP checks with fictional accounts and a disposable SQLite database."""
from datetime import timedelta
from http.client import HTTPConnection
import json
from pathlib import Path
import socket
import tempfile
from threading import Thread
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import uvicorn

from app import app
import patients


class Client:
    def __init__(self, port):
        self.port = port
        self.headers = {}

    def request(self, path, data=None, *, status=200, method=None, headers=None):
        http = HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            http.request(method or ("GET" if data is None else "POST"), path,
                         None if data is None else json.dumps(data),
                         {"Content-Type": "application/json", **self.headers, **(headers or {})})
            response = http.getresponse()
            raw = response.read()
            if response.status != status:
                raise AssertionError((path, response.status, raw[:250]))
            if response.getheader("Cache-Control") != "no-store":
                raise AssertionError("Missing no-store")
            result = json.loads(raw)
            if cookie := response.getheader("Set-Cookie"):
                self.cookie = cookie
                self.headers["Cookie"] = cookie.split(";")[0]
            if isinstance(result, dict) and "csrf" in result:
                self.headers["X-CSRF-Token"] = result["csrf"]
            return result
        finally:
            http.close()


class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False) as temp:
            path = Path(temp.name)
        cls.addClassCleanup(path.unlink, missing_ok=True)
        db = patch.object(patients, "DATABASE", path)
        db.start()
        cls.addClassCleanup(db.stop)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        cls.port = sock.getsockname()[1]
        cls.server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=cls.server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(setattr, cls.server, "should_exit", True)
        for _ in range(100):
            if cls.server.started:
                return
            time.sleep(.05)
        raise RuntimeError("Test server did not start")

    def setUp(self):
        self.a, self.b = Client(self.port), Client(self.port)
        self.creds = dict(mobile="9000000001", password="a fictional passphrase")
        self.profile = dict(name="Test A", delivery_type="Vaginal",
                            delivery_date=(patients.today()-timedelta(days=9)).isoformat())
        self.data = dict(**self.creds, profile=self.profile)
        with patients.database() as db:
            for table in ("reports", "sessions", "patients", "attempts"):
                db.execute("DELETE FROM " + table)

    def test_registration_profile_and_password(self):
        account = self.a.request("/api/register", self.data, status=201)
        self.assertEqual(account["days"], 9)
        self.assertIn("HttpOnly", self.a.cookie)
        self.assertIn("SameSite=strict", self.a.cookie)
        self.assertNotIn("password", str(account))
        with patients.database() as db:
            password = db.execute("SELECT password_hash FROM patients").fetchone()[0]
            self.assertEqual(len(password), 32)
            self.assertNotEqual(password, self.creds["password"].encode())
        self.b.request("/api/register", {**self.data, "mobile":"+91 90000 00001"}, status=409)
        self.b.request("/api/login", {**self.creds, "password":"incorrect"}, status=401)
        updated = dict(self.profile, name="Changed", age=30, allergies="Example",
                       medical_history="History", conditions="Condition", delivery_type="Caesarean",
                       delivery_date=patients.today().isoformat())
        self.a.request("/api/profile", updated, method="PUT")
        self.a.request("/api/logout", {})
        login = self.a.request("/api/login", {**self.creds, "mobile":"+919000000001"})
        self.assertEqual(login["profile"], updated)
        self.assertEqual(login["days"], 0)

    def test_completed_only_followups_retries_and_ownership(self):
        self.a.request("/api/register", self.data, status=201)
        self.b.request("/api/register", {**self.data, "mobile":"9000000002",
                                        "profile":dict(self.profile, name="Test B")}, status=201)
        opening = {"story":"Mujhe bukhaar nahi hai, par kal se sar dard hai."}
        self.assertEqual(self.a.request("/suggest", opening)["topics"], ["Headache"])
        self.assertEqual(self.a.request("/step", opening)["key"], "eyes")
        self.assertEqual(self.a.request("/api/reports"), [])
        reply = "Nahi, lekin ab seene mein dard hai"
        case = dict(opening, replies=[dict(key="eyes", text=reply)])
        key = {"Idempotency-Key": str(uuid4())}
        result = self.a.request("/step", case, headers=key)
        self.assertEqual(result["status"], "urgent")
        self.assertEqual(self.a.request("/step", case, headers=key), result)
        self.a.request("/step", {"story":"I feel unusual"}, headers=key, status=409)
        self.assertEqual(len(self.a.request("/api/reports")), 1)
        other = self.b.request("/step", {"story":"I feel unusual"})
        self.assertEqual(other["status"], "review")
        self.assertEqual(len(self.b.request("/api/reports")), 1)
        path = "/api/reports/" + str(result["id"])
        self.b.request(path, status=404)
        self.a.request("/api/reports/" + str(other["id"]), status=404)
        self.a.request("/api/logout", {})
        self.a.request("/api/login", self.creds)
        saved = self.a.request(path)
        self.assertEqual(result, saved)
        self.assertIn(reply, saved["history"].values())
        self.assertEqual(self.a.request("/api/session")["profile"]["name"], "Test A")

    def test_auth_required_revocation_expiry_and_csrf(self):
        for path, data in (("/api/reports", None), ("/api/reports/1", None),
                           ("/step", {"story":"headache"}), ("/suggest", {"story":"headache"})):
            self.a.request(path, data, status=401)
        self.a.request("/api/register", self.data, headers={"Origin":"https://example.org"}, status=403)
        self.a.request("/api/register", self.data, status=201)
        self.a.request("/api/profile", self.profile, method="PUT", status=403,
                       headers={"X-CSRF-Token":"stale"})
        self.b.headers = self.a.headers.copy()
        self.a.request("/api/logout", {})
        self.b.request("/api/reports", status=401)
        self.a.request("/api/login", self.creds)
        with patients.database() as db:
            db.execute("UPDATE sessions SET expires=0")
        self.a.request("/api/reports", status=401)
        self.assertIsNone(self.a.request("/api/session"))

    def test_multiple_followups_and_reopen_database(self):
        self.a.request("/api/register", self.data, status=201)
        data = {"story":"headache", "replies":[]}
        for key, answer in (("eyes","Nahi"), ("head","No"), ("faint","No"), ("started","Yesterday")):
            self.assertEqual(self.a.request("/step", data)["key"], key)
            data["replies"].append({"key":key,"text":answer})
        result = self.a.request("/step", data)
        self.assertEqual(result["status"], "review")
        patients.initialize()
        saved = self.a.request("/api/reports/" + str(result["id"]))
        answers = [value for key, value in saved["history"].items() if key[0].isdigit()]
        self.assertEqual(answers, ["Nahi", "No", "No", "Yesterday"])
        self.a.request("/api/reports/999999999999999999999", status=404)

    def test_hindi_report_preserves_the_question_and_patient_words(self):
        self.a.request("/api/register", self.data, status=201)
        data = {"story":"मुझे कल रात से सिर में दर्द हो रहा है।", "language":"hi"}
        question = self.a.request("/step",data)
        self.assertIn("नज़र",question["prompt"])
        text = "नहीं, लेकिन अब सीने में दर्द है।"
        data["replies"] = [{"text":text,"key":"eyes","language":"hi"}]
        finished = self.a.request("/step",data)
        self.assertEqual(finished["status"],"urgent")
        saved = self.a.request("/api/reports/"+str(finished["id"]))
        self.assertEqual(saved["observations"][0]["original"],data["story"])
        self.assertEqual(saved["history"]["1. "+question["prompt"]],text)
        self.assertEqual(self.a.request("/api/reports")[0]["story"],data["story"])

    def test_validation_and_rate_limit(self):
        for change in (dict(password="short"), dict(mobile="abc"), dict(profile=dict(self.profile,name=" ")),
                       dict(profile=dict(self.profile,delivery_date="2999-01-01"))):
            result = self.a.request("/api/register", {**self.data, **change}, status=422)
            self.assertNotIn(self.creds["password"], str(result))
        with patients.database() as db:
            db.executemany("INSERT INTO attempts VALUES (?, ?, ?)",
                           [(self.creds["mobile"], "localhost", time.time())]*8)
        self.a.request("/api/login", self.creds, status=429)
