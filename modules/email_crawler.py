
import re
import time
import urllib.parse
from typing import Set, List

import requests
from bs4 import BeautifulSoup

EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)

HEADERS = {
    "User-Agent": "CompliantEmailFinder/1.0 (+https://example.com)"
}

def is_same_domain(url1: str, url2: str) -> bool:
    from urllib.parse import urlparse
    a = urlparse(url1)
    b = urlparse(url2)
    return a.netloc.lower() == b.netloc.lower()

def normalize_url(url: str) -> str:
    u = url.strip()
    if not u:
        return u
    if not u.startswith("http"):
        u = "http://" + u
    return u

def extract_links(url: str, html: str) -> List[str]:
    soup = BeautifulSoup(html, "html.parser")
    links = []
    for a in soup.find_all("a", href=True):
        links.append(urllib.parse.urljoin(url, a["href"]))
    return links

def crawl_for_emails(start_url: str, max_pages: int = 8, request_timeout: int = 15, throttle_seconds: float = 1.0) -> Set[str]:
    """Polite, shallow crawl restricted to the same domain. Respects simple limits; check robots.txt externally if needed."""
    start_url = normalize_url(start_url)
    visited = set()
    to_visit = [start_url]
    found: Set[str] = set()

    while to_visit and len(visited) < max_pages:
        url = to_visit.pop(0)
        if url in visited:
            continue
        visited.add(url)

        try:
            resp = requests.get(url, headers=HEADERS, timeout=request_timeout)
            if resp.status_code != 200 or "text/html" not in resp.headers.get("Content-Type", ""):
                continue
            html = resp.text
        except Exception:
            continue

        # Extract emails on this page
        for m in EMAIL_RE.finditer(html):
            found.add(m.group(0))

        # Prioritize links with 'contact'/'about'
        links = extract_links(url, html)
        prioritized = []
        others = []
        for link in links:
            if is_same_domain(start_url, link):
                if any(k in link.lower() for k in ["contact", "about", "impressum", "kontakt", "support", "privacy", "legal"]):
                    prioritized.append(link)
                else:
                    others.append(link)

        # Add to queue
        for link in prioritized + others:
            if len(visited) + len(to_visit) >= max_pages:
                break
            if link not in visited and link not in to_visit:
                to_visit.append(link)

        time.sleep(throttle_seconds)

    return found
