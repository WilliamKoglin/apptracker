"""Build a desktop package on the current operating system."""
import os
import subprocess

from desktop_start import PYTHON, ROOT, prepare


if __name__ == "__main__":
    prepare(build=True)
    environment = os.environ.copy()
    environment["PYINSTALLER_CONFIG_DIR"] = str(ROOT / "build/pyinstaller-cache")
    subprocess.run([
        str(PYTHON), "-m", "PyInstaller", "--noconfirm", "--clean",
        "--windowed", "--name", "AppTracker",
        "--icon", str(ROOT / "desktop/assets/icon.icns"),
        "--specpath", str(ROOT / "build"),
        "--add-data", f"{ROOT / 'frontend/dist'}{os.pathsep}frontend/dist",
        "--collect-submodules", "uvicorn",
        "--collect-data", "webview",
        str(ROOT / "desktop.py"),
    ], cwd=ROOT, env=environment, check=True)
