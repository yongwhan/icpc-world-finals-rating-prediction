"""Describe source retrieval and software without publishing person-level cache keys."""
import argparse
import hashlib
import json
import platform
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit

from .fetch import CACHE
from .rating_snapshot import SOURCE


def ledger(snapshot=None):
    records = [json.loads(f.read_text()) for f in CACHE.glob("*/*.json")]
    counts = Counter()
    windows = {}
    sources = []
    for record in records:
        url = record["url"]
        uri = urlsplit(url)
        failure = "status" in record
        label = uri.netloc, "unavailable" if failure else "cached"
        counts[label] += 1
        windows.setdefault(uri.netloc, []).append(record["retrieved_utc"])
        if not failure and "/profile/" not in uri.path and "/api/user." not in uri.path:
            sources.append(record)
    summary = {
        "source_retrieval": [{"host": host, "successful_cache_records": counts[(host, "cached")],
                              "recorded_http_failures": counts[(host, "unavailable")],
                              "earliest_utc": min(times), "latest_utc": max(times)}
                             for host, times in sorted(windows.items())],
        "software": {"python": platform.python_version(), "system": platform.system(),
                     "architecture": platform.machine(),
                     **{name: version(name) for name in ("numpy", "pandas", "scipy", "matplotlib",
                                                         "beautifulsoup4", "requests")}},
    }
    if snapshot:
        summary["rating_snapshot"] = {"publication": SOURCE, "filename": snapshot.name,
                                      "source_retrieval_window": "2026-09-25 through 2026-09-30",
                                      "sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest()}
    return summary, sorted(sources, key=lambda r: r["url"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    output = Path("data/metadata")
    summary, sources = ledger(args.snapshot)
    for filename, content in [("retrieval.json", summary), ("public_source_hashes.json", sources)]:
        (output / filename).write_text(json.dumps(content, indent=2) + "\n")
