"""Run one keyword through several real Chromes at once, and diff what they saw.

Five browsers searching the same term return five copies of the same SERP if
Google treats them identically — so the interesting output is not the results
themselves, it is where they disagree. Personalisation, geolocation and a
profile's own history all move positions around.

    python3 multi/multi_search.py "managed hosting services"
    python3 multi/multi_search.py "robotics as a service" --count 3 --city newyork
    python3 multi/multi_search.py "hosted it services" --fresh --stagger 4

Concurrency is the thing Google notices. --stagger spreads the launches out;
--count 5 with no stagger, on one IP, will usually earn a CAPTCHA.
"""
import argparse
import concurrent.futures as cf
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import browsers                                       # noqa: E402
import config                                         # noqa: E402
import engines                                        # noqa: E402


def one_browser(index, keyword, city, stagger, proxy, fresh, t0):
    """Search in Chrome `index`. Returns (index, rows, error, began, ended).

    `began` and `ended` are seconds since the run started, so the caller can
    show what actually overlapped rather than assuming it did.
    """
    time.sleep(index * stagger)
    port = driver = None
    began = ended = 0.0
    try:
        port = browsers.launch(index, proxy=proxy, fresh=fresh)
        driver = browsers.attach(port)
        if city:
            engines.set_location(driver, city)
        began = time.time() - t0
        # by_url, not typing: only one window can hold focus, and a hidden
        # Chrome ignores keystrokes — which is what breaks parallel typing.
        rows = engines.GoogleSelenium(driver, by_url=True).search(
            keyword, config.locations().get("us", {}))
        ended = time.time() - t0
        return index, rows, None, began, ended
    except engines.Blocked as e:
        return index, [], f"blocked: {e}", began, time.time() - t0
    except Exception as e:
        return (index, [], f"{type(e).__name__}: {str(e).splitlines()[0][:70]}",
                began, time.time() - t0)
    finally:
        if driver is not None:
            try:
                driver.quit()          # ends the session, leaves Chrome running
            except Exception:
                pass


def report(keyword, results):
    """Print each browser's top results, then where they disagree."""
    ok = {i: rows for i, rows, err, _, _ in results if rows}

    # Show the search windows as a bar chart, so overlap is visible rather
    # than assumed. Each cell is one second.
    span = max((e for *_, e in results), default=1) or 1
    scale = max(1.0, span / 50)
    print("  browser  timeline (each cell ~%.1fs)" % scale)
    for i, rows, err, began, ended in results:
        pad = " " * int(began / scale)
        bar = "#" * max(1, int((ended - began) / scale))
        note = err if err else f"{len(rows)} results"
        print(f"  chrome {i}  {pad}{bar}  {began:5.1f}-{ended:5.1f}s  {note}")

    windows = [(b, e) for _, rows, err, b, e in results if rows]
    if len(windows) > 1:
        latest_start = max(b for b, _ in windows)
        earliest_end = min(e for _, e in windows)
        overlap = earliest_end - latest_start
        print(f"\n  all {len(windows)} searching at once for "
              f"{overlap:.1f}s" if overlap > 0 else
              f"\n  no moment when all {len(windows)} were searching together")

    if len(ok) < 2:
        print("\nNeed at least two successful browsers to compare.")
        return

    print(f"\n--- agreement across {len(ok)} browsers: {keyword!r} ---")
    depth = min(len(r) for r in ok.values())
    disagreements = 0
    for rank in range(depth):
        titles = {i: rows[rank]["title"] for i, rows in ok.items()}
        unique = set(titles.values())
        if len(unique) == 1:
            print(f"  {rank + 1:2}. same everywhere   {next(iter(unique))[:52]}")
        else:
            disagreements += 1
            print(f"  {rank + 1:2}. DIFFERS")
            for i, t in sorted(titles.items()):
                print(f"        chrome {i}: {t[:52]}")

    print(f"\ncompared top {depth}: {depth - disagreements} identical, "
          f"{disagreements} differ")
    if not disagreements:
        print("Every browser saw the same ranking — no personalisation detected\n"
              "for this keyword, so extra browsers add no extra data.")


def main():
    ap = argparse.ArgumentParser(description="one keyword, several browsers, diffed")
    ap.add_argument("keyword", nargs="+")
    ap.add_argument("--count", type=int, default=5, help="how many Chromes (default 5)")
    ap.add_argument("--city", default=config.GEO_CITY or "portage")
    ap.add_argument("--stagger", type=float, default=2.0,
                    help="seconds between launches; 0 is fully simultaneous")
    ap.add_argument("--proxy", default=config.CHROME_PROXY)
    ap.add_argument("--fresh", action="store_true", help="wipe the profiles first")
    ap.add_argument("--close", action="store_true", help="shut the browsers afterwards")
    args = ap.parse_args()
    keyword = " ".join(args.keyword)

    print(f"keyword : {keyword!r}")
    print(f"browsers: {args.count}  city: {args.city}  stagger: {args.stagger}s"
          f"{'  proxy: ' + args.proxy if args.proxy else ''}\n")

    with cf.ThreadPoolExecutor(max_workers=args.count) as ex:
        t0 = time.time()
        futures = [ex.submit(one_browser, i, keyword, args.city,
                             args.stagger, args.proxy, args.fresh, t0)
                   for i in range(args.count)]
        results = sorted((f.result() for f in cf.as_completed(futures)))

    report(keyword, results)

    if args.close:
        for i in range(args.count):
            browsers.shutdown(browsers.BASE_PORT + i)
        print("\nbrowsers closed")
    else:
        print(f"\nbrowsers left running on ports "
              f"{browsers.BASE_PORT}-{browsers.BASE_PORT + args.count - 1} "
              f"(--close to shut them)")


if __name__ == "__main__":
    main()
