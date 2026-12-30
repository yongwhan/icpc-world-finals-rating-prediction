"""Recover published rows from historical official pages preserved by the contest archive."""
import re
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd

from .fetch import ARCHIVE, html

ARCHIVE_SOURCES = {
    1977: "7325fc1d9180", 1990: "3167b00179c3", 1991: "3a6a157cc155",
    1992: "f08b19ea15bc", 1993: "2c848e19f9dd", 1994: "f5c0e5cd3389",
    1995: "4d2d23fdb116", 1996: "fc32a7984f7e", 1997: "6f5d18c7c6ff",
    1998: "2471c76e4d15",
}
SOURCE_2006 = ("https://icpc-contest-archive.github.io/replay/a/wf/wf-2006/standings/"
               "20060415-wayback-d726c052/Standings2006.html")


def archive_copy(source_id):
    listing = ARCHIVE + f"source/{source_id}/index.html"
    selector = next((a for a in html(listing).select("a[href]")
                     if a.get_text(strip=True) == "open our copy"), None)
    if not selector:
        raise ValueError(f"No archived copy at {listing}")
    return urljoin(listing, selector["href"])


def row(year, url, official_id, rank, name, solved=None, penalty=None, names=""):
    return dict(edition=year, source=url, official_id=official_id, rank=rank,
                university=" ".join(name.split()), solved=solved, penalty=penalty, roster_text=names)


def archived_rows(year, url):
    page = html(url)
    if year == 1992:
        body = page.get_text("\n").split("Acceptance Times (minutes)", 1)[-1]
        body = body.split("Contest Statistics for the 1992", 1)[0]
        pattern = r"^[ \t]*(\d+)[ \t]+(.+?)[ \t]+(\d{2})[ \t]+(?:\d{3}[ \t]+){7}(\d+)[ \t]+(\d+)[ \t]*$"
        return [row(year, url, team_id, int(rank), school, int(solved), int(penalty))
                for rank, school, team_id, solved, penalty in re.findall(pattern, body, re.M)]
    if year == 1994:
        body = page.select("pre")[1].get_text()
        pattern = r"^\s*(\d+)\s+(.+?)\s{2,}(\d+)\s+(\d+)\s*$"
        return [row(year, url, i, int(rank), school, int(solved), int(penalty))
                for i, (rank, school, solved, penalty) in enumerate(re.findall(pattern, body, re.M), 1)]
    if year == 1998:
        matches = re.findall(r"^\s*(\d+)\s+(.+?)\s{2,}(\d+)\s*(\d+)?\s*$",
                             page.select_one("pre").get_text(), flags=re.M)
        return [row(year, url, i, int(rank), school, int(solved), int(penalty) if penalty else None)
                for i, (rank, school, solved, penalty) in enumerate(matches, 1)]
    records = []
    for tr in page.select("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all("td", recursive=False)]
        if len(cells) < 2 or not cells[0].rstrip(".").isdigit():
            continue
        rank, school = int(cells[0].rstrip(".")), cells[1]
        scored = [int(c) if c.isdigit() else None
                  for c in cells[2:4]]
        solved, penalty = (scored + [None, None])[:2]
        records.append(row(year, url, len(records) + 1, rank, school, solved, penalty))
    return records


def historical_results():
    early_url = archive_copy(ARCHIVE_SOURCES[1977])
    early_page = html(early_url)
    records = []
    for paragraph in early_page.select("p"):
        lines = paragraph.get_text("\n", strip=True)
        year = re.match(r"(19\d{2}) ACM Contest Finals", lines)
        if not year or int(year.group(1)) > 1989:
            continue
        year = int(year.group(1))
        fragment = re.split(r"^\s*(\d+)\)\s+", lines, flags=re.M)
        for i, (rank, team) in enumerate(zip(fragment[1::2], fragment[2::2]), 1):
            school, *other = team.strip().splitlines()
            if year == 1984 and school == "John" and other[:2] == ["s", "Hopkins University"]:
                school, other = "Johns Hopkins University", other[2:]
            records.append(row(year, early_url, i, int(rank), school,
                               names="\n".join(other).strip()))
    for year, key in ARCHIVE_SOURCES.items():
        if year > 1977:
            records.extend(archived_rows(year, archive_copy(key)))
    records.extend(archived_rows(2006, SOURCE_2006))
    return pd.DataFrame(records)


if __name__ == "__main__":
    out = Path(".private")
    out.mkdir(exist_ok=True)
    records = historical_results()
    records.to_csv(out / "historical_rows.csv", index=False)
    counts = records.groupby(["edition", "source"]).size().rename("published_rank_rows").reset_index()
    counts["field_status"] = counts.edition.map(
        lambda y: "published_numeric_places" if y >= 1990 else "partial_winners_record")
    counts.to_csv("data/metadata/historical_sources.csv", index=False)
    print(counts[["edition", "published_rank_rows"]].to_string(index=False))
