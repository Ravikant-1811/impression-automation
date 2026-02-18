"""Find where a target domain appears in a result list."""
from urllib.parse import urlparse


def normalise(domain):
    return domain.lower().removeprefix("www.").strip()


def find_rank(results, target_domain):
    """Return the first result matching the domain, or None."""
    target = normalise(target_domain)
    if not target:
        return None
    for r in results:
        host = normalise(urlparse(r.get("link") or "").netloc)
        if host == target or host.endswith("." + target):
            return r
    return None
