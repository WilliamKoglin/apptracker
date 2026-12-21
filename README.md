# Internship Tracker

A local internship application tracker built with FastAPI, SQLite, React, and Vite.

## Setup

Install Python 3.10+ and Node.js 20.19+ or 22.12+ with npm. From the repository root run

```sh
python3 start.py
```

The first run creates a virtual environment and installs dependencies. Open [the tracker](http://127.0.0.1:5173). Press Ctrl+C to stop both servers. The API is available at [its local documentation page](http://127.0.0.1:8000/docs).

## Tracker

Add an application, pick or name a resume version, and save. Use the status cards to filter the list. Edit an application to change its status, or open History to view dated changes and their source. Deleting an application also deletes its history.

Data is stored in `tracker.db` in the repository root. The database and the future `resumes/` directory are gitignored. Resume versions currently contain names only. PDF management and statistics are planned for later milestones.

## Excel import and export

Use **Import Excel** to add applications from an `.xlsx` file. The first row must contain Company name (or Company), Role, Date applied, and Status. Source, Link, and Resume version are optional columns. Dates may be Excel dates or ISO dates such as `2026-10-03`. Supported statuses include Ghosted.

Imports append all rows, including duplicates, and create missing resume version names. Invalid rows stop the import before any applications are added. Each imported application receives one status event dated at import time with the source `spreadsheet`. The workbook does not provide earlier status events.

**Export Excel** downloads the seven columns above for all applications. Location, notes, and status history remain in the database and are outside this export format.
