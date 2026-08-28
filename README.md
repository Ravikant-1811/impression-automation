# SERP Rank Monitor

Records where a domain ranks on Google for a list of keywords, from a chosen
location, and writes the results to CSV (or PostgreSQL).

    keywords.csv -> real Chrome (attached) -> Google SERP -> rank -> data/results.csv

## Why it works the way it does

Google blocks browsers that Selenium launches itself. Those carry
`--enable-automation`, `--test-type=webdriver` and a blank throwaway profile,
which sets `navigator.webdriver = true` and earns an immediate CAPTCHA.

So this project never lets Selenium launch the browser. It starts an ordinary
Chrome with a persistent profile and *attaches* to it over the debugging port.
`navigator.webdriver` reads false, there is no automation banner, and Google
serves normal results.

The second surprise is location. **`gl=us` does not change where Google ranks
from** — it reaches the URL and is ignored. `uule=` no longer works either.
What does work is granting the profile a geolocation permission and overriding
the coordinates over CDP, which `--city` does for you.

## Setup

Needs Python 3.10+ and Google Chrome. Runs on macOS, Windows and Linux.

**macOS / Linux**

    ./setup.sh

**Windows**

    setup.bat

Either creates a venv at `~/.venvs/impression-automation`, installs
`requirements.txt`, writes a starter `.env`, and reports where it found Chrome.
Both are thin wrappers around `setup.py`, so `python setup.py` works anywhere.

Chrome is located automatically:

| OS | Looked for at |
|----|---------------|
| macOS | `/Applications/Google Chrome.app/...`, then `~/Applications` |
| Windows | `%PROGRAMFILES%`, `%PROGRAMFILES(X86)%`, `%LOCALAPPDATA%` under `Google\Chrome\Application\chrome.exe` |
| Linux | `/usr/bin/google-chrome`, `chromium`, then `PATH` |

Set `CHROME_BIN` in `.env` if yours lives somewhere else.

On macOS the venv must **not** live on `/Volumes/MONEY`. It is a FAT volume,
macOS writes `._` sidecar files there, and pip crashes parsing them as package
metadata. `setup.py` refuses to do it.

## Run

Same commands everywhere — `./run.sh` on macOS/Linux, `run.bat` on Windows, or
`python run.py` on either.

    ./run.sh check                        # confirm the location took
    ./run.sh search "managed hosting services"
    ./run.sh batch                        # every keyword in keywords.csv
    ./run.sh ip                           # what IP/country Google sees

Chrome starts automatically when it is not already running. Start it by hand
only for a proxy:

    ./run.sh chrome
    ./run.sh chrome --proxy http://user:pass@host:port

A proxy set as `CHROME_PROXY` in `.env` is used automatically on launch.

### Verify the location before trusting a batch

`./run.sh check` searches "pizza near me" and looks for the target state in the
results. Google's own location footer is unreliable — it reported
"Can't determine location" while actually serving Michigan results — so a
local-intent query is the honest test.

Cities: `portage`, `newyork`, `chicago`, `losangeles`, `london`.
Set a default in `.env` as `GEO_CITY`, or pass `--city`.

## Files

| File | Purpose |
|------|---------|
| `run.py` | Entry point for every command, all platforms |
| `setup.py` | Creates the venv and installs dependencies |
| `run.sh` / `run.bat` | Thin wrappers around `run.py` |
| `setup.sh` / `setup.bat` | Thin wrappers around `setup.py` |
| `us_search.py` | One search from a chosen location |
| `src/main.py` | Batch runner over `keywords.csv` |
| `src/engines.py` | Browser setup, location, and the search backends |
| `src/config.py` | Settings, `.env`, keyword/location loading |
| `src/database.py` | CSV and PostgreSQL output |
| `src/rank_checker.py` | Finds the target domain in a result set |
| `human.py` | Human-paced typing and pauses |
| `check_ip.py` | Prints the IP and country Google sees |
| `keywords.csv` | `keyword,location` — one per row |
| `config/locations.json` | Country codes per location |

Engines, via `ENGINE=... ./run.sh batch`:

| `--engine` | Backend | Unattended? |
|------------|---------|-------------|
| `google` | Attached Chrome | yes, if paced |
| `duckduckgo` | Attached Chrome | yes |
| `google_cse` | Google JSON API | yes — needs `GOOGLE_API_KEY` |

## Parallel browsers

`multi/` runs one keyword through several Chromes at once and diffs what each
one saw — see `multi/README.md`. Useful for measuring personalisation, not for
collecting ranks faster.

    python3 multi/multi_search.py "managed hosting services" --count 3 --stagger 8

## Things that will bite you

**Rate limiting.** A dozen fast Google searches from one profile earns an
"unusual traffic" CAPTCHA or a 403, and the profile stays flagged for hours.
The batch runner paces itself with `human.py`; `us_search.py` does not, so do
not loop it tightly. If you get blocked, wait — retrying makes it worse.

**Location needs proof, not assumption.** An earlier version of this project
recorded a "UK" batch that was never UK-localised: `gl` was set to `uk`, which
is not a valid Google country code (it is `gb`), and the searches ran from an
Indian IP. The results looked British only because the keywords said "london".
Run `./run.sh check` first.

**`gl=` gets you blocked.** Sending `gl=us` CAPTCHAs a brand-new profile on
its first request, and it does not change where Google ranks from — `--city`
does that. It is off by default; `USE_GL=1` re-enables it.

**`data/results.csv` appends.** Every run adds rows. Filter on `timestamp`, or
move the file aside before a clean run.

**Result links are redirects.** Google wraps results as
`google.com/goto?url=...`, so the `link` column may hold a redirect rather than
the destination.

**A closed Chrome used to silently downgrade you.** If the attached browser
cannot be started, the code falls back to a Selenium-launched Chrome and prints
a loud warning. Results collected after that warning are not trustworthy for
Google — restart Chrome and re-run.

## Optional

`docker-compose.yml` provides PostgreSQL (set `DATABASE_URL`) and a Selenium
Grid node (`SELENIUM_REMOTE_URL`). Grid browsers are the flagged kind, so use
that path for DuckDuckGo, not Google.

    docker compose up -d
