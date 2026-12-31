"""Join official standings with explicitly linked CPHOF rosters and historical ratings."""
import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from functools import cache
from html import unescape
from pathlib import Path
from urllib.parse import quote, unquote, urljoin
from zoneinfo import ZoneInfo

import pandas as pd
from bs4 import BeautifulSoup
from country_converter import CountryConverter

from src.collection.fetch import CACHE, CPHOF, cphof_catalog, fetch, html
from src.collection.icpc import archive_editions, official_rows
from src.collection.history import historical_results
from src.collection.rating_snapshot import SOURCE as MIRROR_SOURCE, mirror_response, open_snapshot

SCOREBOARDS = json.loads(Path("configs/scoreboards.json").read_text())
ALIASES = json.loads(Path("configs/institution_aliases.json").read_text())
CUTOFFS = json.loads(Path("configs/contest_cutoffs.json").read_text())
ALIAS_FILE = CACHE / "handle_aliases.json"
HANDLE_ALIASES = json.loads(ALIAS_FILE.read_text()) if ALIAS_FILE.exists() else {}
REGISTRATION_FILE = CACHE / "registrations.json"
REGISTRATIONS = json.loads(REGISTRATION_FILE.read_text()) if REGISTRATION_FILE.exists() else {}
EARLIEST_RATING = date(2010, 2, 25)


def text(node):
    return node.get_text(" ", strip=True) if node else ""


def integer(value):
    return int(value) if str(value).isdecimal() else None


def standard(value):
    value = unicodedata.normalize("NFKD", unescape(value).casefold().replace("&", " and "))
    return "".join(c for c in value if c.isalnum())


def cached(url):
    file = CACHE / url.split("/")[2] / hashlib.sha256(url.encode()).hexdigest()
    return file.read_bytes() if file.exists() else None


def cutoff(date_string, edition=None):
    actual_date = date.fromisoformat(date_string)
    config = CUTOFFS.get(str(edition), {})
    local = ZoneInfo(config["timezone"]) if config else timezone(timedelta(hours=14))
    if "start_utc" in config:
        start = datetime.fromisoformat(config["start_utc"])
        if start.astimezone(local).date() != actual_date:
            raise ValueError(f"Contest start and actual date disagree for {edition}")
        return start.timestamp()
    return datetime.combine(actual_date, time.min, local).timestamp()


def select_rating(history, before):
    eligible = [entry for entry in history
                if entry["ratingUpdateTimeSeconds"] < before
                and isinstance(entry["newRating"], int)]
    if eligible:
        latest = max(entry["ratingUpdateTimeSeconds"] for entry in eligible)
        changes = [entry for entry in eligible if entry["ratingUpdateTimeSeconds"] == latest]
        if len({entry["newRating"] for entry in changes}) == 1:
            return changes[0]
    return None


def roster_rows(url):
    page = html(url)
    tables = page.select("table")
    if len(tables) < 2:
        return []
    rows = []
    for tr in tables[1].select("tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) < 5:
            continue
        school = cells[2].select_one('a[href^="/university/"]')
        members = [{"name": text(link), "profile": urljoin(CPHOF, link["href"])}
                   for link in cells[2].select('a[href^="/profile/"]')]
        team = cells[2].select_one("div > span")
        rows.append({"university": text(school), "country": text(cells[1]),
                     "team": text(team).removeprefix("(").removesuffix(":").removesuffix(")"),
                     "cphof_rank": text(cells[0]), "solved": integer(text(cells[3])),
                     "penalty": integer(text(cells[4])), "members": members})
    return rows


def scoreboard_rows(edition, url):
    if edition == 2024:
        return astana_rows(url)
    page = html(url)
    if 2011 <= edition <= 2016:
        board = max(page.select("table"), key=lambda t: len(t.select("tr")), default=None)
    else:
        board = page.select_one("table")
    if not board:
        raise ValueError(f"Missing official scoreboard for {edition}")
    results = []
    previous = None
    for row in board.select("tr"):
        cells = row.find_all("td", recursive=False)
        if 2011 <= edition <= 2016:
            if len(cells) < 6 or integer(text(cells[2])) is None:
                continue
            rank_cell = cells[0]
            rank, solved, penalty = map(integer, map(text, [cells[2], cells[4], cells[5]]))
            team_id, university, region = str(len(results) + 1), text(cells[3]), ""
            translated = re.search(r"\(([^()]+)\)$", university)
            if translated and re.match(r"[^\x00-\xff]", university):
                university = translated.group(1)
        elif edition == 2017:
            if len(cells) < 5 or integer(text(cells[0])) is None:
                continue
            rank_cell = cells[0]
            rank, solved, penalty = map(integer, map(text, [rank_cell, cells[3], cells[4]]))
            team_id, university, region = str(len(results) + 1), text(cells[1]), ""
        elif edition == 2025:
            if len(cells) < 5 or integer(text(cells[0])) is None:
                continue
            team_id, university = text(cells[1]).split(" ", 1)
            rank, solved, penalty = map(integer, map(text, [cells[0], cells[2], cells[3]]))
            rank_cell = cells[0]
            region = ""
        else:
            rank_cell = row.select_one("td.scorepl")
            school_cell = row.select_one("td.scoretn")
            if not rank_cell or not school_cell:
                continue
            team_id = row.get("id", "").removeprefix("team:")
            rank = integer(text(rank_cell))
            modal_link = school_cell.select_one("[data-bs-target]")
            modal = page.find(id=modal_link["data-bs-target"][1:]) if modal_link else None
            region = text(modal.select_one('tr:has(th:-soup-contains("Category")) td')) if modal else ""
            for label in school_cell.select(".category-best, .badge, .scoreaffil"):
                label.decompose()
            logo = row.select_one(".scoreaf img[alt]")
            university = school_cell.get("title") or (logo.get("alt") if logo else "") or text(school_cell)
            solved = integer(text(row.select_one("td.scorenc")))
            penalty = integer(text(row.select_one("td.scorett")))
            if rank is None:
                if (not text(rank_cell) and previous
                        and (solved, penalty) == (previous["solved"], previous["penalty"])):
                    rank = previous["rank"]
                else:
                    continue
        medal = next((kind for kind in ("gold", "silver", "bronze")
                      if any(kind in cls for cls in rank_cell.get("class", []))), "")
        results.append({"official_id": team_id, "university": university, "team": "",
                        "rank": rank, "solved": solved, "penalty": penalty,
                        "medal": medal, "region": region})
        previous = results[-1]
    if not results:
        raise ValueError(f"No rows in official scoreboard for {edition}")
    return results


def mirror_data(url, filename):
    raw = fetch(urljoin(url, filename), 0.6)
    if not raw:
        raise ValueError(f"Scoreboard mirror missing {filename} under {url}")
    return json.loads(raw.decode().split("=", 1)[1].strip().rstrip(";"))


def astana_rows(url):
    names = mirror_data(url, "teams.js")
    scoreboard = mirror_data(url, "standings.js")
    if scoreboard["frozen"] or scoreboard["status"] != 4:
        raise ValueError("Astana scoreboard is not final")
    last_mark = {}
    for event in scoreboard["events"]:
        team, problem, outcome, attempts, seconds = event.split()
        last_mark[int(team), problem] = outcome, attempts, int(seconds)
    totals = [[0, 0] for _ in names]
    for (team, _), (outcome, attempts, seconds) in last_mark.items():
        if outcome == "+":
            totals[team][0] += 1
            totals[team][1] += seconds // 60 + 20 * (int(attempts) - 1)
    ordered = sorted(range(len(names)), key=lambda i: (-totals[i][0], totals[i][1], names[i][0]))
    rows = []
    previous = None
    for position, i in enumerate(ordered, start=1):
        score = totals[i]
        if score != previous:
            rank = position
        previous = score
        rows.append(dict(official_id=str(i), university=names[i][0], team="", rank=rank,
                         solved=score[0], penalty=score[1], medal="", region=""))
    return rows


def api_rows(rows):
    return [{"official_id": str(i + 1), "university": row.get("institution") or "",
             "team": row.get("teamName") or "", "rank": row["rank"],
             "solved": row.get("problemsSolved"), "penalty": row.get("totalTime"),
             "medal": next((m for m in ("gold", "silver", "bronze")
                            if m in (row.get("medalCitation") or "").lower()), ""),
             "region": ""}
            for i, row in enumerate(rows)
            if isinstance(row.get("rank"), int) and row["rank"] > 0]


def join_roster(edition, record, rosters):
    school = record["university"]
    alias = ALIASES.get(str(edition), {}).get(school, ALIASES["global"].get(school, school))
    spellings = {standard(school), standard(alias)}
    same_school = [r for r in rosters if standard(r["university"]) in spellings]
    if len(same_school) == 1:
        return same_school[0]
    same_school_and_score = [r for r in same_school if (r["solved"], r["penalty"])
                             == (record["solved"], record["penalty"])]
    if len(same_school_and_score) == 1:
        return same_school_and_score[0]
    same_score = [r for r in rosters if record["solved"] is not None and record["penalty"]
                  and (r["solved"], r["penalty"]) == (record["solved"], record["penalty"])]
    same_team_and_score = [r for r in same_score if record["team"]
                           and standard(r["team"]) == standard(record["team"])]
    return same_team_and_score[0] if len(same_team_and_score) == 1 else None


@cache
def identity(profile):
    parsed = cached(profile)
    if not parsed:
        return "", "unmatched", "profile_unavailable"
    page = BeautifulSoup(parsed, "html.parser")
    # The only eligible evidence is the direct external Codeforces link on
    # that roster member's CPHOF profile, never a name search.
    links = {m.group(1).lower() for a in page.select("a[href]")
             if (m := re.fullmatch(r"https?://(?:www\.)?codeforces\.com/profile/([\w.\-]+)",
                                  a["href"], re.I))}
    if len(links) == 1:
        return links.pop(), "verified", ""
    if len(links) > 1:
        return "", "ambiguous", "conflicting_profile_links"
    return "", "unmatched", "no_explicit_handle"


def lookup_member(member, before, local_id, snapshot=None, probable_handle=None):
    if probable_handle:
        handle, status, reason = probable_handle, "probable", ""
    else:
        handle, status, reason = identity(member["profile"])
    original_handle = handle
    alias = HANDLE_ALIASES.get(handle, {})
    if alias:
        handle = alias["handle"]
    url = f"https://codeforces.com/api/user.rating?handle={quote(handle)}" if handle else ""
    history = cached(url) if url else None
    source = url
    if history is None and handle:
        history = mirror_response(snapshot, handle)
        if history:
            source = MIRROR_SOURCE
    selected = select_rating(json.loads(history)["result"], before) if history else None
    registration = REGISTRATIONS.get(original_handle, {})
    if handle and selected is None:
        registered = registration.get("registered")
        if not history and isinstance(registered, int) and registered >= before:
            reason = "account_registered_after_cutoff"
        else:
            reason = "no_eligible_update" if history else "history_unavailable"
    return {**member, "team_id": local_id, "handle": handle, "identity_status": status,
            "identity_evidence": member["profile"] if status == "verified" else "",
            "original_handle": original_handle, "handle_change_evidence": alias.get("evidence", ""),
            "account_registration_utc_epoch": registration.get("registered"),
            "account_registration_source": registration.get("evidence", ""),
            "missing_reason": reason, "rating": selected["newRating"] if selected else None,
            "rating_time": selected["ratingUpdateTimeSeconds"] if selected else None,
            "rating_source": source, "rating_endpoint": url, "cutoff_utc_epoch": int(before)}


def complete_team(members, statuses=("verified",)):
    return (len(members) == 3 and len({m["profile"] for m in members}) == 3
            and len({m["handle"] for m in members}) == 3
            and all(m["identity_status"] in statuses and m["rating"] is not None
                    and m["rating_time"] < m["cutoff_utc_epoch"] for m in members))


def performance(rank, total):
    if not 1 <= rank <= total or total < 2:
        raise ValueError(f"Invalid rank {rank} or field size {total}")
    return 1 - (rank - 1) / (total - 1)


def add_probable(members, roster, handle_lists, before, local_id, snapshot):
    """Propose a third handle only when two independently verified teammates agree."""
    matched = {m["handle"] for m in members if m["identity_status"] == "verified"}
    unlinked = [m for m in members if m["identity_status"] == "unmatched"]
    whole_team = handle_lists.get(standard(roster["university"]), set()) if roster else set()
    if len(whole_team) != 3 or len(matched) != 2 or len(unlinked) != 1 or not matched <= whole_team:
        return []
    handle = (whole_team - matched).pop()
    enriched = lookup_member(unlinked[0], before, local_id, snapshot, probable_handle=handle)
    enriched["identity_evidence"] = "https://zibada.guru/finals/2024/teams.js"
    return [m for m in members if m["identity_status"] == "verified"] + [enriched]


def team_record(edition, record, n, rosters, roster_url, result_url, record_date, snapshot,
                handle_lists):
    local_id = f"{edition}:{record['official_id']}"
    roster = join_roster(edition, record, rosters)
    members = roster["members"] if roster else []
    has_roster = len(members) == 3 and len({m["profile"] for m in members}) == 3
    before_platform = date.fromisoformat(record_date) <= EARLIEST_RATING
    rated = [] if before_platform else [lookup_member(m, cutoff(record_date, edition), local_id, snapshot)
                                        for m in members]
    included = complete_team(rated)
    alternative = add_probable(rated, roster, handle_lists, cutoff(record_date, edition), local_id, snapshot) \
        if has_roster and not before_platform and handle_lists else []
    probable = complete_team(alternative, statuses=("verified", "probable"))
    if before_platform:
        status = "before_rating_history"
    elif not has_roster:
        status = "roster_missing_or_incomplete"
    elif not all(m["identity_status"] == "verified" for m in rated):
        status = "unverified_identity"
    elif len({m["handle"] for m in rated}) < 3:
        status = "duplicate_identity"
    elif any(m["missing_reason"] == "history_unavailable" for m in rated):
        status = "rating_history_unavailable"
    elif not included:
        status = "no_precontest_rating"
    else:
        status = "included"
    scores = sorted((m["rating"] for m in rated), reverse=True) if included else [None] * 3
    additional = [m for m in alternative if m["identity_status"] == "probable"]
    return ({**record, "team_id": local_id, "edition": edition, "field_n": n,
             "complete_roster": has_roster,
             "verified_members": sum(m["identity_status"] == "verified" for m in rated),
             "eligible_ratings": sum(m["rating"] is not None for m in rated),
             "inclusion": status, "r1": scores[0], "r2": scores[1], "r3": scores[2],
             "handles": "|".join(sorted(m["handle"] for m in rated)) if included else "",
             "sensitivity_max": max(m["rating"] for m in alternative) if probable else None,
             "sensitivity_mean": sum(m["rating"] for m in alternative) / 3 if probable else None,
             "sensitivity_handles": "|".join(sorted(m["handle"] for m in alternative)) if probable else "",
             "country": roster["country"] if roster else "",
             "cphof_rank": roster["cphof_rank"] if roster else "",
             "cphof_solved": roster["solved"] if roster else None,
             "cphof_penalty": roster["penalty"] if roster else None,
             "roster_source": roster_url if roster else "",
             "result_source": result_url}, rated + additional)


def assemble():
    catalog = {int(url.rsplit("/", 1)[1]): url for url in cphof_catalog()}
    editions, records, members_log, all_rosters = [], [], [], []
    snapshot = open_snapshot(CACHE / "rating_snapshot.sqlite")
    early = historical_results()
    for edition, metadata in sorted(archive_editions().items()):
        if edition > 2026:
            continue
        roster_url = catalog.get(edition, "")
        rosters = roster_rows(roster_url) if roster_url else []
        for roster in rosters:
            all_rosters.append(dict(edition=edition, source=roster_url, **roster))
        raw_api, api_url = official_rows(edition)
        official = api_rows(raw_api)
        score_url = SCOREBOARDS.get(str(edition))
        results = scoreboard_rows(edition, score_url) if score_url else official
        result_url = score_url or api_url
        if not results and (1990 <= edition <= 1998 or edition == 2006):
            archived = early.loc[early["edition"].eq(edition)]
            if len(archived):
                result_url = archived["source"].iloc[0]
                results = archived.assign(team="", medal="", region="")[
                    ["official_id", "university", "team", "rank", "solved", "penalty", "medal", "region"]
                ].to_dict("records")
        n = len(results)
        handle_lists = {}
        if edition == 2024:
            for name, handles in mirror_data(score_url, "teams.js"):
                if len(handles) == 3 and all(re.fullmatch(r"\w+:[\w.\-]+", h) for h in handles):
                    handle_lists[standard(name)] = {h.split(":", 1)[1].lower() for h in handles}
        official_by_school = defaultdict(list)
        award_outcomes = defaultdict(list)
        for api_record in official:
            official_by_school[standard(api_record["university"])].append(api_record)
            if api_record["medal"]:
                award_outcomes[api_record["rank"], api_record["solved"], api_record["penalty"]].append(
                    api_record["medal"])
        for record in results:
            matches = official_by_school.get(standard(record["university"]), [])
            if len(matches) == 1:
                api_record = matches[0]
                record["team"] = record["team"] or api_record["team"]
                record["medal"] = record["medal"] or api_record["medal"]
            if not record["medal"]:
                matched_awards = award_outcomes.get((record["rank"], record["solved"], record["penalty"]), [])
                if len(matched_awards) == 1:
                    record["medal"] = matched_awards[0]
        decisions = []
        if n:
            for record in results:
                team, members = team_record(edition, record, n, rosters, roster_url,
                                            result_url, metadata["date"], snapshot, handle_lists)
                records.append(team)
                decisions.append(team)
                members_log.extend(members)
        counts = Counter(row["inclusion"] for row in decisions)
        matchable = [t for t in decisions if t["roster_source"]]
        rank_comparable = [t for t in matchable if re.match(r"^\d", t["cphof_rank"])]
        editions.append({"edition": edition, **metadata, "cphof_url": roster_url,
                         "result_url": result_url, "icpc_api_result_rows": len(raw_api),
                         "rating_cutoff_utc": (datetime.fromtimestamp(cutoff(metadata["date"], edition),
                                                timezone.utc).isoformat() if edition >= 2011 and n else ""),
                         "rating_cutoff_source": CUTOFFS.get(str(edition), {}).get("source", ""),
                         "schedule_note": "April 4–9, 2027" if edition == 2026 else "",
                         "schedule_url": "https://worldfinals.icpc.global/2026/" if edition == 2026 else "",
                         "rank_source_type": ("final_scoreboard" if score_url else
                                              "icpc_api_numeric" if official else
                                              "historical_numeric" if n else "unresolved"),
                         "api_numeric_rank_rows": len(official),
                         "cphof_listed_teams": len(rosters), "ranked_teams": n or None,
                         "cphof_aligned_rank_records": len(rank_comparable),
                         "cphof_rank_differences": sum(
                             t["rank"] != int(re.match(r"^\d+", t["cphof_rank"])[0])
                             for t in rank_comparable),
                         "cphof_solved_differences": sum(
                             t["solved"] != t["cphof_solved"] for t in matchable
                             if t["solved"] is not None and t["cphof_solved"] is not None),
                         "cphof_penalty_differences": sum(
                             t["penalty"] != t["cphof_penalty"] for t in matchable
                             if t["penalty"] is not None and t["cphof_penalty"] is not None),
                         "complete_rosters": sum(t["complete_roster"] for t in decisions),
                         "verified_identities": sum(t["verified_members"] for t in decisions),
                         "valid_ratings": sum(t["eligible_ratings"] for t in decisions),
                         "complete_cases": counts["included"],
                         "excluded": n - counts["included"] if n else None,
                         "coverage_pct": 100 * counts["included"] / n if n else None,
                         "exclusions": json.dumps(dict(sorted(counts.items())))})
    data = pd.DataFrame(records)
    if data["team_id"].duplicated().any():
        raise ValueError("Duplicate official team key")
    data["performance"] = [performance(r, n) for r, n in zip(data["rank"], data["field_n"])]
    data["score_max"] = data["r1"]
    data["score_mean"] = data[["r1", "r2", "r3"]].sum(axis=1, min_count=3) / 3
    converter = CountryConverter()
    countries = {country: converter.convert(country, to="continent", not_found="Unknown")
                 for country in data["country"].unique() if country}
    data["geography"] = data["country"].map(countries).fillna("Unknown")
    if snapshot:
        snapshot.close()
    return pd.DataFrame(editions), data, pd.DataFrame(members_log), all_rosters


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(".private"))
    out = parser.parse_args().output
    out.mkdir(exist_ok=True, parents=True)
    editions, teams, members, rosters = assemble()
    editions.to_csv(out / "editions.csv", index=False)
    teams.to_csv(out / "teams.csv", index=False)
    members.to_csv(out / "members.csv", index=False)
    (out / "cphof_rosters.json").write_text(json.dumps(rosters, ensure_ascii=False, indent=2) + "\n")
    print(editions[["edition", "ranked_teams", "complete_rosters", "complete_cases"]].to_string(index=False))


if __name__ == "__main__":
    main()
