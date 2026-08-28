"""Run every keyword through a search engine and record the results.

    python src/main.py --engine duckduckgo
    python src/main.py --engine google_cse --domain example.co.uk
"""
import argparse
import sys
from datetime import datetime, timezone

import config
import engines
from database import Store
from rank_checker import find_rank


def parse_args():
    p = argparse.ArgumentParser(description="SERP rank monitor")
    p.add_argument("--engine", default="duckduckgo", choices=sorted(engines.ENGINES))
    p.add_argument("--domain", default=config.TARGET_DOMAIN,
                   help="domain to look for, e.g. example.co.uk")
    p.add_argument("--city", default=config.GEO_CITY,
                   help="browser location, e.g. portage — gl= alone does not "
                        "move Google's ranking")
    p.add_argument("--keywords", default=None, metavar="PATH",
                   help="keyword CSV to run (default: keywords.csv)")
    p.add_argument("--headless", action="store_true",
                   help="hide the browser. Note: search engines withhold results\n                        from headless Chrome — use the Docker Grid instead")
    return p.parse_args()


def main():
    args = parse_args()
    locations = config.locations()
    tasks = list(config.keywords(args.keywords) if args.keywords
                 else config.keywords())
    if not tasks:
        sys.exit("keywords.csv has no keywords")

    driver = None
    if args.engine in engines.NEEDS_BROWSER:
        driver = engines.make_driver(headless=args.headless)
        if args.city and engines.set_location(driver, args.city):
            print(f"location: {args.city}")
    engine = engines.ENGINES[args.engine](driver)

    store = Store()
    found = blocked = failed = 0
    try:
        for n, (keyword, loc_code) in enumerate(tasks, 1):
            loc = locations.get(loc_code, {})
            stamp = datetime.now(timezone.utc)
            try:
                results = engine.search(keyword, loc)
            except engines.Blocked as e:
                print(f"[{n}/{len(tasks)}] {keyword!r} ({loc_code}) -> BLOCKED: {e}")
                blocked += 1
                continue
            except Exception as e:                    # keep the batch going
                print(f"[{n}/{len(tasks)}] {keyword!r} ({loc_code}) -> "
                      f"ERROR {type(e).__name__}: {str(e).splitlines()[0][:70]}")
                failed += 1
                continue

            hit = find_rank(results, args.domain) if args.domain else None
            store.write([{
                "timestamp": stamp.isoformat(), "engine": engine.name,
                "keyword": keyword, "location": loc_code, "rank": r["rank"],
                "title": r["title"], "link": r["link"],
                "is_target": bool(hit and r["rank"] == hit["rank"]),
            } for r in results])

            where = f"rank {hit['rank']}" if hit else ("not in top %d" % config.TOP_N
                                                       if args.domain else "-")
            found += bool(hit)
            print(f"[{n}/{len(tasks)}] {keyword!r} ({loc_code}) -> "
                  f"{len(results)} results, {args.domain or 'no domain'}: {where}")
    finally:
        store.close()
        engines.close_driver(driver)

    print(f"\nengine={engine.name}  keywords={len(tasks)}  "
          f"blocked={blocked}  failed={failed}  domain_hits={found}")
    print(f"csv -> {store.csv_path}")
    if blocked:
        print("\nBlocked queries mean the engine refused an automated client.\n"
              "For Google, use --engine google_cse (needs GOOGLE_API_KEY in .env).")


if __name__ == "__main__":
    main()
