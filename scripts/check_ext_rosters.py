"""Compare the published roster with MFL before starting a costly rebuild."""
if __package__:
    from .mfl_budget import guarded_open, CoordinationError
else:
    from mfl_budget import guarded_open, CoordinationError
import csv
import json
import os
import socket
import time
from http.client import IncompleteRead
from urllib.error import HTTPError, URLError
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.request import urlopen


def fetch(season, endpoint):
    # Retry only the failed public read, never the downstream rebuild.
    # Start on the live ADL server to avoid an extra redirect and permit.
    hosts = ("www46", "www46", "api", "api")
    for attempt, host in enumerate(hosts):
        url = f"https://{host}.myfantasyleague.com/{season}/export?TYPE={endpoint}&L=60206&JSON=1"
        try:
            with guarded_open(urlopen, url, timeout=15) as response:
                result = json.load(response)
            if endpoint == "league" and str(result["league"]["id"]) != "60206":
                raise ValueError("Unexpected MFL league")
            return result
        except CoordinationError as exc:
            # One delayed probe only. Every send still needs a fresh permit.
            if attempt or str(exc) != "MFL coordinator unavailable; request withheld":
                raise
            print("Temporary coordinator outage. Retrying the guarded read once in 65 seconds.")
            time.sleep(65)
        except (OSError, URLError, IncompleteRead, json.JSONDecodeError) as exc:
            if isinstance(exc, HTTPError):
                exc.close()
                if (exc.code not in {408, 500, 502, 503, 504, 520, 521, 522, 524}
                        or (exc.headers and exc.headers.get("Retry-After") is not None)):
                    raise
            else:
                cause = getattr(exc, "reason", exc)
                if not (isinstance(cause, (TimeoutError, ConnectionError, IncompleteRead, json.JSONDecodeError))
                        or isinstance(cause, socket.gaierror) and cause.errno == socket.EAI_AGAIN):
                    raise
            if attempt == len(hosts) - 1:
                raise
            print(f"MFL {endpoint} read failed ({type(exc).__name__}). Retrying read {attempt + 2}/4.")
            time.sleep((2, 6, 15)[attempt])


def changed(rows, league, rosters):
    teams = {f["id"]: f["name"] for f in league["league"]["franchises"]["franchise"]}
    clubs = rosters["rosters"]["franchise"]
    if len(teams) != 32 or len(clubs) != 32 or {f["id"] for f in clubs} != teams.keys():
        raise ValueError("Incomplete MFL franchise list")
    statuses = {"ROSTER": "Active", "ACTIVE_ROSTER": "Active", "TAXI_SQUAD": "Taxi"}
    live = {}
    pending = 0
    for club in clubs:
        if not club["player"]:
            raise ValueError("Empty MFL roster")
        included = 0
        for p in club["player"]:
            # Match normalize_rosters in R/roster_source.R. The EXT cache excludes
            # pending terms. A later complete row becomes a detectable addition.
            salary, years = p.get("salary"), p.get("contractYear")
            try:
                amount = None if salary is None or not str(salary).strip() else Decimal(str(salary))
                term = None if years is None or not str(years).strip() else int(str(years))
            except (InvalidOperation, ValueError):
                raise ValueError("Malformed MFL contract terms") from None
            if amount is not None and not amount.is_finite():
                raise ValueError("Non-finite MFL salary")
            if amount is None or term is None:
                pending += 1
                continue
            included += 1
            status = p["status"]
            live[teams[club["id"]], p["id"]] = (
                amount, term, p.get("contractInfo", "").strip(),
                statuses.get(status, status))
        if not included:
            raise ValueError("No complete MFL contracts for a franchise")
    if pending:
        print(f"EXT excludes {pending} pending MFL contracts. Next comparison will recheck them.")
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
