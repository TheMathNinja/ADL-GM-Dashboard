"""Vercel entry point for a read-only Gameday forecast preview."""
import json
import math
from concurrent.futures import ThreadPoolExecutor
import sys
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from collect_live_bonus import Collector

seed_manifest = json.loads((ROOT / "docs/bonus-games/matchups/index.json").read_text(encoding="utf-8"))
LEAGUE = seed_manifest["league"]
ORIGIN = "https://themathninja.github.io"
PAGES = f"{ORIGIN}/{LEAGUE}-GM-Dashboard"
lock = Lock()
collector = None
publication = None
publication_checked = float("-inf")
last_success = None
last_failure = float("-inf")


def published_json(path):
    request = Request(f"{PAGES}/{path}", headers={"Cache-Control": "no-cache"})
    with urlopen(request, timeout=8) as response:
        return json.load(response)


def read_publication():
    global publication, publication_checked
    if publication and monotonic() - publication_checked < 10:
        return publication
    current = published_json("bonus-games/matchups/index.json")
    week = current.get("currentWeek")
    if (current.get("league") != LEAGUE or type(week) is not int or not 1 <= week <= 17
            or current.get("publishedThroughWeek") != week - 1 or week not in current.get("weeks", [])
            or not current.get("generatedAt") or not current.get("season")):
        raise ValueError("Incomplete Gameday publication")
    if publication and current["generatedAt"] < publication["generatedAt"]:
        raise ValueError("Older Gameday publication returned")
    publication, publication_checked = current, monotonic()
    return current


def prepare_inputs(active, week):
    feeds = [
        ("league", "", 3600),
        ("players", "&DETAILS=1", 21600),
        ("rosters", "", 300),
        ("projectedScores", f"&W={week}", 300),
    ]
    for prior in range(1, week):
        feeds.extend((
            ("weeklyResults", f"&W={prior}", 1200),
            ("playerScores", f"&W={prior}&COUNT=10000", 1200),
        ))
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda entry: active.get(*entry), feeds))

def validate(snapshot, season, week):
    if (snapshot["league"], snapshot["season"], snapshot["week"]) != (LEAGUE, season, week):
        raise ValueError("Wrong forecast week")
    if snapshot.get("liveProbabilityUnavailable") or not snapshot.get("liveProbabilityModel"):
        raise ValueError("Forecast probabilities unavailable")
    teams = {club["id"]: club for club in snapshot["teams"]}
    if len(snapshot["teams"]) != 32 or len(teams) != 32:
        raise ValueError("Incomplete league")
    for club in teams.values():
        starters = club["starters"]
        if len({p["id"] for p in starters}) != len(starters):
            raise ValueError("Duplicate starter")
        if not math.isclose(club["score"], sum(p["score"] for p in starters), abs_tol=.051):
            raise ValueError("Starter points and team points differ")
        if not math.isclose(club["projectedScore"], sum(p["liveProjection"] for p in starters), abs_tol=.000002):
            raise ValueError("Starter projections and team projection differ")
        if set(club.get("liveMatchups", {})) != set(club["opponentIds"]):
            raise ValueError("Missing matchup probabilities")
        for other, odds in club["liveMatchups"].items():
            reciprocal = teams[other]["liveMatchups"][club["id"]]
            if any(not 0 <= value <= 1 for value in odds.values()) or not math.isclose(sum(odds.values()), 1):
                raise ValueError("Invalid probabilities")
            if odds["win"] != reciprocal["loss"] or odds["tie"] != reciprocal["tie"]:
                raise ValueError("Opponents have inconsistent probabilities")
    if week in (14, 16) and not any(club.get("postseasonWin") for club in teams.values()):
        raise ValueError("Missing deciding-leg probabilities")


def forecast(requested_week):
    global collector, last_success, last_failure
    with lock:
        if monotonic() - last_failure < 15:
            raise RuntimeError("Refresh temporarily unavailable")
        try:
            current = read_publication()
            season, week = current["season"], current["currentWeek"]
            version = (season, week, current["generatedAt"])
            if requested_week != week:
                return None
            if last_success and last_success[0] == version and monotonic() - last_success[1] < 5:
                return last_success[2]
            if collector is None or collector[0] != version:
                active = Collector(LEAGUE, season, minimum_week=week)
                postseason_context = None
                if week in (14, 15, 16):
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        bracket, standings = pool.map(published_json, (
                            "playoff-picture/bracket-data.json", "bonus-games/snapshots.json",
                        ))
                    if (bracket.get("completedWeek") != week - 1
                            or bracket.get("season") != season or bracket.get("league") != LEAGUE):
                        raise ValueError("Playoff bracket is still updating")
                    postseason_context = bracket, standings
                collector = version, active, postseason_context
            _, active, postseason_context = collector
            for key in list(active.cache):
                if key[0] in {"rosters", "projectedScores", "scoring-details"}:
                    del active.cache[key]
            prepare_inputs(active, week)
            snapshot = active.collect(requested_week=week, include_bonus=False, postseason_context=postseason_context)
            validate(snapshot, season, week)
            snapshot["publicationGeneratedAt"] = current["generatedAt"]
            payload = json.dumps(snapshot, allow_nan=False, separators=(",", ":")).encode()
            if len(payload) > 4_000_000:
                raise ValueError("Forecast response exceeds hosting limit")
        except Exception:
            last_failure = monotonic()
            raise
        last_success = version, monotonic(), payload
        return payload

def app(environ, start_response):
    query = parse_qs(environ.get("QUERY_STRING", ""))
    if environ.get("REQUEST_METHOD") != "GET":
        status, payload = "405 Method Not Allowed", b'{"error":"Read-only endpoint"}'
    elif environ.get("PATH_INFO") != "/api/forecast":
        status, payload = "404 Not Found", b'{"error":"Unknown route"}'
    elif query.get("league") != [LEAGUE] or query.get("week", [""])[0] not in {str(w) for w in range(1, 18)}:
        status, payload = "409 Conflict", b'{"error":"Forecast version does not match the requested league and week"}'
    else:
        try:
            payload = forecast(int(query["week"][0]))
        except Exception as error:
            print(f"{LEAGUE} forecast failed: {type(error).__name__}: {error}", flush=True)
            status, payload = "503 Service Unavailable", b'{"error":"Complete forecast temporarily unavailable"}'
        else:
            status = "200 OK" if payload is not None else "409 Conflict"
            if payload is None:
                payload = b'{"error":"Forecast version does not match the requested week"}'
    headers = [("Content-Type", "application/json"), ("Cache-Control", "no-store"), ("Vary", "Origin")]
    if environ.get("HTTP_ORIGIN") == ORIGIN:
        headers.append(("Access-Control-Allow-Origin", ORIGIN))
    start_response(status, headers)
    return [payload]