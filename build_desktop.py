"""Build a desktop package on the current operating system."""
import os
import subprocess
import sys

from desktop_start import PYTHON, ROOT, prepare


if __name__ == "__main__":
    prepare(build=True)
    environment = os.environ.copy()
    environment["PYINSTALLER_CONFIG_DIR"] = str(ROOT / "build/pyinstaller-cache")
    icon = None
    if sys.platform == "darwin":
        icon = ROOT / "desktop/assets/icon.icns"
    elif sys.platform == "win32":
        icon = ROOT / "desktop/assets/icon.ico"
    icon_options = ["--icon", str(icon)] if icon else []
    subprocess.run([
        str(PYTHON), "-m", "PyInstaller", "--noconfirm", "--clean",
        "--windowed", "--name", "AppTracker",
        *icon_options,
        "--specpath", str(ROOT / "build"),
        "--add-data", f"{ROOT / 'frontend/dist'}{os.pathsep}frontend/dist",
        "--collect-submodules", "uvicorn",
        "--collect-data", "webview",
        str(ROOT / "desktop.py"),
    ], cwd=ROOT, env=environment, check=True)
