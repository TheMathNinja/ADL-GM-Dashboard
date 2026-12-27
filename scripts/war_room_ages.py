"""Resolve 2027 age evidence. Only publish completed years and source labels."""
from collections import Counter
from datetime import date, datetime, timedelta
from html import unescape
from pathlib import Path
import json
import re
import subprocess
import time
import unicodedata

DLF = "https://dynastyleaguefootball.com/devy-age-table/?draft="
REGISTRY = Path(__file__).with_name("war_room_age_sources.json")
SOURCES = ("school", "dlf", "buzz", "wiki")
# Reviewed ties. Matayo's family birthday statement supports the Buzz year.
# For Rappleyea keep the previously published age from Buzz via Wikipedia.
TIES = {"4871052": "buzz", "4899484": "buzz"}
FETCH_ERRORS = (subprocess.SubprocessError, ValueError, IndexError, KeyError, TypeError)


def age_on(born, today):
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def age_tenths(born, today):
    """Round the elapsed fraction of the birthday year to the nearest tenth."""
    years = age_on(born, today)
    def anniversary(year):
        if born.month == 2 and born.day == 29:
            return date(year, 2, 28) + timedelta(days=1)
        return born.replace(year=year)
    start = anniversary(born.year + years)
    duration = (anniversary(born.year + years + 1) - start).days
    return 10 * years + (20 * (today - start).days + duration) // (2 * duration)


def clean(value):
    return re.sub("[^a-z]", "", unicodedata.normalize("NFKD", value.lower()))


def identity(name, school):
    school = {"mississippi": "olemiss", "miamiflorida": "miamifl", "miami": "miamifl"}.get(clean(school), clean(school))
    return school, re.sub("(?:jr|sr|iii|ii|iv)$", "", clean(name))


def plain(html):
    text = re.sub(r"<(script|style)\b.*?</\1>", "", html, flags=re.I | re.S)
    return " ".join(unescape(re.sub("<[^>]*>", " ", text)).split())


def dlf_table(html, year):
    found = {}
    for row in re.findall(r'<tr class="devy-table-body">(.*?)</tr>', html, re.S):
        cells = [plain(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != 6 or cells[1] != str(year) or not cells[4]:
            continue
        last, first = cells[2].split(", ", 1)
        key = identity(first + " " + last, cells[3])
        value = date.fromisoformat(cells[4])
        if found.setdefault(key, value) != value:
            raise ValueError("Ambiguous DLF age")
    if not found:
        raise ValueError("No records for this draft")
    return found


def profile_date(kind, html, record):
    if kind == "buzz":
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
            item = json.loads(block)
            if isinstance(item, dict) and item.get("@type") == "Person" and identity(
                    item["name"], item["affiliation"]["name"]) == identity(record["name"], record["college"]):
                return date.fromisoformat(item["birthDate"])
    else:
        title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        if not title or identity(record["name"], "")[1] not in clean(plain(title[1])):
            raise ValueError("Unexpected college profile")
        text = plain(html)
        match = re.search(r"\b(?:born(?: on)?|birthday(?: is|:)?)\s+([a-z]{3,9})\.? (\d{1,2})\s*(?:st|nd|rd|th)?\s*,?\s*(20\d\d)", text, re.I)
        if match:
            return datetime.strptime(f"{match[1][:3]} {match[2]} {match[3]}", "%b %d %Y").date()
        match = re.search(r"\bborn (\d{1,2}/\d{1,2}/20\d\d)", text, re.I)
        if match:
            return datetime.strptime(match[1], "%m/%d/%Y").date()
    raise ValueError("No confirmed date on profile")


def resolve(player, dates, today):
    """Keep prior evidence on outages. Reconcile dates only when all sources are fresh."""
    evidence = dict(player.get("ageSources", {}))
    fresh = {s: d for s, d in dates.items() if s in SOURCES and 18 <= age_on(d, today) <= 32}
    evidence.update({s: age_on(d, today) for s, d in fresh.items()})
    if not evidence:
        return
    shared = player.get("ageLinked")
    independent = [s for s in SOURCES if s in evidence and not (s == "wiki" and shared in evidence)]
    votes = Counter(evidence[s] for s in independent)
    pick = max(independent, key=lambda s: (votes[evidence[s]], s == TIES.get(player["espn"])))
    if "school" in evidence:
        pick = "school"
    player["ageSources"] = {s: evidence[s] for s in SOURCES if s in evidence}
    # Keep whole years for the original source vote and dispute flags.
    tenths = dict(player.get("ageTenths", {}))
    tenths.update({k: age_tenths(d, today) for k, d in fresh.items()})
    player["ageTenths"] = {k: tenths[k] for k in player["ageSources"] if k in tenths}
    player["ageSource"] = pick
    player["age"] = evidence[pick]
    if len(set(evidence.values())) > 1:
        player["ageFlag"] = "age"
    elif len(set(fresh.values())) > 1:
        player["ageFlag"] = "date"
    elif fresh.keys() == evidence.keys():
        player.pop("ageFlag", None)
    elif player.get("ageFlag"):
        player["ageFlag"] = "date"


# First Tuesday of the review week. Week zero holds the Dec 27 snapshot.
REVIEW_WEEK = date(2026, 12, 22)


def apply_checkpoints(player, fresh, today, groups):
    """Use reviewed age changes on Tuesdays when a provider is unavailable.

    Each group originally agreed on the full date. An available member can
    confirm the change earlier during daily runs. Never replace live evidence.
    """
    for group in groups:
        year, week = map(int, group["week"].split("-W"))
        check = date.fromisocalendar(year, week, 2)
        turns = group["turns"]
        sources = group["sources"]
        confirmed = any(k in fresh and age_on(fresh[k], today) == turns
                        for k in sources)
        # A reviewed group agreed on the original date. During an outage use
        # a live match, or Tuesday checkpoints with no individual birth dates.
        rounded = {age_tenths(fresh[k], today) for k in sources
                   if k in fresh and 18 <= age_on(fresh[k], today) <= 32}
        fallback = None
        if len(rounded) == 1:
            fallback = next(iter(rounded))
        elif "startTenths" in group:
            elapsed = (today - REVIEW_WEEK).days // 7
            fallback = group["startTenths"] + sum(w <= elapsed for w in group["changeWeeks"])
        for k in sources:
            if k in fresh and 18 <= age_on(fresh[k], today) <= 32:
                continue
            if fallback is not None:
                prior = player.setdefault("ageTenths", {}).get(k)
                # Do not roll back an earlier live update during a daily run.
                if rounded or prior != fallback + 1:
                    player["ageTenths"][k] = fallback
            previous = player.get("ageSources", {}).get(k)
            if previous is None or previous == turns - 1:
                player.setdefault("ageSources", {})[k] = (
                    turns if today >= check or confirmed else turns - 1)


def refresh(athletes, today, year, get, dates):
    registry = json.loads(REGISTRY.read_text()) if year == 2027 else {}
    try:
        table = dlf_table(get(DLF + str(year)), year)
    except FETCH_ERRORS:
        print("DLF unavailable, retaining previous evidence")
        table = {}
    # Recheck individual profiles around birthdays, through the next weekly run,
    # and whenever their evidence is missing or disputed. Rotate the rest.
    months = {today.month, (today - timedelta(days=7)).month}
    next_week = (today - REVIEW_WEEK).days // 7 + 1
    pending = []
    reviewed = {}
    for pid, player in athletes.items():
        known = player.get("ageSources", {})
        source = table.get(identity(player["name"], player["school"]))
        fresh = dates.setdefault(pid, {})
        if source:
            fresh["dlf"] = source
        record = registry.get(pid)
        if not record or identity(record["name"], record["college"]) != identity(player["name"], player["school"]):
            continue
        reviewed[pid] = record["ageWeeks"]
        changed = any(age_on(d, today) != known.get(k) for k, d in fresh.items())
        for kind in ("school", "buzz"):
            if kind not in record:
                continue
            due = record[kind]["month"] in months or kind not in known or changed
            # Use a period coprime to seven so Tuesday runs cycle through all groups.
            due |= any(kind in g["sources"] and next_week in g["changeWeeks"]
                       and not any(k in fresh for k in g["sources"]) for g in reviewed[pid])
            if due or player.get("ageFlag") or int(pid) % 29 == today.toordinal() % 29:
                pending.append((not due, pid, kind))
    deadline = time.monotonic() + 60
    last_buzz = 0
    for _, pid, kind in sorted(pending):
        if time.monotonic() >= deadline:
            break
        record = registry[pid]
        if kind == "buzz":
            time.sleep(max(0, last_buzz + 0.8 - time.monotonic()))
            last_buzz = time.monotonic()
        try:
            dates[pid][kind] = profile_date(kind, get(record[kind]["url"]), record)
        except FETCH_ERRORS:
            print("Retaining previous profile evidence", kind, pid)
    for pid, player in athletes.items():
        apply_checkpoints(player, dates[pid], today, reviewed.get(pid, []))
        resolve(player, dates[pid], today)
    print("Age coverage", sum("age" in p for p in athletes.values()), "profiles with flags",
          sum("ageFlag" in p for p in athletes.values()))
