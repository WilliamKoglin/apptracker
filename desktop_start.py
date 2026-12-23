"""Prepare the desktop dependencies and launch AppTracker."""
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / "bin/python"
FRONTEND = ROOT / "frontend"


def prepare(build=False):
    if sys.platform != "darwin":
        raise RuntimeError("AppTracker currently supports macOS only.")
    if not PYTHON.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    requirements = ROOT / "desktop" / ("build-requirements.txt" if build else "requirements.txt")
    marker = VENV / (".desktop-build-installed" if build else ".desktop-installed")
    inputs = [requirements, ROOT / "desktop/requirements.txt", ROOT / "backend/requirements.txt"]
    if not marker.exists() or any(path.stat().st_mtime > marker.stat().st_mtime for path in inputs):
        subprocess.run([str(PYTHON), "-m", "pip", "install", "-r", str(requirements)], check=True)
        marker.touch()
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("Install Node.js with npm before starting AppTracker.")
    modules = FRONTEND / "node_modules"
    lock = FRONTEND / "package-lock.json"
    npm_marker = modules / ".apptracker-installed"
    if not npm_marker.exists() or lock.stat().st_mtime > npm_marker.stat().st_mtime:
        subprocess.run([npm, "install"], cwd=FRONTEND, check=True)
        npm_marker.touch()
    subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)


if __name__ == "__main__":
    prepare()
    sys.exit(subprocess.call([str(PYTHON), str(ROOT / "desktop.py")], cwd=ROOT))
