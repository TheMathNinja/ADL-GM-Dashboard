"""Public college profiles and declaration checks for the projected board."""
from datetime import date
from html import unescape
import json
import re
import subprocess
import time
import unicodedata
from urllib.parse import urlencode

if __package__:
    from . import war_room_ages
else:
    import war_room_ages

TRACKER = "https://draftanomics.com/declarations"
ROSTER = "https://site.api.espn.com/apis/site/v2/sports/football/college-football/teams"
WIKI = "https://en.wikipedia.org/w/api.php"
# School-specific aliases, including two duplicate Nutshell listings.
SPELLINGS = {("Indiana", "Amare Farrell"): "Amare Ferrell",
             ("Houston", "Patrick Overmeyer"): "Patrick Overmyer"}
PERSON = {("Miami (FL)", "OJ Frederique Jr."): "Romanas Frederique Jr.",
          ("Notre Dame", "Tae Johnson"): "Brauntae Johnson",
          ("South Carolina", 'Fred "JayR" Johnson'): "Fred Johnson"}


def get(url, seconds=8):
    return subprocess.check_output(["curl", "-fsSL", "--max-time", str(seconds),
        "-A", "ADLWarRoom/1.0 (https://github.com/TheMathNinja/ADL-GM-Dashboard)", url], text=True)


def key(name, school):
    name = SPELLINGS.get((school, name), PERSON.get((school, name), name))
    def clean(s):
        return re.sub("[^a-z]", "", unicodedata.normalize("NFKD", s.lower()))
    return clean(school), re.sub("(?:jr|sr|iii|ii|iv)$", "", clean(name))


def declarations(html, year):
    if not re.search(fr"<title[^>]*>{year} NFL Draft Declarations", html, re.I):
        raise ValueError("Wrong Draftanomics draft class")
    players = {}
    for row in re.findall(r"<tr\b[^>]*data-tracker-row.*?</tr>", html, re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        name, _, school = [unescape(re.sub("<[^>]*>", "", c)).strip() for c in cells[:3]]
        if not name or not school:
            raise ValueError("Incomplete Draftanomics identity")
        statuses = set(re.findall('data-status="([^"]+)"', row))
        status = next((s for s in ("returning", "declared", "transfer") if s in statuses), "unknown")
        identity = key(name, school)
        if players.setdefault(identity, status) != status:
            raise ValueError("Conflicting Draftanomics statuses")
    if len(players) < 30 or "declared" not in players.values():
        raise ValueError("Incomplete Draftanomics tracker")
    return players


def eligible(players, tracker):
    kept, excluded = [], 0
    seen = set()
    for player in players:
        k = key(player["name"], player["school"])
        if k in seen:
            raise ValueError("Duplicate prospect after normalization")
        seen.add(k)
        if tracker.get(k) in ("returning", "transfer"):
            excluded += 1
        else:
            kept.append(player)
    return kept, excluded


def add_roster(rows, data, season, club):
    if data["season"]["year"] != season or str(data["team"]["id"]) != str(club):
        raise ValueError("Check ESPN team and season")
    for p in rows:
        matches = [a for g in data["athletes"] for a in g["items"]
                   if key(a["fullName"], p["school"]) == key(p["name"], p["school"])]
        if len(matches) != 1:
            continue
        a = matches[0]
        if not str(a["id"]).isdigit():
            continue
        p["espn"] = str(a["id"])
        if 60 <= (a.get("height") or 0) <= 90:
            p["height"] = round(a["height"])
        if 120 <= (a.get("weight") or 0) <= 450:
            p["weight"] = round(a["weight"])


def ages(athletes, pages, today, dates=None):
    # An exact ESPN identifier avoids namesakes. No birth dates go into the published snapshot.
    for page in pages:
        if not page.get("revisions"):
            continue
        text = page["revisions"][0]["*"]
        ref = re.search(r"^\|\s*espn\s*=\s*(\d+)\s*$", text, re.I | re.M)
        pid = ref[1] if ref else None
        if not pid and page["title"] == "Cam Coleman" and "Texas Longhorns" in text and "Wide receiver" in text:
            pid = "5079376"
        birth = re.search(r"\|\s*birth_date\s*=\s*\{\{birth date(?: and age)?\s*\|\s*(\d{4})\s*\|\s*(\d{1,2})\s*\|\s*(\d{1,2})\s*[|}]", text, re.I)
        if not birth or pid not in athletes:
            continue
        born = date(*map(int, birth.groups()))
        age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
        if 18 <= age <= 32:
            person = athletes[pid]
            person["article"] = page["title"]
            if dates is None:
                person["age"] = age
            else:
                dates.setdefault(pid, {})["wiki"] = born
                for domain, label in (("nfldraftbuzz.com", "buzz"), ("dynastyleaguefootball.com", "dlf")):
                    if domain in text.lower():
                        person["ageLinked"] = label
                        break
                else:
                    person.pop("ageLinked", None)


def enrich(players, previous, clubs, today, year):
    old = {key(p["name"], p["school"]): p for p in previous}
    missing = {}
    for p in players:
        last = old.get(key(p["name"], p["school"]), {})
        for field in ("espn", "height", "weight", "article", "ageSources", "ageTenths", "ageLinked", "ageFlag"):
            if field in last:
                p[field] = last[field]
        if "espn" not in p:
            club = clubs.get(p["school"])
            if isinstance(club, int):
                missing.setdefault(club, []).append(p)
    # Reuse verified college profiles. Bound optional requests and leave gaps on failure.
    deadline = time.monotonic() + 60
    for club, rows in list(missing.items())[:12]:
        if time.monotonic() > deadline:
            break
        try:
            data = json.loads(get(f"{ROSTER}/{club}/roster?season={year-1}&limit=500"))
            add_roster(rows, data, year-1, club)
        except (subprocess.SubprocessError, ValueError, KeyError, TypeError):
            print("ESPN roster unavailable", club)
    athletes = {p["espn"]: p for p in players if p.get("espn")}
    if len(athletes) != sum("espn" in p for p in players):
        raise ValueError("Duplicate ESPN athlete")
    dates = {}
    titles = list(dict.fromkeys(p.get("article", p["name"]) for p in athletes.values()))
    for start in range(0, len(titles), 40):
        if time.monotonic() > deadline:
            break
        params = dict(action="query", prop="revisions", format="json", rvprop="content",
                      rvsection=0, redirects=1, titles="|".join(titles[start:start+40]))
        try:
            time.sleep(1)
            result = json.loads(get(WIKI + "?" + urlencode(params)))
            ages(athletes, result["query"]["pages"].values(), today, dates)
        except (subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError):
            print("Biography batch unavailable, retaining verified ages")
            break
    war_room_ages.refresh(athletes, today, year, get, dates)
