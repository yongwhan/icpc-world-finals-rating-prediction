"""Discover historical editions and obtain official numeric standings."""
import json
import re
from urllib.parse import urljoin

from .fetch import ARCHIVE, fetch, html

API = "https://icpc.global/api/contest/public/"


def archive_editions():
    url = ARCHIVE + "season/index.html"
    records = {}
    for tr in html(url).select("tbody tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) < 4:
            continue
        link = cells[1].select_one("a")
        if not link or not re.fullmatch(r"wf-\d{4}", link.get_text(strip=True)):
            continue
        label = link.get_text(strip=True)
        records[int(label[3:])] = {
            "archive_url": urljoin(url, link["href"]),
            "date": cells[2].get_text(strip=True),
            "host": re.sub(r"\s+,", ",", cells[3].get_text(" ", strip=True)),
            "status": "upcoming" if cells[1].select_one(".chip.n") else "held",
        }
    return records


def standing_urls(edition, contest_id):
    projection = "rank,institution,teamName,problemsSolved,totalTime,lastProblemTime,medalCitation"
    return (API + f"World-Finals-{edition}", API + f"search/contest/{contest_id}"
            f"?q=proj:{projection}%3B&page=1&size=1000")


def official_rows(edition):
    metadata_url, _ = standing_urls(edition, 0)
    raw = fetch(metadata_url, 0.6)
    if not raw:
        return [], metadata_url
    contest = json.loads(raw)
    if contest.get("contestType") != "WORLD_FINALS" or not contest.get("id"):
        return [], metadata_url
    _, result_url = standing_urls(edition, contest["id"])
    raw = fetch(result_url, 0.6)
    return (json.loads(raw) if raw else []), result_url


if __name__ == "__main__":
    for edition, record in reversed(sorted(archive_editions().items())):
        if edition > 2026:
            continue
        rows, url = official_rows(edition)
        ranked = sum(isinstance(row.get("rank"), int) and row["rank"] > 0 for row in rows)
        print(edition, record["date"], ranked, len(rows), url, flush=True)
