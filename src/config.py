"""Settings and keyword/location loading."""
import csv
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path=ROOT / ".env"):
    """Read KEY=value lines from .env into os.environ (real env wins)."""
    if not Path(path).exists():
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("'\""))


load_dotenv()

TARGET_DOMAIN = os.environ.get("TARGET_DOMAIN", "")
REMOTE_URL = os.environ.get("SELENIUM_REMOTE_URL", "")   # e.g. http://localhost:4444
CHROME_DEBUGGER = os.environ.get("CHROME_DEBUGGER_ADDRESS", "127.0.0.1:9222")
                                                         # a real Chrome to attach to
DATABASE_URL = os.environ.get("DATABASE_URL", "")        # unset -> CSV only
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY", "")
GOOGLE_CSE_ID = os.environ.get("GOOGLE_CSE_ID", "f68086cbe7d5747a3")
TOP_N = int(os.environ.get("TOP_N", "10"))
GEO_CITY = os.environ.get("GEO_CITY", "")     # e.g. portage — see engines.CITIES
CHROME_PROFILE = os.environ.get(
    "CHROME_PROFILE", str(Path.home() / "chrome-selenium-profile"))
CHROME_PROXY = os.environ.get("CHROME_PROXY", "")   # http://user:pass@host:port

# gl= in the search URL. Off by default: it does not change where Google
# ranks from, and it triggers the CAPTCHA on a profile's first request.
# USE_GL=1 sends it anyway.
USE_GL = os.environ.get("USE_GL", "").lower() in ("1", "true", "yes")


def _find_chrome():
    """Locate Chrome on macOS, Windows or Linux."""
    if os.environ.get("CHROME_BIN"):
        return os.environ["CHROME_BIN"]

    if sys.platform == "darwin":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            str(Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        ]
    elif sys.platform == "win32":
        candidates = [
            os.path.join(base, r"Google\Chrome\Application\chrome.exe")
            for base in filter(None, (os.environ.get("PROGRAMFILES"),
                                      os.environ.get("PROGRAMFILES(X86)"),
                                      os.environ.get("LOCALAPPDATA")))
        ]
    else:
        candidates = ["/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
                      "/usr/bin/chromium", "/usr/bin/chromium-browser"]

    for path in candidates:
        if os.path.exists(path):
            return path
    found = shutil.which("chrome") or shutil.which("google-chrome")
    return found or (candidates[0] if candidates else "")


CHROME_BIN = _find_chrome()


def locations():
    return json.loads((ROOT / "config" / "locations.json").read_text())


def keywords(path=ROOT / "keywords.csv"):
    """Yield (keyword, location_code) pairs."""
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            kw = (row.get("keyword") or "").strip()
            if kw:
                yield kw, (row.get("location") or "us").strip()
