"""One-time setup. Works on macOS, Windows and Linux.

    python setup.py
"""
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = Path(os.environ.get("VENV", Path.home() / ".venvs/impression-automation"))


def main():
    # A FAT volume (e.g. /Volumes/MONEY) makes macOS write ._ sidecar files that
    # pip crashes on parsing as package metadata, so the venv lives in $HOME.
    if str(VENV).startswith("/Volumes"):
        sys.exit("VENV must not be on /Volumes — a FAT drive breaks pip")

    if not VENV.exists():
        print(f"creating venv at {VENV}")
        venv.create(VENV, with_pip=True)

    py = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.check_call([str(py), "-m", "pip", "install", "--quiet",
                           "--upgrade", "pip"])
    subprocess.check_call([str(py), "-m", "pip", "install", "--quiet",
                           "-r", str(ROOT / "requirements.txt")])
    print("deps installed")

    env = ROOT / ".env"
    if not env.exists():
        env.write_text("TARGET_DOMAIN=\nGEO_CITY=portage\nTOP_N=10\n", encoding="utf-8")
        print("wrote .env — set TARGET_DOMAIN")

    sys.path.insert(0, str(ROOT / "src"))
    import config
    print(f"Chrome: {config.CHROME_BIN}"
          + ("" if Path(config.CHROME_BIN).exists() else "   <- NOT FOUND, set CHROME_BIN"))

    activate = VENV / ("Scripts\\activate" if os.name == "nt" else "bin/activate")
    print(f"\ndone.  next:  python run.py check")
    print(f"activate venv: {activate}")


if __name__ == "__main__":
    main()
