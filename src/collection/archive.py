"""Record archived result and roster source availability for the full series."""
from urllib.parse import urljoin

import pandas as pd

from src.collection.fetch import html
from src.collection.icpc import archive_editions


def source_index():
    rows = []
    for edition, record in sorted(archive_editions().items()):
        if edition > 2026:
            continue
        source = record["archive_url"]
        page = html(source)
        result_heading = page.find(id="results")
        table = result_heading.find_next("table") if result_heading else None
        if not table:
            continue
        for role in table.select('[data-u="source"][data-v][data-of]'):
            category = role["data-v"].lower()
            if category not in {"scoreboard", "standings", "ranking", "rankings", "winners", "team list"}:
                continue
            tr = role.find_parent("tr")
            if not tr:
                continue
            rows.append({"edition": edition, "role": category, "url": role["data-of"],
                         "archive_index": source,
                         "archived_copy": next((urljoin(source, a["href"]) for a in tr.select("a[href]")
                                                if a.get_text(strip=True) == "archived"), "")})
    return pd.DataFrame(rows).drop_duplicates()


if __name__ == "__main__":
    source_index().to_csv("data/metadata/archive_sources.csv", index=False)
