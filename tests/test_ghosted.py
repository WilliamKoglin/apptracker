import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from backend import main


class GhostedTests(unittest.TestCase):
    def test_startup_marks_only_unanswered_applied_entries_at_boundary(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(main, "DB_PATH", Path(directory) / "test.db"):
            main.initialize()
            with main.connect() as db:
                for day, status in [("2026-01-01", main.Status.applied),
                                    ("2026-01-02", main.Status.applied),
                                    ("2025-12-01", main.Status.interview),
                                    ("2025-12-02", main.Status.applied)]:
                    cursor = db.execute(
                        "INSERT INTO applications (company, role, date_applied, status) VALUES ('A', 'B', ?, ?)",
                        (day, status.value),
                    )
                    main.change_status(db, cursor.lastrowid, status, "manual")
                main.change_status(db, 4, main.Status.rejected, "manual")
                main.change_status(db, 4, main.Status.applied, "manual")
                main.mark_ghosted_on_startup(db, date(2026, 1, 31))
                main.mark_ghosted_on_startup(db, date(2026, 1, 31))
                statuses = [row["status"] for row in db.execute("SELECT status FROM applications ORDER BY id")]
                self.assertEqual(statuses, ["Ghosted", "Applied", "Interview", "Applied"])
                events = db.execute("SELECT source FROM status_events WHERE status = 'Ghosted'").fetchall()
                self.assertEqual([row["source"] for row in events], ["startup"])
