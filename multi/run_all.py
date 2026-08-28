"""Open N Chromes once, then walk every keyword through all of them at once.

The browsers are launched and attached up front and stay open for the whole
run. Each press of Enter fires the next keyword in every browser
simultaneously, so all N hit Google at the same moment.

    python3 multi/run_all.py                    # 4 browsers, keywords.csv
    python3 multi/run_all.py --count 5 --city newyork
    python3 multi/run_all.py --delay 5          # auto-advance instead of Enter

Without a terminal (piped, or run by another program) it auto-advances using
--delay, so the same script works unattended.
"""
import argparse
import concurrent.futures as cf
import csv
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import browsers                                       # noqa: E402
import config                                         # noqa: E402
import engines                                        # noqa: E402

OUT = ROOT / "data" / "multi-results.csv"
FIELDS = ["timestamp", "keyword", "location", "browser", "rank", "title", "link"]


def open_all(count, city, proxy, fresh):
    """Launch every browser and attach to it. Returns {index: driver}."""
    print(f"opening {count} Chromes …")
    drivers = {}
    for i in range(count):
        port = browsers.launch(i, proxy=proxy, fresh=fresh)
        drivers[i] = browsers.attach(port)
        if city:
            engines.set_location(drivers[i], city)
        print(f"  chrome {i}  port {port}  ready")
    return drivers


def search_one(index, driver, keyword, loc, t0):
    """One browser, one keyword. Returns (index, rows, error, began, ended)."""
    began = time.time() - t0
    try:
        rows = engines.GoogleSelenium(driver, by_url=True).search(keyword, loc)
        return index, rows, None, began, time.time() - t0
    except engines.Blocked as e:
        return index, [], f"blocked: {e}", began, time.time() - t0
    except Exception as e:
        return (index, [], f"{type(e).__name__}: {str(e).splitlines()[0][:60]}",
                began, time.time() - t0)


def fire(drivers, keyword, loc):
    """Every browser searches `keyword` at the same moment."""
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=len(drivers)) as ex:
        futures = [ex.submit(search_one, i, d, keyword, loc, t0)
                   for i, d in drivers.items()]
        return sorted(f.result() for f in cf.as_completed(futures))


def summarise(results):
    """One line per browser, plus how far the rankings agreed."""
    for i, rows, err, began, ended in results:
        state = err if err else f"{len(rows)} results"
        print(f"    chrome {i}  {began:4.1f}-{ended:4.1f}s  {state}")

    windows = [(b, e) for _, rows, err, b, e in results if rows]
    if len(windows) > 1:
        overlap = min(e for _, e in windows) - max(b for b, _ in windows)
        print(f"    all {len(windows)} in flight together for {max(0, overlap):.1f}s")

    ok = {i: rows for i, rows, err, _, _ in results if rows}
    if len(ok) < 2:
        return None
    depth = min(len(r) for r in ok.values())
    same = sum(len({rows[r]["title"] for rows in ok.values()}) == 1
               for r in range(depth))
    print(f"    top {depth}: {same} identical, {depth - same} differ")
    return same, depth


def main():
    ap = argparse.ArgumentParser(description="every keyword, every browser, at once")
    ap.add_argument("--count", type=int, default=4)
    ap.add_argument("--city", default=config.GEO_CITY or "portage")
    ap.add_argument("--keywords", default=None, help="CSV (default keywords.csv)")
    ap.add_argument("--delay", type=float, default=4.0,
                    help="seconds between keywords when not interactive")
    ap.add_argument("--proxy", default=config.CHROME_PROXY)
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--close", action="store_true", help="shut the browsers at the end")
    args = ap.parse_args()

    tasks = list(config.keywords(args.keywords) if args.keywords else config.keywords())
    if not tasks:
        sys.exit("no keywords found")
    locations = config.locations()

    drivers = open_all(args.count, args.city, args.proxy, args.fresh)
    interactive = sys.stdin.isatty()
    print(f"\n{len(drivers)} browsers open, {len(tasks)} keywords, city={args.city}")
    print("press Enter to search the next keyword in all of them"
          if interactive else f"auto-advancing every {args.delay}s")

    OUT.parent.mkdir(exist_ok=True)
    new_file = not OUT.exists()
    agree = blocked = 0
    with open(OUT, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()

        for n, (keyword, loc_code) in enumerate(tasks, 1):
            if interactive:
                try:
                    input(f"\n[{n}/{len(tasks)}] Enter to search {keyword!r} … ")
                except EOFError:
                    interactive = False
            if not interactive:
                print(f"\n[{n}/{len(tasks)}] {keyword!r}")
                time.sleep(args.delay)

            results = fire(drivers, keyword, locations.get(loc_code, {}))
            stamp = datetime.now(timezone.utc).isoformat()
            for i, rows, err, _, _ in results:
                blocked += bool(err)
                for r in rows:
                    w.writerow({"timestamp": stamp, "keyword": keyword,
                                "location": loc_code, "browser": i,
                                "rank": r["rank"], "title": r["title"],
                                "link": r["link"]})
            f.flush()
            got = summarise(results)
            agree += bool(got and got[0] == got[1])

    print(f"\nkeywords={len(tasks)}  browsers={len(drivers)}  "
          f"failed_searches={blocked}  fully_identical={agree}/{len(tasks)}")
    print(f"csv -> {OUT}")

    if args.close:
        for i in range(args.count):
            browsers.shutdown(browsers.BASE_PORT + i)
        print("browsers closed")
    else:
        print("browsers left open")


if __name__ == "__main__":
    main()
