"""Search backends. Each returns a list of {rank, title, link} for a query.

Two kinds:
  * Selenium engines drive a real browser (local, or a Docker Grid node).
  * The Google CSE engine uses the official JSON API — no browser.

Google challenges browsers Selenium launches itself, because those carry
--enable-automation and a blank profile. make_driver() therefore attaches to a
real Chrome when one is listening on CHROME_DEBUGGER, which clears the "unusual
traffic" interstitial. With no such Chrome it falls back to launching one, and
GoogleSelenium raises Blocked when Google challenges it. GoogleCSE needs no
browser at all.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

from selenium import webdriver
from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

import config

sys.path.insert(0, str(config.ROOT))          # human.py lives beside the flat scripts
from human import PAGE_PAUSE, READ_PAUSE, THINK_PAUSE, human_type, pause


class Blocked(Exception):
    """The engine refused to serve an automated client."""


def _page_count(address):
    """How many drivable page targets a debuggable Chrome currently has."""
    try:
        with urllib.request.urlopen(f"http://{address}/json/list", timeout=2) as r:
            return sum(t.get("type") == "page" for t in json.load(r))
    except (OSError, ValueError):
        return 0


def _debugger_live(address):
    """True if a Chrome on host:port answers on its debugging port."""
    try:
        urllib.request.urlopen(f"http://{address}/json/version", timeout=2).read()
        return True
    except OSError:
        return False


def _ensure_page(address):
    """Make sure a debuggable Chrome has a page, opening a blank tab if not.

    Ending a session closes the pages it drove, so a Chrome reused across runs
    is often left with none.
    """
    if not _debugger_live(address):
        return False
    if _page_count(address):
        return True
    try:
        req = urllib.request.Request(f"http://{address}/json/new?about:blank", method="PUT")
        urllib.request.urlopen(req, timeout=2).read()
    except OSError:
        return False
    return bool(_page_count(address))


def _start_chrome(address):
    """Launch a real Chrome with its debug port open, and wait for it.

    Without this, Selenium falls back to spawning its own Chrome, which carries
    --enable-automation and a blank profile — the exact thing Google blocks.
    """
    port = address.rpartition(":")[2]
    if not os.path.exists(config.CHROME_BIN):
        print(f"no Chrome at {config.CHROME_BIN} (set CHROME_BIN)")
        return False
    print(f"no Chrome on {address} — starting one")
    cmd = [config.CHROME_BIN, f"--remote-debugging-port={port}",
           f"--user-data-dir={config.CHROME_PROFILE}",
           "--no-first-run", "--no-default-browser-check"]
    if config.CHROME_PROXY:
        cmd.append(f"--proxy-server={config.CHROME_PROXY}")
        print(f"  via proxy {config.CHROME_PROXY}")
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(30):
        if _ensure_page(address):
            return True
        time.sleep(0.5)
    print("Chrome did not come up in time")
    return False


def _bring_to_front(driver):
    """Raise the window and make the tab the foreground one.

    A tab opened over CDP is not foregrounded, so the page renders nowhere:
    document.visibilityState stays "hidden" and outerWidth reads 0. The browser
    is running, it just cannot be seen.
    """
    try:
        driver.execute_cdp_cmd("Page.bringToFront", {})
    except Exception:
        pass                                   # not fatal; the search still runs
    if sys.platform == "darwin":
        subprocess.run(["open", "-a", config.CHROME_BIN.split(".app/")[0] + ".app"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def make_driver(headless=False):
    r"""A Grid node, an already-running Chrome, or one we launch ourselves.

    Attaching is what gets past Google: a Chrome started outside Selenium has no
    --enable-automation switch and keeps a real profile, so navigator.webdriver
    reads false. Start one with:

        Google\ Chrome --remote-debugging-port=9222 \
                       --user-data-dir="$HOME/chrome-selenium-profile"
    """
    opts = Options()
    if config.REMOTE_URL:
        opts.add_argument("--window-size=1920,1080")
        driver = webdriver.Remote(command_executor=config.REMOTE_URL, options=opts)
        driver.attached = False
        return driver

    if config.CHROME_DEBUGGER and (_ensure_page(config.CHROME_DEBUGGER)
                                   or _start_chrome(config.CHROME_DEBUGGER)):
        # Attaching ignores command-line arguments, so set none.
        opts.debugger_address = config.CHROME_DEBUGGER
        driver = webdriver.Chrome(options=opts)
        driver.attached = True
        if not headless:
            _bring_to_front(driver)
        return driver

    print("WARNING: falling back to a Selenium-launched Chrome. It carries\n"
          "         --enable-automation and a blank profile, so Google will\n"
          "         serve CAPTCHAs. Start a real one: ./start_chrome.sh")
    opts.add_argument("--window-size=1920,1080")
    if headless:
        opts.add_argument("--headless=new")
    driver = webdriver.Chrome(options=opts)
    driver.attached = False
    return driver


# Google ranks by location and ignores gl= for it. Overriding the browser's
# coordinates does move it, so long as the profile also grants geolocation.
CITIES = {
    "portage":    (42.2011, -85.5800, "America/Detroit"),
    "newyork":    (40.7128, -74.0060, "America/New_York"),
    "chicago":    (41.8781, -87.6298, "America/Chicago"),
    "losangeles": (34.0522, -118.2437, "America/Los_Angeles"),
    "london":     (51.5074, -0.1278, "Europe/London"),
}


def set_location(driver, city):
    """Point the browser at a city. Silently ignored by a Grid/remote driver."""
    if city not in CITIES:
        raise ValueError(f"unknown city {city!r}: pick from {sorted(CITIES)}")
    lat, lon, tz = CITIES[city]
    try:
        driver.execute_cdp_cmd("Browser.grantPermissions", {
            "origin": "https://www.google.com", "permissions": ["geolocation"]})
        driver.execute_cdp_cmd("Emulation.setGeolocationOverride", {
            "latitude": lat, "longitude": lon, "accuracy": 50})
        driver.execute_cdp_cmd("Emulation.setTimezoneOverride", {"timezoneId": tz})
    except Exception as e:                       # remote drivers have no CDP
        print(f"could not set location: {type(e).__name__}")
        return False
    return True


def close_driver(driver):
    """Quit only a browser we launched — an attached one is the user's."""
    if driver and not getattr(driver, "attached", False):
        driver.quit()


def _search_box(wait):
    """Wait for a usable search box, retrying while the page re-mounts it.

    Google swaps the box node shortly after load, so a reference can go stale
    between being found and being checked.
    """
    last = None
    for _ in range(5):
        try:
            return wait.until(EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "textarea[name=q], input[name=q]")))
        except (StaleElementReferenceException, AttributeError) as e:
            last = e
            time.sleep(0.5)
    raise Blocked(f"search box never settled ({type(last).__name__})")


class DuckDuckGo:
    """Serves automated clients, so this runs unattended."""

    name = "duckduckgo"

    def __init__(self, driver):
        self.driver = driver
        self.wait = WebDriverWait(driver, 20)

    def search(self, keyword, loc):
        region = loc.get("ddg", "us-en")
        self.driver.get(f"https://duckduckgo.com/?kl={region}")

        box = _search_box(self.wait)
        box.click()
        box.send_keys(keyword)
        box.send_keys(Keys.RETURN)

        self.wait.until(EC.presence_of_element_located(
            (By.CSS_SELECTOR, "[data-testid='result-title-a']")))
        links = self.driver.find_elements(By.CSS_SELECTOR, "[data-testid='result-title-a']")
        return [{"rank": i, "title": a.text, "link": a.get_attribute("href")}
                for i, a in enumerate(links[:config.TOP_N], 1)]


class GoogleSelenium:
    """Works against an attached Chrome. A Chrome that Selenium launched
    itself usually gets a CAPTCHA instead — see make_driver()."""

    name = "google"

    def __init__(self, driver, by_url=False, use_gl=None):
        self.driver = driver
        self.wait = WebDriverWait(driver, 20)
        self.by_url = by_url
        self.use_gl = config.USE_GL if use_gl is None else use_gl

    def _submit_by_url(self, keyword, loc):
        """Go straight to the results URL.

        Typing needs a foreground window: a background Chrome sits at
        visibilityState "hidden" and Google's box ignores the keystrokes. Only
        one window can be foreground, so parallel browsers must use this path.
        """
        from urllib.parse import urlencode
        # gl= is off by default: it does not move Google's ranking location
        # (the geolocation override does that) and it triggers the "unusual
        # traffic" CAPTCHA on a profile's first request. USE_GL=1 sends it.
        params = {"q": keyword, "hl": loc.get("hl", "en"), "pws": "0"}
        if self.use_gl:
            params["gl"] = loc.get("gl", "us")
        q = urlencode(params)
        self.driver.get(f"https://www.google.com/search?{q}")

    def search(self, keyword, loc):
        if self.by_url:
            self._submit_by_url(keyword, loc)
            return self._collect()

        home = f"https://www.google.com/?hl={loc.get('hl','en')}"
        if self.use_gl:
            home += f"&gl={loc.get('gl','us')}"
        self.driver.get(home)
        pause(PAGE_PAUSE)

        box = _search_box(self.wait)
        box.click()
        pause(0.4, 0.9)          # let Google finish swapping the box in
        human_type(box, keyword)

        # Check what the box really holds before searching. An empty box means the
        # keystrokes went to a node Google replaced mid-type, so retype into a
        # fresh one; interleaved text means a second WebDriver session is
        # attached, and Google answers that mangled query with plausible results.
        typed = box.get_attribute("value")
        for _ in range(3):
            if typed == keyword:
                break
            # Google re-mounts the box during load and drops the keystrokes sent
            # so far, which shows up as an empty box or a truncated query.
            box = _search_box(self.wait)
            box.click()
            self.driver.execute_script(
                "arguments[0].value = ''; arguments[0].focus()", box)
            pause(0.3, 0.7)
            human_type(box, keyword)
            typed = box.get_attribute("value")
        if typed != keyword:
            raise Blocked(f"search box holds {typed!r}, not the keyword"
                          + (" — another WebDriver session may be attached"
                             if typed else " — keystrokes are not registering"))
        pause(THINK_PAUSE)
        box.send_keys(Keys.RETURN)

        return self._collect()

    def _collect(self):
        self.wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, "#search")
                        or "/sorry/" in d.current_url
                        or "Error 403" in d.title)
        if "/sorry/" in self.driver.current_url:
            raise Blocked("Google served its 'unusual traffic' CAPTCHA")
        if "Error 403" in self.driver.title:
            raise Blocked("Google returned 403 Forbidden — rate limited, wait it out")
        pause(READ_PAUSE)

        # ":has()" comes back empty on some Google layouts, so walk up from each
        # heading to its enclosing link instead.
        out = []
        for i, h3 in enumerate(
                self.driver.find_elements(By.CSS_SELECTOR, "#search h3")[:config.TOP_N], 1):
            if not h3.text:
                continue
            link = self.driver.execute_script(
                "return arguments[0].closest('a')?.href || ''", h3)
            out.append({"rank": i, "title": h3.text, "link": link})
        return out


class GoogleCSE:
    """Google's Custom Search JSON API. No browser, no challenge.

    Needs GOOGLE_API_KEY (and GOOGLE_CSE_ID). Free tier is 100 queries/day.
    """

    name = "google_cse"
    ENDPOINT = "https://www.googleapis.com/customsearch/v1"

    def __init__(self, driver=None):
        if not config.GOOGLE_API_KEY:
            raise Blocked("GOOGLE_API_KEY is not set — put it in .env")

    def search(self, keyword, loc):
        import json
        import urllib.error
        import urllib.parse
        import urllib.request

        params = urllib.parse.urlencode({
            "key": config.GOOGLE_API_KEY,
            "cx": config.GOOGLE_CSE_ID,
            "q": keyword,
            "num": min(config.TOP_N, 10),
            "gl": loc.get("gl", "us"),
            "hl": loc.get("hl", "en"),
        })
        try:
            with urllib.request.urlopen(f"{self.ENDPOINT}?{params}", timeout=30) as r:
                data = json.load(r)
        except urllib.error.HTTPError as e:
            detail = json.loads(e.read() or b"{}").get("error", {}).get("message", "")
            raise Blocked(f"HTTP {e.code}: {detail[:120]}") from e

        return [{"rank": i, "title": it.get("title", ""), "link": it.get("link", "")}
                for i, it in enumerate(data.get("items", []), 1)]


ENGINES = {"duckduckgo": DuckDuckGo, "google": GoogleSelenium, "google_cse": GoogleCSE}
NEEDS_BROWSER = {"duckduckgo", "google"}
