import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode, urlsplit

from backend import main


def request(method, path, body=None, raw=None, decode_json=True):
    """Send an HTTP request through the FastAPI application."""
    async def run():
        payload = raw if raw is not None else json.dumps(body).encode() if body is not None else b""
        url = urlsplit(path)
        messages = []
        received = False

        async def receive():
            nonlocal received
            if received:
                return {"type": "http.disconnect"}
            received = True
            return {"type": "http.request", "body": payload, "more_body": False}

        async def send(message):
            messages.append(message)

        scope = {
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1", "method": method, "scheme": "http",
            "path": url.path, "raw_path": url.path.encode(), "query_string": url.query.encode(),
            "headers": [(b"content-type", b"application/octet-stream" if raw is not None else b"application/json")],
            "client": ("127.0.0.1", 12345), "server": ("127.0.0.1", 8000),
        }
        await main.app(scope, receive, send)
        status = next(m["status"] for m in messages if m["type"] == "http.response.start")
        content = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
        return status, (json.loads(content) if content else None) if decode_json else content

    return asyncio.run(run())


class ApplicationHttpTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        database = patch.object(main, "DB_PATH", Path(self.directory.name) / "test.db")
        database.start()
        self.addCleanup(database.stop)
        main.initialize()

    def test_update_application_and_switch_resume_versions(self):
        status, first = request("POST", "/api/resume-versions", {"name": "First"})
        self.assertEqual(status, 201)
        status, second = request("POST", "/api/resume-versions", {"name": "Second"})
        self.assertEqual(status, 201)
        payload = {
            "company": "Company", "role": "Intern", "location": "Remote",
            "link": "", "source": "Referral", "date_applied": "2026-01-01",
            "status": "Applied", "notes": "", "resume_version_id": first["id"],
        }
        status, application = request("POST", "/api/applications", payload)
        self.assertEqual(status, 201)
        path = f"/api/applications/{application['id']}"

        payload.update(company="Updated", role="Engineer", location="Chicago",
                       link="https://example.com/job", source="Campus", notes="Follow up",
                       date_applied="2026-01-02", status="Interview", resume_version_id=second["id"])
        status, updated = request("PUT", path, payload)
        self.assertEqual(status, 200)
        self.assertEqual(updated["company"], "Updated")
        self.assertEqual(updated["role"], "Engineer")
        for field in ("location", "link", "source", "notes", "date_applied"):
            self.assertEqual(updated[field], payload[field])
        self.assertEqual(updated["resume_version_id"], second["id"])
        self.assertEqual(updated["resume_version"], "Second")
        self.assertEqual([event["status"] for event in updated["history"]], ["Interview", "Applied"])

        payload["resume_version_id"] = None
        status, cleared = request("PUT", path, payload)
        self.assertEqual(status, 200)
        self.assertIsNone(cleared["resume_version_id"])
        self.assertIsNone(cleared["resume_version"])
        self.assertEqual(len(cleared["history"]), 2)

        payload["resume_version_id"] = 999
        status, _ = request("PUT", path, payload)
        self.assertEqual(status, 422)
        status, applications = request("GET", "/api/applications")
        self.assertEqual(status, 200)
        self.assertIsNone(applications[0]["resume_version_id"])


class ResumeHttpTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        for name, value in (("DB_PATH", root / "test.db"), ("DATA_DIR", root)):
            mocked = patch.object(main, name, value)
            mocked.start()
            self.addCleanup(mocked.stop)
        main.initialize()
        self.root = root

    def test_rename_replace_and_delete_preserves_applications(self):
        status, version = request("POST", "/api/resumes", {"name": "Original", "latex": "Old LaTeX"})
        self.assertEqual(status, 201)
        version_id = version["id"]
        status, application = request("POST", "/api/applications", {
            "company": "Company", "role": "Intern", "date_applied": "2026-01-01",
            "resume_version_id": version_id,
        })
        self.assertEqual(status, 201)
        path = f"/api/resumes/{version_id}"
        status, renamed = request("PUT", path, {"name": "Renamed"})
        self.assertEqual(status, 200)
        self.assertEqual(renamed["id"], version_id)
        _, applications = request("GET", "/api/applications")
        self.assertEqual(applications[0]["resume_version"], "Renamed")

        status, _ = request("PUT", path, {"name": "Renamed", "latex": "New LaTeX"})
        self.assertEqual(status, 200)
        status, content = request("GET", path + "/content", decode_json=False)
        self.assertEqual((status, content), (200, b"New LaTeX"))

        params = urlencode({"name": "PDF version", "filename": "resume.pdf"})
        status, _ = request("PUT", path + "/upload?" + params, raw=b"%PDF-1.4 test")
        self.assertEqual(status, 200)
        self.assertEqual(len(list((self.root / "resumes").iterdir())), 1)
        status, content = request("GET", path + "/content", decode_json=False)
        self.assertEqual((status, content), (200, b"%PDF-1.4 test"))

        params = urlencode({"name": "TeX version", "filename": "resume.tex"})
        status, _ = request("PUT", path + "/upload?" + params, raw=b"File LaTeX")
        self.assertEqual(status, 200)
        self.assertEqual(len(list((self.root / "resumes").iterdir())), 1)
        status, _ = request("DELETE", path)
        self.assertEqual(status, 204)
        self.assertEqual(list((self.root / "resumes").iterdir()), [])
        _, applications = request("GET", "/api/applications")
        self.assertEqual(applications[0]["id"], application["id"])
        self.assertIsNone(applications[0]["resume_version_id"])
        self.assertEqual(len(applications[0]["history"]), 1)

    def test_duplicate_name_and_invalid_file_preserve_original(self):
        _, first = request("POST", "/api/resumes", {"name": "First", "latex": "Original"})
        request("POST", "/api/resumes", {"name": "Second", "latex": "Other"})
        path = f"/api/resumes/{first['id']}"
        status, _ = request("PUT", path, {"name": "Second", "latex": "Changed"})
        self.assertEqual(status, 409)
        params = urlencode({"name": "First", "filename": "bad.pdf"})
        status, _ = request("PUT", path + "/upload?" + params, raw=b"not a PDF")
        self.assertEqual(status, 422)
        status, content = request("GET", path + "/content", decode_json=False)
        self.assertEqual((status, content), (200, b"Original"))
