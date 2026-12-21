from datetime import date, datetime, timezone
from enum import Enum
from io import BytesIO
from pathlib import Path
import sqlite3

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.utils.datetime import from_excel
from zipfile import BadZipFile
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "tracker.db"
app = FastAPI(title="Internship Tracker")


class Status(str, Enum):
    applied = "Applied"
    oa = "OA"
    interview = "Interview"
    offer = "Offer"
    rejected = "Rejected"
    withdrawn = "Withdrawn"
    ghosted = "Ghosted"


def connect():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize():
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS resume_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company TEXT NOT NULL,
                role TEXT NOT NULL,
                location TEXT NOT NULL DEFAULT '',
                link TEXT NOT NULL DEFAULT '',
                date_applied TEXT NOT NULL,
                status TEXT NOT NULL,
                resume_version_id INTEGER REFERENCES resume_versions(id),
                notes TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS status_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
                status TEXT NOT NULL,
                changed_at TEXT NOT NULL,
                source TEXT NOT NULL
            );
        """)
        if "source" not in {row["name"] for row in db.execute("PRAGMA table_info(applications)")}:
            db.execute("ALTER TABLE applications ADD COLUMN source TEXT NOT NULL DEFAULT ''")


initialize()


class ApplicationInput(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=200)
    location: str = ""
    link: str = ""
    source: str = ""
    date_applied: date
    status: Status = Status.applied
    resume_version_id: int | None = None
    notes: str = ""


class VersionInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)


def change_status(db, application_id: int, status: Status, source: str):
    """Record every status transition through this entry point."""
    db.execute("UPDATE applications SET status = ? WHERE id = ?", (status.value, application_id))
    db.execute(
        "INSERT INTO status_events (application_id, status, changed_at, source) VALUES (?, ?, ?, ?)",
        (application_id, status.value, datetime.now(timezone.utc).isoformat(), source),
    )


def check_version(db, version_id):
    if version_id is not None and not db.execute(
        "SELECT id FROM resume_versions WHERE id = ?", (version_id,)
    ).fetchone():
        raise HTTPException(422, "Resume version not found")


def get_application(db, application_id):
    row = db.execute("""
        SELECT a.*, r.name AS resume_version FROM applications a
        LEFT JOIN resume_versions r ON r.id = a.resume_version_id WHERE a.id = ?
    """, (application_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Application not found")
    result = dict(row)
    result["history"] = [dict(event) for event in db.execute(
        "SELECT * FROM status_events WHERE application_id = ? ORDER BY id DESC", (application_id,)
    )]
    return result


@app.get("/api/applications")
def list_applications():
    with connect() as db:
        ids = db.execute("SELECT id FROM applications ORDER BY date_applied DESC, id DESC").fetchall()
        return [get_application(db, row["id"]) for row in ids]


@app.post("/api/applications", status_code=201)
def create_application(data: ApplicationInput):
    if not data.company.strip() or not data.role.strip():
        raise HTTPException(422, "Company and role are required")
    with connect() as db:
        check_version(db, data.resume_version_id)
        cursor = db.execute("""
            INSERT INTO applications (company, role, location, link, date_applied, status, resume_version_id, notes, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (data.company.strip(), data.role.strip(), data.location, data.link, data.date_applied.isoformat(),
              data.status.value, data.resume_version_id, data.notes, data.source))
        application_id = cursor.lastrowid
        change_status(db, application_id, data.status, "manual")
        return get_application(db, application_id)


@app.put("/api/applications/{application_id}")
def update_application(application_id: int, data: ApplicationInput):
    if not data.company.strip() or not data.role.strip():
        raise HTTPException(422, "Company and role are required")
    with connect() as db:
        current = get_application(db, application_id)
        check_version(db, data.resume_version_id)
        db.execute("""
            UPDATE applications SET company = ?, role = ?, location = ?, link = ?, date_applied = ?,
            resume_version_id = ?, notes = ?, source = ? WHERE id = ?
        """, (data.company.strip(), data.role.strip(), data.location, data.link, data.date_applied.isoformat(),
              data.resume_version_id, data.notes, data.source, application_id))
        if current["status"] != data.status.value:
            change_status(db, application_id, data.status, "manual")
        return get_application(db, application_id)


@app.delete("/api/applications/{application_id}", status_code=204)
def delete_application(application_id: int):
    with connect() as db:
        get_application(db, application_id)
        db.execute("DELETE FROM applications WHERE id = ?", (application_id,))


@app.get("/api/resume-versions")
def list_versions():
    with connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM resume_versions ORDER BY name")]


@app.post("/api/resume-versions", status_code=201)
def create_version(data: VersionInput):
    name = data.name.strip()
    if not name:
        raise HTTPException(422, "Version name is required")
    with connect() as db:
        try:
            cursor = db.execute("INSERT INTO resume_versions (name) VALUES (?)", (name,))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "That version already exists")
        return {"id": cursor.lastrowid, "name": name}


HEADERS = ["Company name", "Role", "Date applied", "Status", "Source", "Link", "Resume version"]


@app.get("/api/spreadsheet/export")
def export_spreadsheet():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Applications"
    sheet.append(HEADERS)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="A92525")
    for row in list_applications():
        sheet.append([row["company"], row["role"], date.fromisoformat(row["date_applied"]),
                      row["status"], row["source"], row["link"], row["resume_version"]])
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
        sheet.cell(sheet.max_row, 3).number_format = "yyyy-mm-dd"
    for column, width in zip("ABCDEFG", [28, 38, 16, 16, 22, 65, 23]):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="applications.xlsx"'})


@app.post("/api/spreadsheet/import")
async def import_spreadsheet(request: Request):
    content = await request.body()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(413, "Spreadsheet must be 10 MB or smaller")
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
        rows = workbook.active.iter_rows(values_only=True)
        header = next(rows, ())
    except (InvalidFileException, BadZipFile, ValueError, KeyError, OSError):
        raise HTTPException(422, "Please select a valid .xlsx workbook")
    aliases = {"company": "company", "company name": "company", "role": "role",
               "date applied": "date", "status": "status", "source": "source",
               "link": "link", "resume version": "version"}
    columns = {}
    for index, value in enumerate(header):
        key = aliases.get(str(value or "").strip().lower().replace("_", " "))
        if key:
            if key in columns:
                raise HTTPException(422, f"Duplicate column: {value}")
            columns[key] = index
    if not {"company", "role", "date", "status"}.issubset(columns):
        raise HTTPException(422, "Required columns are Company name, Role, Date applied, and Status")
    prepared = []
    status_map = {s.value.lower(): s for s in Status}
    for number, row in enumerate(rows, 2):
        def value(key):
            index = columns.get(key)
            return row[index] if index is not None and index < len(row) else None
        def string(key):
            v = value(key)
            return str(v).strip() if v is not None else ""
        if not any(string(key) for key in columns):
            continue
        company, role = string("company"), string("role")
        status = status_map.get(string("status").lower())
        raw_date = value("date")
        try:
            if isinstance(raw_date, datetime):
                applied = raw_date.date()
            elif isinstance(raw_date, date):
                applied = raw_date
            elif isinstance(raw_date, (int, float)):
                applied = from_excel(raw_date, workbook.epoch).date()
            else:
                applied = date.fromisoformat(str(raw_date).strip())
        except (ValueError, TypeError, OverflowError, AttributeError):
            raise HTTPException(422, f"Row {number} has an invalid date. Use an Excel date or YYYY-MM-DD.")
        if not company or not role or status is None:
            raise HTTPException(422, f"Row {number} needs a company, role, and recognized status.")
        prepared.append((company, role, applied.isoformat(), status, string("source"), string("link"), string("version")))
    workbook.close()
    if not prepared:
        raise HTTPException(422, "No applications found in the workbook")
    with connect() as db:
        for company, role, applied, status, source, link, version in prepared:
            version_id = None
            if version:
                db.execute("INSERT OR IGNORE INTO resume_versions (name) VALUES (?)", (version,))
                version_id = db.execute("SELECT id FROM resume_versions WHERE name = ?", (version,)).fetchone()["id"]
            cursor = db.execute("""
                INSERT INTO applications (company, role, date_applied, status, source, link, resume_version_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (company, role, applied, status.value, source, link, version_id))
            change_status(db, cursor.lastrowid, status, "spreadsheet")
    return {"imported": len(prepared)}
