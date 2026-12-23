from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from io import BytesIO
from pathlib import Path
import sqlite3
import json
import os
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.utils.datetime import from_excel
from zipfile import BadZipFile
from pydantic import BaseModel, Field
from backend.stats import RESPONSE_STATUSES, calculate_activity, calculate_stats
from backend.latex import project_section

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("APPTRACKER_DATA_DIR", ROOT))
DB_PATH = DATA_DIR / "tracker.db"
@asynccontextmanager
async def lifespan(app):
    initialize()
    with connect() as db:
        mark_ghosted_on_startup(db, date.today())
    yield


app = FastAPI(title="Internship Tracker", lifespan=lifespan)


class Status(str, Enum):
    applied = "Applied"
    oa = "OA"
    interview = "Interview"
    offer = "Offer"
    rejected = "Rejected"
    withdrawn = "Withdrawn"
    ghosted = "Ghosted"


@contextmanager
def connect():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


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
        version_columns = {row["name"] for row in db.execute("PRAGMA table_info(resume_versions)")}
        for name in ("kind", "latex", "file_path", "original_filename", "created_at"):
            if name not in version_columns:
                db.execute(f"ALTER TABLE resume_versions ADD COLUMN {name} TEXT")
        db.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                start TEXT NOT NULL,
                end TEXT NOT NULL,
                techstack TEXT NOT NULL,
                bullets TEXT NOT NULL,
                latex_bullets INTEGER NOT NULL DEFAULT 0
            )
        """)
        if "latex_bullets" not in {row["name"] for row in db.execute("PRAGMA table_info(projects)")}:
            db.execute("ALTER TABLE projects ADD COLUMN latex_bullets INTEGER NOT NULL DEFAULT 0")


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


class ResumeUpdate(VersionInput):
    latex: str | None = None


class BulkDeleteInput(BaseModel):
    ids: list[int] = Field(min_length=1)


class ApplicationPatch(BaseModel):
    company: str | None = Field(default=None, min_length=1, max_length=200)
    role: str | None = Field(default=None, min_length=1, max_length=200)
    location: str | None = None
    link: str | None = None
    source: str | None = None
    date_applied: date | None = None
    status: Status | None = None
    resume_version_id: int | None = None
    notes: str | None = None

    model_config = {"extra": "forbid"}


def change_status(db, application_id: int, status: Status, source: str):
    """Record every status transition through this entry point."""
    db.execute("UPDATE applications SET status = ? WHERE id = ?", (status.value, application_id))
    db.execute(
        "INSERT INTO status_events (application_id, status, changed_at, source) VALUES (?, ?, ?, ?)",
        (application_id, status.value, datetime.now(timezone.utc).isoformat(), source),
    )


def mark_ghosted_on_startup(db, today: date):
    """Mark unanswered Applied entries after 30 days, once per server startup."""
    cutoff = (today - timedelta(days=30)).isoformat()
    candidates = db.execute(
        "SELECT id FROM applications WHERE status = ? AND date_applied <= ?",
        (Status.applied.value, cutoff),
    ).fetchall()
    for candidate in candidates:
        history = db.execute("SELECT status FROM status_events WHERE application_id = ?", (candidate["id"],))
        if not any(event["status"] in RESPONSE_STATUSES for event in history):
            change_status(db, candidate["id"], Status.ghosted, "startup")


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


@app.get("/api/stats")
def stats():
    applications = list_applications()
    return {**calculate_stats(applications, list_versions()), **calculate_activity(applications)}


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


@app.patch("/api/applications/{application_id}")
def patch_application(application_id: int, data: ApplicationPatch):
    changes = data.model_dump(exclude_unset=True)
    if any(value is None and key != "resume_version_id" for key, value in changes.items()):
        raise HTTPException(422, "Only the resume version can be cleared with null")
    for key in ("company", "role"):
        if key in changes:
            changes[key] = changes[key].strip()
            if not changes[key]:
                raise HTTPException(422, "Company and role are required")
    with connect() as db:
        current = get_application(db, application_id)
        if "resume_version_id" in changes:
            check_version(db, changes["resume_version_id"])
        status = changes.pop("status", None)
        if "date_applied" in changes:
            changes["date_applied"] = changes["date_applied"].isoformat()
        if changes:
            # Field names come from the declared ApplicationPatch model.
            assignments = ", ".join(f"{key} = ?" for key in changes)
            db.execute(f"UPDATE applications SET {assignments} WHERE id = ?", (*changes.values(), application_id))
        if status is not None and current["status"] != status.value:
            change_status(db, application_id, status, "manual")
        return get_application(db, application_id)


@app.post("/api/applications/bulk-delete")
def delete_applications(data: BulkDeleteInput):
    ids = list(dict.fromkeys(data.ids))
    with connect() as db:
        for application_id in ids:
            if not db.execute("SELECT 1 FROM applications WHERE id = ?", (application_id,)).fetchone():
                raise HTTPException(404, "An application was not found. Refresh the list and try again.")
        db.executemany("DELETE FROM applications WHERE id = ?", ((application_id,) for application_id in ids))
    return {"deleted": len(ids)}


@app.get("/api/resume-versions")
def list_versions():
    with connect() as db:
        return [dict(row) for row in db.execute("""
            SELECT id, name, kind, original_filename, created_at FROM resume_versions ORDER BY name
        """)]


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


class ProjectInput(BaseModel):
    name: str = Field(min_length=1)
    start: str = Field(min_length=1)
    end: str = ""
    techstack: str = ""
    bullets: list[str] = Field(default_factory=list)
    latex_bullets: bool = False


class ProjectSelection(BaseModel):
    ids: list[int] = Field(min_length=1)


class LatexVersion(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    latex: str = Field(min_length=1)


def project_row(row):
    result = dict(row)
    result["bullets"] = json.loads(result["bullets"])
    return result


def project_values(data):
    if not data.name.strip() or not data.start.strip():
        raise HTTPException(422, "Project name and start are required")
    return (data.name.strip(), data.start.strip(), data.end.strip(), data.techstack.strip(),
            json.dumps([bullet.strip() for bullet in data.bullets if bullet.strip()]), int(data.latex_bullets))


@app.get("/api/projects")
def list_projects():
    with connect() as db:
        return [project_row(row) for row in db.execute("SELECT * FROM projects ORDER BY id")]


@app.post("/api/projects", status_code=201)
def create_project(data: ProjectInput):
    with connect() as db:
        cursor = db.execute("INSERT INTO projects (name, start, end, techstack, bullets, latex_bullets) VALUES (?, ?, ?, ?, ?, ?)",
                            project_values(data))
        return project_row(db.execute("SELECT * FROM projects WHERE id = ?", (cursor.lastrowid,)).fetchone())


@app.put("/api/projects/{project_id}")
def update_project(project_id: int, data: ProjectInput):
    with connect() as db:
        cursor = db.execute("UPDATE projects SET name = ?, start = ?, end = ?, techstack = ?, bullets = ?, latex_bullets = ? WHERE id = ?",
                            (*project_values(data), project_id))
        if not cursor.rowcount:
            raise HTTPException(404, "Project not found")
        return project_row(db.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone())


@app.delete("/api/projects/{project_id}", status_code=204)
def delete_project(project_id: int):
    with connect() as db:
        if not db.execute("DELETE FROM projects WHERE id = ?", (project_id,)).rowcount:
            raise HTTPException(404, "Project not found")


@app.post("/api/projects/latex")
def generate_projects(data: ProjectSelection):
    if len(set(data.ids)) != len(data.ids):
        raise HTTPException(422, "Select each project once")
    with connect() as db:
        projects = []
        for project_id in data.ids:
            row = db.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Project not found")
            projects.append(project_row(row))
        return {"latex": project_section(projects)}


def save_resume_version(name, kind, latex=None, file_path=None, original_filename=None):
    name = name.strip()
    if not name or len(name) > 120:
        raise HTTPException(422, "A version name of up to 120 characters is required")
    created = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        existing = db.execute("SELECT id, kind FROM resume_versions WHERE name = ?", (name,)).fetchone()
        if existing:
            if existing["kind"]:
                raise HTTPException(409, "A saved version already uses that name")
            version_id = existing["id"]
            db.execute("""UPDATE resume_versions SET kind = ?, latex = ?, file_path = ?,
                          original_filename = ?, created_at = ? WHERE id = ?""",
                       (kind, latex, file_path, original_filename, created, version_id))
        else:
            cursor = db.execute("""INSERT INTO resume_versions
                (name, kind, latex, file_path, original_filename, created_at) VALUES (?, ?, ?, ?, ?, ?)""",
                                (name, kind, latex, file_path, original_filename, created))
            version_id = cursor.lastrowid
        return {"id": version_id, "name": name, "kind": kind, "created_at": created,
                "original_filename": original_filename}


def remove_resume_file(filename):
    if filename:
        try:
            (DATA_DIR / "resumes" / filename).unlink(missing_ok=True)
        except OSError:
            pass


def update_resume_version(version_id, name, kind=None, latex=None, file_path=None, original_filename=None):
    name = name.strip()
    if not name or len(name) > 120:
        raise HTTPException(422, "A version name of up to 120 characters is required")
    if kind == "latex" and not latex.strip():
        raise HTTPException(422, "LaTeX content is required")
    old_file = None
    with connect() as db:
        row = db.execute("SELECT * FROM resume_versions WHERE id = ?", (version_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Resume version not found")
        if db.execute("SELECT 1 FROM resume_versions WHERE name = ? AND id != ?", (name, version_id)).fetchone():
            raise HTTPException(409, "A resume version already uses that name")
        if kind:
            old_file = row["file_path"]
            db.execute("""UPDATE resume_versions SET name = ?, kind = ?, latex = ?, file_path = ?,
                          original_filename = ?, created_at = ? WHERE id = ?""",
                       (name, kind, latex, file_path, original_filename,
                        datetime.now(timezone.utc).isoformat(), version_id))
        else:
            db.execute("UPDATE resume_versions SET name = ? WHERE id = ?", (name, version_id))
        result = dict(db.execute("""SELECT id, name, kind, original_filename, created_at
                                    FROM resume_versions WHERE id = ?""", (version_id,)).fetchone())
    if old_file and old_file != file_path:
        remove_resume_file(old_file)
    return result


@app.put("/api/resumes/{version_id}")
def edit_resume(version_id: int, data: ResumeUpdate):
    return update_resume_version(version_id, data.name, "latex" if data.latex is not None else None, latex=data.latex)


@app.delete("/api/resumes/{version_id}", status_code=204)
def delete_resume(version_id: int):
    with connect() as db:
        row = db.execute("SELECT file_path FROM resume_versions WHERE id = ?", (version_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Resume version not found")
        db.execute("UPDATE applications SET resume_version_id = NULL WHERE resume_version_id = ?", (version_id,))
        db.execute("DELETE FROM resume_versions WHERE id = ?", (version_id,))
    remove_resume_file(row["file_path"])


@app.post("/api/resumes", status_code=201)
def save_latex_version(data: LatexVersion):
    if not data.latex.strip():
        raise HTTPException(422, "LaTeX content is required")
    return save_resume_version(data.name, "latex", latex=data.latex)


async def read_resume_upload(request: Request, filename: str):
    extension = Path(filename).suffix.lower()
    if extension not in {".pdf", ".tex"}:
        raise HTTPException(422, "Choose a PDF or .tex file")
    content = await request.body()
    if not content or len(content) > 10 * 1024 * 1024:
        raise HTTPException(422, "File must be nonempty and at most 10 MB")
    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(422, "The selected file is not a PDF")
    return content, extension


def write_resume_file(content, extension):
    directory = DATA_DIR / "resumes"
    directory.mkdir(exist_ok=True)
    path = directory / (uuid4().hex + extension)
    path.write_bytes(content)
    return path


@app.post("/api/resumes/upload", status_code=201)
async def upload_resume(request: Request, name: str, filename: str):
    content, extension = await read_resume_upload(request, filename)
    path = write_resume_file(content, extension)
    try:
        return save_resume_version(name, "file", file_path=path.name, original_filename=Path(filename).name)
    except Exception:
        path.unlink(missing_ok=True)
        raise


@app.put("/api/resumes/{version_id}/upload")
async def replace_resume_file(version_id: int, request: Request, name: str, filename: str):
    content, extension = await read_resume_upload(request, filename)
    path = write_resume_file(content, extension)
    try:
        return update_resume_version(version_id, name, "file", file_path=path.name,
                                     original_filename=Path(filename).name)
    except Exception:
        path.unlink(missing_ok=True)
        raise


@app.get("/api/resumes/{version_id}/content")
def download_resume(version_id: int):
    with connect() as db:
        row = db.execute("SELECT * FROM resume_versions WHERE id = ?", (version_id,)).fetchone()
        if not row or not row["kind"]:
            raise HTTPException(404, "This version has no saved content")
        if row["kind"] == "latex":
            return PlainTextResponse(row["latex"], media_type="application/x-tex",
                                     headers={"Content-Disposition": 'attachment; filename="resume.tex"'})
        path = DATA_DIR / "resumes" / row["file_path"]
        if not path.exists():
            raise HTTPException(404, "Saved file is missing")
        return FileResponse(path, filename=row["original_filename"])
