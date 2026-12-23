import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from backend import main


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = patch.object(main, "DB_PATH", Path(self.directory.name) / "test.db")
        self.database.start()
        self.addCleanup(self.database.stop)
        main.initialize()

    def create(self, company):
        return main.create_application(main.ApplicationInput(
            company=company, role="Intern", date_applied=date(2026, 1, 1),
        ))

    def test_inline_update_records_status_history(self):
        application = self.create("First")
        updated = main.update_application(application["id"], main.ApplicationInput(
            company="Updated", role="Engineer", date_applied=date(2026, 1, 2),
            status=main.Status.interview,
        ))
        self.assertEqual(updated["company"], "Updated")
        self.assertEqual(updated["status"], "Interview")
        self.assertEqual([event["status"] for event in updated["history"]], ["Interview", "Applied"])

    def test_patch_changes_only_requested_fields_and_records_status(self):
        application = self.create("First")
        main.patch_application(application["id"], main.ApplicationPatch(company="Updated"))
        updated = main.patch_application(application["id"], main.ApplicationPatch(status=main.Status.offer))
        self.assertEqual(updated["company"], "Updated")
        self.assertEqual(updated["role"], "Intern")
        self.assertEqual([event["status"] for event in updated["history"]], ["Offer", "Applied"])
        unchanged = main.patch_application(application["id"], main.ApplicationPatch(status=main.Status.offer))
        self.assertEqual(len(unchanged["history"]), 2)

    def test_patch_rejects_blank_required_fields_and_clears_resume(self):
        application = self.create("First")
        with self.assertRaises(HTTPException):
            main.patch_application(application["id"], main.ApplicationPatch(company="  "))
        with self.assertRaises(HTTPException):
            main.patch_application(application["id"], main.ApplicationPatch(date_applied=None))
        updated = main.patch_application(application["id"], main.ApplicationPatch(resume_version_id=None))
        self.assertIsNone(updated["resume_version_id"])

    def test_bulk_delete_removes_selected_and_history(self):
        first, second, remaining = (self.create(name) for name in ("First", "Second", "Remaining"))
        result = main.delete_applications(main.BulkDeleteInput(ids=[first["id"], second["id"], first["id"]]))
        self.assertEqual(result["deleted"], 2)
        self.assertEqual([a["id"] for a in main.list_applications()], [remaining["id"]])
        with main.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM status_events").fetchone()[0], 1)

    def test_bulk_delete_with_missing_id_leaves_all_rows(self):
        first = self.create("First")
        with self.assertRaises(HTTPException) as error:
            main.delete_applications(main.BulkDeleteInput(ids=[first["id"], 999]))
        self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(len(main.list_applications()), 1)
