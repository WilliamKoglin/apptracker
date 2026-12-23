# AppTracker

AppTracker is a standalone internship application tracker for students. It brings application history, resume versions, and progress statistics together in a local desktop window. The same interface can also run in a browser during development.

The app uses React and Vite for its interface, FastAPI for its backend, SQLite for storage, and pywebview for the desktop window.

## Tracker

Add an application, pick or name a resume version, and save. Use the status cards to filter the list. Click a field to edit it directly. Text and date changes save when you press Enter or leave the field. Press Escape to cancel. Status and resume dropdowns save on selection. Open Details to edit the link and notes, and History to view dated changes and their source.

Use the row checkboxes to select applications. The header checkbox selects the currently shown rows, and Select all applications includes rows hidden by filters. Delete selected asks for confirmation and removes the selected applications and their histories.

## Resumes

Open **Resumes** to save a named LaTeX version or drop a PDF or .tex file. Download saved versions from the versions list. Use Edit to rename a version or replace its content with pasted LaTeX, a PDF, or a .tex file. Associated applications retain the version and show its updated name.

Delete removes the saved version and clears its selection on associated applications. The applications and their status histories remain.

Use **Project library** to enter project names, dates, tech stacks, and bullet points. Leave the end blank for Present. Bullets are escaped as plain text by default. Enable **Bullets contain LaTeX formatting** to preserve your own LaTeX commands.

In **LaTeX builder**, select and order projects, generate the Jake’s template section, then copy it or save it as a named version. The output expects the template’s resume macros to be defined in your LaTeX document. The app does not compile LaTeX or generate a full PDF.

## Ghosted status

Once each server startup, Applied entries at least 30 calendar days old with no recorded OA, Interview, Offer, or Rejected event change to Ghosted. The transition is recorded with the source `startup`. The check does not run continuously.

## Statistics

The default **Home** dashboard includes a yearly application calendar, current and longest streaks, a cumulative timeline, a funnel, and a two-resume comparison. Calendar colors range from 40% to 100% red for 1–10 applications, silver for 11–19, and gold for 20 or more. Hover or focus a day to see its count.

The timeline uses application dates for submissions and the first recorded status date for each milestone. The funnel counts stages independently because applications can skip stages. A current streak may end today or yesterday.

Open **Statistics** for overall and per-resume rates and raw counts. Each rate divides the number of applications that reached the milestone by all applications in that group. Response includes OA, Interview, Offer, and Rejected. Automatic confirmations, withdrawals, and Ghosted do not count on their own. Earlier recorded milestones remain counted after a status change. Imported rows contain only the status supplied in the spreadsheet.

## Excel import and export

Use **Import Excel** to add applications from an `.xlsx` file. The first row must contain Company name (or Company), Role, Date applied, and Status. Source, Link, and Resume version are optional columns. Dates may be Excel dates or ISO dates such as `2026-10-03`. Supported statuses include Ghosted.

Imports append all rows, including duplicates, and create missing resume version names. Invalid rows stop the import before any applications are added. Each imported application receives one status event dated at import time with the source `spreadsheet`. The workbook does not provide earlier status events.

**Export Excel** downloads the seven columns above for all applications. Location, notes, and status history remain in the database and are outside this export format.
