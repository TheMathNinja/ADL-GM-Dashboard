"""Compare the published roster with MFL before starting a costly rebuild."""
import csv
import json
import os
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen


def fetch(season, endpoint):
    url = f"https://api.myfantasyleague.com/{season}/export?TYPE={endpoint}&L=60206&JSON=1"
    with urlopen(url, timeout=30) as response:
        return json.load(response)


def changed(rows, league, rosters):
    teams = {f["id"]: f["name"] for f in league["league"]["franchises"]["franchise"]}
    clubs = rosters["rosters"]["franchise"]
    if len(teams) != 32 or {f["id"] for f in clubs} != teams.keys():
        raise ValueError("Incomplete MFL franchise list")
    statuses = {"ROSTER": "Active", "ACTIVE_ROSTER": "Active", "TAXI_SQUAD": "Taxi"}
    live = {}
    for club in clubs:
        if not club["player"]:
            raise ValueError("Empty MFL roster")
        for p in club["player"]:
            status = p["status"]
            live[teams[club["id"]], p["id"]] = (
                Decimal(p["salary"]), int(p["contractYear"]), p.get("contractInfo", "").strip(),
                statuses.get(status, status))
    saved = {(r["franchise_name"], r["player_id"]): (
        Decimal(r["prev_salary"]), int(r["prev_years"]), r["contract"].strip(), r["roster_status"])
        for r in rows}
    return live != saved


if __name__ == "__main__":
    with Path("data/roster_metadata.csv").open() as metadata:
        season = int(next(csv.DictReader(metadata))["season"])
    with Path("data/current_rosters.csv").open() as snapshot:
        refresh = changed(csv.DictReader(snapshot), fetch(season, "league"), fetch(season, "rosters"))
    print(f"Roster changes detected: {refresh}")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            print(f"changed={str(refresh).lower()}", file=output)
