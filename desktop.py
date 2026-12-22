"""Launch the tracker in a desktop window."""
import os
from pathlib import Path
import socket
import sys
import threading
import time


def user_data_directory():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "AppTracker"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/AppTracker"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "AppTracker"


def main():
    import uvicorn
    import webview
    from fastapi.staticfiles import StaticFiles

    if getattr(sys, "frozen", False):
        data_dir = Path(os.environ.get("APPTRACKER_DATA_DIR", user_data_directory()))
        data_dir.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("APPTRACKER_DATA_DIR", str(data_dir))
        resources = Path(sys._MEIPASS)
    else:
        resources = Path(__file__).resolve().parent
        if "APPTRACKER_DATA_DIR" in os.environ:
            Path(os.environ["APPTRACKER_DATA_DIR"]).mkdir(parents=True, exist_ok=True)

    # Import after selecting the data directory.
    from backend.main import app

    frontend = resources / "frontend/dist"
    if not (frontend / "index.html").is_file():
        raise RuntimeError("Desktop interface is missing. Run python3 desktop_start.py first.")
    app.mount("/", StaticFiles(directory=frontend, html=True), name="desktop-ui")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(
            app, host="127.0.0.1", port=port, loop="asyncio", http="h11",
            ws="none", log_config=None, access_log=False,
        ))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                if not worker.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("AppTracker could not start its local backend.")
                time.sleep(0.05)
            if "--check" in sys.argv:
                from urllib.request import urlopen

                with urlopen(f"http://127.0.0.1:{port}/", timeout=5) as response:
                    if b"AppTracker" not in response.read():
                        raise RuntimeError("Desktop interface did not load.")
                with urlopen(f"http://127.0.0.1:{port}/api/applications", timeout=5) as response:
                    if response.status != 200:
                        raise RuntimeError("Desktop API did not respond.")
                return
            if sys.platform == "darwin" and not getattr(sys, "frozen", False):
                from AppKit import NSApplication, NSImage

                image = NSImage.alloc().initWithContentsOfFile_(str(resources / "desktop/assets/icon-rounded.png"))
                NSApplication.sharedApplication().setApplicationIconImage_(image)
            webview.settings["ALLOW_DOWNLOADS"] = True
            webview.create_window("AppTracker", f"http://127.0.0.1:{port}",
                                  width=1200, height=850, min_size=(800, 600))
            webview.start()
        finally:
            server.should_exit = True
            worker.join(timeout=10)


if __name__ == "__main__":
    main()
