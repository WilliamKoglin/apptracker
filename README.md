# AppTracker

Track internship applications, resumes, and progress on your own computer.

For features and behavior, see [DESCRIPTION.md](DESCRIPTION.md).

## Use the desktop app

If you have a packaged copy, open `AppTracker.app` on your Mac. Python and Node.js are not needed for a compatible package.

- **macOS** — Open `AppTracker.app`. To keep it in the Dock, move it to Applications, open it, then right-click its Dock icon and select **Options → Keep in Dock**.

The package must match your operating system and processor architecture. Close the app window when finished. Progress is saved locally.

## Run from source

Install Python 3.10+ and Node.js 20.19+ or 22.12+ with npm. From the repository root run

```sh
python3 desktop_start.py
```

The first launch installs dependencies and builds the interface. Later launches reuse installed dependencies and rebuild the interface.

## Build a desktop package

On a Mac, run

```sh
python3 build_desktop.py
```

The output is in `dist/`.

- **macOS** — `dist/AppTracker.app`

Build separately for Apple Silicon and Intel Macs. Test each package on its target architecture before sharing.

The desktop icon is stored in `desktop/assets/`. On macOS, run `python3 desktop/create_icons.py` after replacing `icon.png` to regenerate the packaged icons.

## Where data is stored

Source launches use `tracker.db` and `resumes/` in the repository. Packaged apps use the current user's application data directory.

- macOS — `~/Library/Application Support/AppTracker`

To transfer existing progress, close the app and copy `tracker.db` and `resumes/` into the destination directory. Back up any existing destination data first. Set `APPTRACKER_DATA_DIR` to choose a different location.

## Web development

To run the browser version, use

```sh
python3 start.py
```

Open [AppTracker](http://127.0.0.1:5173). Press Ctrl+C to stop both servers. The [API documentation](http://127.0.0.1:8000/docs) is available while the backend runs.

## Run tests

After setting up the source environment, run

```sh
.venv/bin/python -m unittest discover -s tests -v
```
