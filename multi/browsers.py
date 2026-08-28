"""A pool of real Chromes, one per port, each with its own profile.

Chrome locks its user-data-dir, so parallel instances cannot share a profile.
Each gets its own directory, which also keeps their cookies and search history
independent — the whole point of comparing what they see.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import config                                        # noqa: E402
from selenium import webdriver                       # noqa: E402
from selenium.webdriver.chrome.options import Options  # noqa: E402

BASE_PORT = int(os.environ.get("MULTI_BASE_PORT", "9322"))
PROFILE_ROOT = Path(os.environ.get(
    "MULTI_PROFILE_ROOT", Path.home() / ".chrome-multi-profiles"))


def _pages(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as r:
            return sum(t.get("type") == "page" for t in json.load(r))
    except (OSError, ValueError):
        return 0


def _ensure_page(port):
    if not _pages(port):
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/json/new?about:blank", method="PUT")
            urllib.request.urlopen(req, timeout=2).read()
        except OSError:
            return False
    return bool(_pages(port))


def launch(index, proxy="", fresh=False):
    """Start Chrome number `index` and return its debugger port."""
    port = BASE_PORT + index
    profile = PROFILE_ROOT / f"chrome-{index}"
    if fresh and profile.exists():
        shutil.rmtree(profile)
    profile.mkdir(parents=True, exist_ok=True)

    if _ensure_page(port):
        return port                                   # already running

    cmd = [config.CHROME_BIN, f"--remote-debugging-port={port}",
           f"--user-data-dir={profile}",
           "--no-first-run", "--no-default-browser-check",
           f"--window-position={80 * index},{60 * index}",
           "--window-size=1100,800"]
    if proxy:
        cmd.append(f"--proxy-server={proxy}")
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    for _ in range(40):
        if _ensure_page(port):
            return port
        time.sleep(0.5)
    raise RuntimeError(f"Chrome {index} did not come up on {port}")


def attach(port):
    """A driver bound to the Chrome on `port`. Adds no automation flags."""
    opts = Options()
    opts.debugger_address = f"127.0.0.1:{port}"
    driver = webdriver.Chrome(options=opts)
    driver.attached = True
    return driver


def shutdown(port):
    """Close the Chrome on `port`. Only for browsers this pool started.

    Chrome exposes no clean "quit" over the debugging port, so this falls back
    to killing the process that owns the port — which differs per platform.
    """
    try:                                   # closes the tabs, not the browser
        urllib.request.urlopen(
            f"http://127.0.0.1:{port}/json/close", timeout=2).read()
    except OSError:
        pass

    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
             "check": False}
    if sys.platform == "win32":
        # No pkill on Windows: find the pid holding the port, then kill it.
        found = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"(Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
             f"Where-Object {{ $_.CommandLine -like "
             f"'*remote-debugging-port={port}*' }}).ProcessId"],
            capture_output=True, text=True, check=False)
        for pid in found.stdout.split():
            if pid.strip().isdigit():
                subprocess.run(["taskkill", "/F", "/PID", pid.strip()], **quiet)
    else:
        subprocess.run(["pkill", "-f", f"remote-debugging-port={port}"], **quiet)
