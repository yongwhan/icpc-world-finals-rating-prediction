"""Resolve unavailable rating endpoints only through Codeforces' handle history."""
import json
import re
from urllib.parse import parse_qs, quote, urlsplit

from .fetch import CACHE, fetch, rating


def aliases():
    endpoint = "https://codeforces.com/api/user.info?checkHistoricHandles=true&handles="
    directory = CACHE / "codeforces.com"
    out = CACHE / "handle_aliases.json"
    records = json.loads(out.read_text()) if out.exists() else {}
    handles = set()
    for source in directory.glob("*.failure.json"):
        response = json.loads(source.read_text())
        request = urlsplit(response["url"])
        if response["status"] == 400 and request.path.endswith("user.rating"):
            handles.update(parse_qs(request.query).get("handle", []))
    for handle in sorted(handles - records.keys()):
        url = endpoint + quote(handle)
        raw = fetch(url, 2.2)
        if raw is None:
            continue
        result = json.loads(raw)["result"]
        if len(result) != 1 or not re.fullmatch(r"[\w.\-]+", result[0]["handle"]):
            continue
        new = result[0]["handle"].casefold()
        if new != handle and rating(new) is not None:
            records[handle] = {"handle": new, "evidence": url}
    out.write_text(json.dumps(records, indent=2) + "\n")
    print(f"Verified Codeforces handle changes: {len(records)}")


if __name__ == "__main__":
    aliases()
