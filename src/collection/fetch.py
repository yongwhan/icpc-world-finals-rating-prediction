"""Download public source records to a private cache and preserve retrieval metadata."""
import hashlib
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, Queue
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urljoin

import requests
from bs4 import BeautifulSoup

CPHOF = "https://cphof.org"
ARCHIVE = "https://icpc-contest-archive.github.io/contests/"
CACHE = Path(os.environ.get("ICPC_CACHE", ".cache"))
AGENT = "ICPC-World-Finals-Rating-Research/1.0 (github.com/yongwhan)"
CLIENTS = threading.local()
SCHEDULE = threading.Lock()
NEXT_REQUEST = {}


def request_slot(domain, interval):
    # Two CPHOF workers can overlap response latency, while the start rate
    # stays bounded. Codeforces remains one worker at more than two seconds.
    with SCHEDULE:
        now = time.monotonic()
        start = max(now, NEXT_REQUEST.get(domain, now))
        NEXT_REQUEST[domain] = start + interval
    time.sleep(max(0, start - time.monotonic()))


def fetch(url, interval):
    domain = url.split("/")[2]
    folder = CACHE / domain
    folder.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(url.encode()).hexdigest()
    body = folder / key
    if body.exists():
        return body.read_bytes()
    if not hasattr(CLIENTS, "session"):
        CLIENTS.session = requests.Session()
        CLIENTS.session.headers["User-Agent"] = AGENT
    for attempt in range(3):
        try:
            request_slot(domain, interval)
            response = CLIENTS.session.get(url, timeout=(8, 15))
            if response.status_code in (400, 403, 404, 410):
                body.with_suffix(".failure.json").write_text(json.dumps({
                    "url": url, "status": response.status_code,
                    "retrieved_utc": datetime.now(timezone.utc).isoformat(),
                }) + "\n")
                break
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After", "")
                delay = max(15, int(retry_after)) if retry_after.isdigit() else 15
                with SCHEDULE:
                    NEXT_REQUEST[domain] = time.monotonic() + delay
                time.sleep(delay)
            response.raise_for_status()
            if domain == "codeforces.com" and "/api/" in url:
                result = response.json()
                if result.get("status") != "OK":
                    raise ValueError(result.get("comment"))
            metadata = {"url": url, "resolved_url": response.url,
                        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
                        "sha256": hashlib.sha256(response.content).hexdigest()}
            body.with_suffix(".json").write_text(json.dumps(metadata) + "\n")
            temporary = body.with_suffix(".tmp")
            temporary.write_bytes(response.content)
            temporary.replace(body)
            return response.content
        except (requests.RequestException, ValueError) as error:
            print(f"{url}: {error}", file=sys.stderr, flush=True)
            time.sleep(2 ** attempt)
    print(f"Unavailable: {url}", file=sys.stderr, flush=True)
    return None


def html(url, interval=0.5):
    return BeautifulSoup(fetch(url, interval) or b"", "html.parser")


def cphof_catalog():
    return sorted({urljoin(CPHOF, link["href"])
                   for link in html(CPHOF + "/contest/icpc").select("a[href]")
                   if re.fullmatch(r"/standings/icpc/\d{4}", link["href"])})


def profiles(url):
    page = html(url)
    return {urljoin(CPHOF, a["href"])
            for a in page.select('table a[href^="/profile/"]')}


def handles(profile):
    links = html(profile).select("a[href]")
    return sorted({m.group(1).lower() for link in links
                   if (m := re.fullmatch(r"https?://(?:www\.)?codeforces\.com/profile/([\w.\-]+)",
                                        link["href"], re.I))})


def rating(handle):
    url = f"https://codeforces.com/api/user.rating?handle={quote(handle)}"
    raw = fetch(url, 2.08)
    return json.loads(raw)["result"] if raw else None


def collect_ratings(profile_list, profiles_only=False):
    from .rating_snapshot import mirror_response, open_snapshot

    pending = Queue()
    done = threading.Event()

    def scrape_profiles():
        try:
            seen = set()
            with ThreadPoolExecutor(max_workers=2) as workers:
                for i, matches in enumerate(workers.map(handles, profile_list), start=1):
                    if len(matches) == 1 and matches[0] not in seen:
                        seen.add(matches[0])
                        if not profiles_only:
                            pending.put(matches[0])
                    if i % 250 == 0:
                        print(f"Scanned {i}/{len(profile_list)} roster profile URLs.", flush=True)
        finally:
            done.set()

    snapshot = open_snapshot(CACHE / "rating_snapshot.sqlite")
    with ThreadPoolExecutor(max_workers=1) as worker:
        task = worker.submit(scrape_profiles)
        while not done.is_set() or not pending.empty():
            try:
                handle = pending.get(timeout=0.5)
            except Empty:
                continue
            if mirror_response(snapshot, handle) is None:
                rating(handle)
        task.result()
    if snapshot:
        snapshot.close()


def main():
    catalog = cphof_catalog()
    if not catalog:
        raise RuntimeError("CPHOF edition index unavailable")
    groups = {}
    for url in reversed(catalog):
        groups[int(url.rsplit("/", 1)[1])] = profiles(url)
    print("CPHOF profiles by edition:", {y: len(p) for y, p in groups.items()}, flush=True)
    if "--editions-only" in sys.argv:
        return
    # Earlier editions are retained in the source ledger. The first Codeforces
    # rating history appears in 2010.
    all_profiles = list(dict.fromkeys(p for y, group in groups.items()
                                     if y >= 2011 for p in sorted(group)))
    print(f"Acquiring {len(all_profiles)} distinct profile URLs.", flush=True)
    collect_ratings(all_profiles, profiles_only="--profiles-only" in sys.argv)


if __name__ == "__main__":
    main()
