"""Build a dated War Room consensus from public mocks. Requires requests and beautifulsoup4."""
from collections import defaultdict
from datetime import datetime
import json
from pathlib import Path
import re
import unicodedata
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
import requests

YEAR = 2027
DEST = Path(__file__).resolve().parents[1] / "docs/war-room/mock-draft.js"
DRAFTTEK = f"https://www.drafttek.com/{YEAR}-NFL-Mock-Draft/{YEAR}-NFL-Mock-Draft-Round-{{}}.asp"
TANKATHON = "https://www.tankathon.com/nfl/mock-draft"
WALTER = f"https://walterfootball.com/draft{YEAR}{{}}.php"
SOURCES = {"Drafttek": DRAFTTEK.format(1), "Tankathon": TANKATHON, "WalterFootball": WALTER.format("")}
# Provisional groupings for ADL filters, superseded by actual MFL positions.
POSITIONS = {p: p for p in "QB RB WR TE PK PN DT DE LB CB S".split()}
POSITIONS.update(WRS="WR", EDGE="DE", DL5T="DE", DL1T="DT", DL3T="DT", DL="DT",
                 ILB="LB", OLB="LB", CBN="CB", K="PK", P="PN")
OFFENSIVE_LINE = {"OT", "OL", "OG", "OC", "C", "G", "IOL"}


def page(url):
    response = requests.get(url, timeout=25)
    response.raise_for_status()
    soup = BeautifulSoup(response.content, "html.parser")
    if str(YEAR) not in soup.title.get_text():
        raise ValueError(f"Wrong draft year on {url}")
    return soup


def selections():
    for start in (1, 2, 4, 6):
        for card in page(DRAFTTEK.format(start)).select(".pick-card"):
            fields = card.select(".pick-school-pos span")
            yield ("Drafttek", int(card.select_one(".pick-num").text),
                   card.select_one(".pick-player-name").text.strip(), fields[-1].text.strip(), fields[0].text.strip())
    for row in page(TANKATHON).select(".mock-row.nfl"):
        pos, school = row.select_one(".mock-row-school-position").text.strip().split(" | ")
        yield ("Tankathon", int(row.select_one(".mock-row-pick-number").text),
               row.select_one(".mock-row-name").text.strip(), pos, school)
    for suffix, offset, size in [("", 0, 16), ("_1", 16, 16), ("_2", 32, 32)]:
        rows = page(WALTER.format(suffix)).select(".player-info > strong")
        if len(rows) != size:
            raise ValueError("Check WalterFootball round boundaries")
        for pick, row in enumerate(rows, offset + 1):
            for team in row.select(".wf-teamhub-link"):
                team.decompose()
            text = " ".join(row.get_text().split()).lstrip(": ")
            yield ("WalterFootball", pick, *text.split(", ", 2))


def identity(name):
    normalized = unicodedata.normalize("NFKD", name.lower())
    return re.sub("[^a-z]", "", re.sub(r" +(?:jr\.?|sr\.?|ii|iii|iv|v)$", "", normalized))


def consensus(rows):
    prospects = defaultdict(dict)
    counts = defaultdict(int)
    for source, pick, name, pos, school in rows:
        counts[source] += 1
        # WalterFootball spells Clemson DE Will Heldt's surname "Heidt" at pick 38.
        if (source, name, pos, school) == ("WalterFootball", "Will Heidt", "DE", "Clemson"):
            name = "Will Heldt"
        entries = prospects[identity(name)]
        if pick != counts[source] or source in entries:
            raise ValueError(f"Check duplicate player or pick sequence at {source} #{pick}: {name}")
        entries[source] = (pick, name, pos, school)
    if counts["Drafttek"] < 250 or counts["Tankathon"] < 96 or counts["WalterFootball"] != 64:
        raise ValueError(f"Incomplete mocks: {counts}")
    players = []
    for entries in prospects.values():
        if len(entries) < 2:
            continue
        # Prefer the deepest mock for position, then Tankathon.
        _, name, pos, school = next(iter(entries.values()))
        pos = pos.split("/")[0]
        if pos in OFFENSIVE_LINE:
            continue
        schools = {r[3].removesuffix(" (FL)") for r in entries.values()} - {"Transfer"}
        if len(schools) != 1:
            raise ValueError(f"Review college match for {name}: {schools}")
        if school == "Transfer":
            school = next(iter(schools))
        picks = {s: r[0] for s, r in entries.items()}
        players.append(dict(name=name, pos=POSITIONS[pos], school=school, picks=picks))
    if len(players) < 96:
        raise ValueError("Too few consensus players to cover an ADL draft")
    return sorted(players, key=lambda p: (sum(p["picks"].values()) / len(p["picks"]),
                                          -len(p["picks"]), p["name"]))


if __name__ == "__main__":
    board = dict(year=YEAR, date=datetime.now(ZoneInfo("America/New_York")).date().isoformat(),
                 sources=SOURCES, players=consensus(selections()))
    DEST.write_text("window.ADL_MOCK_DRAFT = " + json.dumps(board, ensure_ascii=False, indent=2) + ";\n",
                    encoding="utf-8")
    print(f"Saved {len(board['players'])} consensus prospects for {YEAR}")
