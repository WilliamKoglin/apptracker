"""Set up dependencies if needed and start the local development servers."""
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / "bin/python"
FRONTEND = ROOT / "frontend"


def main():
    if sys.platform != "darwin":
        raise RuntimeError("AppTracker currently supports macOS only.")
    if not PYTHON.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    marker = VENV / ".tracker-installed"
    requirements = ROOT / "backend/requirements.txt"
    if not marker.exists() or marker.stat().st_mtime < requirements.stat().st_mtime:
        subprocess.run([str(PYTHON), "-m", "pip", "install", "-r", str(requirements)], check=True)
        marker.touch()
    if not (FRONTEND / "node_modules").exists():
        subprocess.run(["npm", "install"], cwd=FRONTEND, check=True)
    backend = subprocess.Popen([str(PYTHON), "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000"], cwd=ROOT)
    frontend = None
    try:
        frontend = subprocess.Popen(["npm", "run", "dev"], cwd=FRONTEND)
        print("Open http://127.0.0.1:5173 (Ctrl+C to stop)", flush=True)
        while backend.poll() is None and frontend.poll() is None:
            time.sleep(0.5)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for process in (frontend, backend):
            if process and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()


if __name__ == "__main__":
    sys.exit(main())
