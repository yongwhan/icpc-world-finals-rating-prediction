"""Resolve historical handles in batches, then collect only necessary histories."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

import pandas as pd

from .fetch import CACHE, fetch, rating
from .rating_snapshot import mirror_response, open_snapshot

REGISTRATION_FILE = CACHE / "registrations.json"
ALIASES_FILE = CACHE / "handle_aliases.json"
INFO = "https://codeforces.com/api/user.info?checkHistoricHandles=true&handles="


def cache_present(url, suffix=""):
    key = hashlib.sha256(url.encode()).hexdigest()
    return (CACHE / "codeforces.com" / (key + suffix)).exists()


def bio_batch(handles):
    url = INFO + quote(";".join(handles), safe=";")
    raw = fetch(url, 2.08)
    if raw is None:
        if len(handles) == 1:
            return {}
        half = len(handles) // 2
        return {**bio_batch(handles[:half]), **bio_batch(handles[half:])}
    response = json.loads(raw)["result"]
    if len(response) != len(handles):
        raise ValueError("The Codeforces user.info response count differs from the request")
    return {old: {"handle": user["handle"].casefold(),
                  "registered": user.get("registrationTimeSeconds"),
                  "evidence": url}
            for old, user in zip(handles, response)}


def read_json(path):
    return json.loads(path.read_text()) if path.exists() else {}


def write_json(path, records):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(records, indent=2) + "\n")
    temporary.replace(path)


def collect(members):
    sample = members.loc[members.identity_status.isin(["verified", "probable"])].copy()
    sample["handle"] = sample["original_handle"].fillna(sample.handle)
    sample = sample.loc[sample["handle"].notna()]
    records = read_json(REGISTRATION_FILE)
    aliases = read_json(ALIASES_FILE)
    snapshot = open_snapshot(CACHE / "rating_snapshot.sqlite")

    def has_history(handle):
        return (cache_present(f"https://codeforces.com/api/user.rating?handle={quote(handle)}")
                or mirror_response(snapshot, handle) is not None)

    handles = sorted(set(sample["handle"]) - records.keys())
    unresolved = [handle for handle in handles if not has_history(handle)]
    for i in range(0, len(unresolved), 100):
        records.update(bio_batch(unresolved[i:i+100]))
        write_json(REGISTRATION_FILE, records)
    for old, info in records.items():
        canonical = info["handle"]
        if canonical != old:
            aliases[old] = {"handle": canonical, "evidence": info["evidence"]}
    write_json(ALIASES_FILE, aliases)

    eligible = defaultdict(set)
    grouped_by_team = sample.groupby("team_id")["handle"].nunique()
    for row in sample.itertuples():
        handle = row.handle
        registered = records.get(handle, {}).get("registered")
        canonical = aliases.get(handle, {}).get("handle", handle)
        if (registered is None or registered < row.cutoff_utc_epoch) and not has_history(canonical):
            eligible[canonical].add((grouped_by_team[row.team_id] < 3, row.team_id))
    skipped = [handle for handle, rows in sample.groupby("handle")
               if records.get(handle, {}).get("registered") is not None
               and records[handle]["registered"] >= rows.cutoff_utc_epoch.max()]
    queue = sorted(eligible, key=lambda handle: (min(eligible[handle]), handle))
    print(f"Excluded {len(skipped)} accounts registered after all of their contest cutoffs.",
          flush=True)
    print(f"Historical handle changes supported by Codeforces: {len(aliases)}.", flush=True)
    print(f"Retrieving {len(queue)} necessary uncached rating histories at the API limit.", flush=True)
    for i, handle in enumerate(queue, 1):
        rating(handle)
        if i % 100 == 0 or i == len(queue):
            print(f"Checked {i}/{len(queue)} uncached histories.", flush=True)
    if snapshot:
        snapshot.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--members", type=Path, default=Path(".private/members.csv"))
    args = parser.parse_args()
    collect(pd.read_csv(args.members))
