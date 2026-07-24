"""Cross-platform entry point. Works the same on macOS, Windows and Linux.

    python run.py check                       verify the browser location
    python run.py search "managed hosting"    one search
    python run.py batch                       every keyword in keywords.csv
    python run.py ip                          what IP/country Google sees
    python run.py chrome [--proxy URL]        start the browser by hand
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))


def _python():
    """The venv interpreter if there is one, else the current interpreter."""
    venv = Path(os.environ.get("VENV", Path.home() / ".venvs/impression-automation"))
    exe = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return str(exe) if exe.exists() else sys.executable


def _run(script, *args):
    return subprocess.call([_python(), str(ROOT / script), *args])


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?",
                    choices=["check", "search", "batch", "ip", "chrome"])
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--city", default=os.environ.get("GEO_CITY", "portage"))
    args, extra = ap.parse_known_args()
    if not args.command:
        ap.print_help()
        return 1
    rest = args.rest + extra

    if args.command == "check":
        return _run("us_search.py", "--city", args.city, "--check")

    if args.command == "search":
        if not rest:
            sys.exit('give a keyword: python run.py search "managed hosting services"')
        return _run("us_search.py", "--city", args.city, *rest)

    if args.command == "batch":
        engine = os.environ.get("ENGINE", "google")
        return _run("src/main.py", "--engine", engine, "--city", args.city, *rest)

    if args.command == "ip":
        return _run("check_ip.py")

    if args.command == "chrome":
        import config, engines
        proxy = next((rest[i + 1] for i, a in enumerate(rest)
                      if a == "--proxy" and i + 1 < len(rest)), "")
        if proxy:
            os.environ["CHROME_PROXY"] = proxy
            config.CHROME_PROXY = proxy
        if engines._ensure_page(config.CHROME_DEBUGGER):
            print(f"Chrome already running on {config.CHROME_DEBUGGER}")
            return 0
        return 0 if engines._start_chrome(config.CHROME_DEBUGGER) else 1


if __name__ == "__main__":
    sys.exit(main())
