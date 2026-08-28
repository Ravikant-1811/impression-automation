# multi — one keyword, several browsers, diffed

Runs the same search in N real Chromes at once and reports **where their
results disagree**. Five browsers searching the same term is only interesting
if they see different things; the diff is the output, not the SERP.

    python3 multi/multi_search.py "managed hosting services"
    python3 multi/multi_search.py "robotics as a service" --count 3 --stagger 8
    python3 multi/multi_search.py "hosted it services" --fresh --close

| Flag | Meaning |
|------|---------|
| `--count N` | how many Chromes (default 5) |
| `--stagger S` | seconds between launches (default 2) |
| `--city NAME` | geolocation for all of them |
| `--proxy URL` | route every browser through one proxy |
| `--fresh` | wipe the profiles before starting |
| `--close` | shut the browsers down afterwards |

Each Chrome gets its own port (from 9322) and its own profile under
`~/.chrome-multi-profiles/`. Chrome locks a profile directory, so instances
cannot share one — and separate profiles are the point anyway, since divergent
cookies and history are what produce divergent results.

## run_all.py — every keyword, every browser

Opens the browsers **once** and keeps them open for the whole run. Each Enter
fires the next keyword in all of them at the same moment.

    python3 multi/run_all.py                  # 4 browsers, keywords.csv
    python3 multi/run_all.py --count 5 --city newyork
    python3 multi/run_all.py --delay 3        # auto-advance, no keypresses

With no terminal attached it auto-advances on `--delay`, so it also runs
unattended. Results append to `data/multi-results.csv` with a `browser` column.

Measured on 4 browsers over the 12 keywords: every browser started each search
within 0.0s of the others, with all four in flight together for 3.5-6.4s.

## What the results actually showed

Real runs on one residential IP:

    "robotics as a service"     3 browsers, 8s stagger -> 5 of 7 identical, 2 differ
    "managed hosting services"  5 browsers, 8s stagger -> 3 of 9 identical, 6 differ
                                                          (1 of the 5 was blocked)

The differences are real but shallow: adjacent positions swap places, the same
pages in a slightly different order. No browser saw a page the others did not.
So Google is personalising the *ordering* a little, but the result set is
essentially fixed for these keywords.

## Windows

Everything here runs on Windows unchanged — Chrome is found the same way
`src/config.py` finds it, profiles go to `%USERPROFILE%\.chrome-multi-profiles`,
and `shutdown()` uses `taskkill` instead of `pkill`.

    python multi\run_all.py --count 4
    python multi\multi_search.py "managed hosting services" --count 3

Use `python`, not `python3`, and backslashes in the path. If you set up with
`setup.bat`, run these through the venv's interpreter:

    %USERPROFILE%\.venvs\impression-automation\Scripts\python.exe multi\run_all.py --count 4

Four Chrome windows will open and stay open. Nothing else differs.

## Concurrency is the whole difficulty

**Stagger matters more than anything else.** At `--stagger 3` with only two
browsers, one was CAPTCHA'd on its first query. At `--stagger 8` all three
succeeded. Simultaneous identical queries from one IP is a strong bot signal,
and `human.py`'s pacing does not help when five browsers fire at once.

**Fresh profiles are more suspicious, not less.** A brand-new profile has no
cookies and no history, which is exactly what a bot looks like. `--fresh`
raises your block rate; profiles that have been used normally do better.

**Typing does not work in parallel — this was the real bug.** Only one Chrome
window can hold focus. The rest sit at `visibilityState: hidden`, where
Google's search box silently ignores keystrokes, so every background browser
failed with "keystrokes are not registering". Staggering the launches hid it by
giving each browser its turn in the foreground, which made it look like rate
limiting. It was not. The fix is `GoogleSelenium(driver, by_url=True)`, which
navigates straight to the results URL. Searches also dropped from ~26s to ~6s
without the human-paced typing.

**`gl=` triggers the CAPTCHA — this was the other real bug.** Sending
`gl=us` blocked a *never-used* profile on its first request, while the identical
query without it returned 9 results; reproduced three times on fresh profiles.
It also does not do what it looks like: `gl` never moved Google's ranking
location (the geolocation override does that), so it was pure cost. It is off
by default now. `USE_GL=1` sends it anyway:

    USE_GL=1 python3 multi/run_all.py --count 4

Many of the blocks previously blamed on volume were this.

**The volume ceiling is roughly 40 searches.** 4 browsers x 10 keywords from
one IP was enough to earn a CAPTCHA on all four at once. Parallelism does not
raise the ceiling, it just reaches it sooner. Spread runs out, or use per-browser
proxies — `--proxy` currently applies one proxy to every browser, so that needs
a small change to `browsers.launch()`.

**A blocked profile stays blocked** for hours. If a browser starts failing,
leave it alone rather than retrying it.

## If you want faster rank collection instead

This is not the tool for that. Running the same keyword five times gives you
five copies of one SERP. To speed up a batch, split *different* keywords across
the browsers — ask and I will build that instead.
