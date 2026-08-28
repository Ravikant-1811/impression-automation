"""Search Google as if from a US location, using the attached real Chrome.

Google ranks by location, and neither gl= nor uule= moves it. What does work is
granting the browser profile a geolocation permission and overriding the
coordinates over CDP, which Google then stores against the profile.

    ./start_chrome.sh                       # once, if Chrome is not up
    python3 us_search.py "managed hosting services"
    python3 us_search.py --check            # verify location only

Cities: --city portage|newyork|chicago|losangeles  (default portage)
"""
import argparse
import sys
import time

sys.path.insert(0, "src")
import engines
from selenium.webdriver.common.by import By

CITIES = {
    "portage":     (42.2011, -85.5800, "America/Detroit",  "Portage, Michigan"),
    "newyork":     (40.7128, -74.0060, "America/New_York", "New York, New York"),
    "chicago":     (41.8781, -87.6298, "America/Chicago",  "Chicago, Illinois"),
    "losangeles":  (34.0522, -118.2437, "America/Los_Angeles", "Los Angeles, California"),
}


def set_location(driver, city):
    lat, lon, tz, label = CITIES[city]
    driver.execute_cdp_cmd("Browser.grantPermissions", {
        "origin": "https://www.google.com", "permissions": ["geolocation"]})
    driver.execute_cdp_cmd("Emulation.setGeolocationOverride", {
        "latitude": lat, "longitude": lon, "accuracy": 50})
    driver.execute_cdp_cmd("Emulation.setTimezoneOverride", {"timezoneId": tz})
    print(f"location -> {label}  ({lat}, {lon}, {tz})")


def blocked(driver):
    """Google's rate limit and CAPTCHA pages, which look like empty results."""
    body = driver.find_element(By.TAG_NAME, "body").text
    if "unusual traffic" in body or "/sorry/" in driver.current_url:
        return "CAPTCHA — 'unusual traffic'. The profile is rate limited; wait it out."
    if "Error 403" in driver.title or "That’s an error" in body:
        return "403 Forbidden — rate limited. Wait before retrying."
    return None


def wait_ready(driver, timeout=20):
    """Wait until results render, Google blocks us, or the clock runs out.

    A fixed sleep races the page: Google often paints the header seconds before
    the results, and scraping early looks exactly like a zero-result SERP.
    """
    end = time.time() + timeout
    while time.time() < end:
        why = blocked(driver)
        if why:
            return why
        if driver.execute_script(
                "return document.querySelectorAll('#search a:has(h3), #rso a:has(h3)').length"):
            return None
        time.sleep(0.5)
    return None


def results(driver):
    """Titles plus the domain Google displays, which survives its goto? wrapper."""
    return driver.execute_script("""
      const seen = new Set(); const out = [];
      for (const a of document.querySelectorAll('#search a:has(h3), #rso a:has(h3)')) {
        const h = a.querySelector('h3'); if (!h || !h.innerText) continue;
        if (seen.has(h.innerText)) continue; seen.add(h.innerText);
        const box = a.closest('div[data-hveid]') || a.parentElement;
        const cite = box && box.querySelector('cite');
        out.push({title: h.innerText,
                  shown: cite ? cite.innerText.replace(/^https?:\\/\\//,'').split(/[\\s\u203a\\/]/)[0] : '',
                  href : a.href});
      }
      return out;""")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("keyword", nargs="*", help="what to search for")
    ap.add_argument("--city", default="portage", choices=sorted(CITIES))
    ap.add_argument("--check", action="store_true",
                    help="only verify the location took, do not search")
    args = ap.parse_args()
    keyword = " ".join(args.keyword)
    if not keyword and not args.check:
        ap.error("give a keyword, or use --check")

    driver = engines.make_driver()
    try:
        set_location(driver, args.city)

        # A local-intent query is the honest test: it fails visibly if the
        # location did not take, unlike the footer, which lies.
        driver.get("https://www.google.com/search?q=pizza+near+me&hl=en&pws=0")
        why = wait_ready(driver)
        if why:
            sys.exit(f"\n{why}")
        probe = driver.find_element(By.TAG_NAME, "body").text
        state = CITIES[args.city][3].split(", ")[-1]
        print(f"location check      : {state} mentioned in 'pizza near me' -> "
              f"{state.lower() in probe.lower()}")

        if args.check:
            return
        # gl= triggers the CAPTCHA and does not affect ranking location.
        driver.get(f"https://www.google.com/search?q={keyword.replace(' ', '+')}"
                   f"&hl=en&pws=0")
        why = wait_ready(driver)
        if why:
            sys.exit(f"\n{why}")

        rows = results(driver)
        print(f"\nsearched: {keyword}   ({len(rows)} results)")
        for i, r in enumerate(rows[:10], 1):
            print(f"  {i:2}. {r['title'][:55]}")
            if r["shown"]:
                print(f"      {r['shown'][:60]}")
    finally:
        engines.close_driver(driver)


if __name__ == "__main__":
    main()
