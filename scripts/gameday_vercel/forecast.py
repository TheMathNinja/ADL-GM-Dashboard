"""Vercel entry point for a read-only Gameday forecast preview."""
import json
import math
import gzip
import hmac
import os
from concurrent.futures import ThreadPoolExecutor, wait
import sys
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from collect_live_bonus import Collector, verified_starters, weekly_opponents
from datetime import datetime, timezone
from copy import deepcopy
from collect_live_bonus import (franchises, many, current_player_score, game_clock,
    valid_espn_clock, starter_progress, record_clock_observation, unavailable_status)
from live_unit_status import annotate_player, unit_summary
from live_continuous_nig import projected_points
from live_win_probability import load_model, add_probabilities
from mfl_stat_details import details_from_raw, raw_stats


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

    ]
    active.use_history=True
    for prior in range(week if active.verified_history(week) else 1, week):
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


# One full refresh per worker. A slow metadata read must not hold the live route.
workers = ThreadPoolExecutor(max_workers=6)
pending = None


def age(stamp):
    return (datetime.now(timezone.utc) - datetime.fromisoformat(stamp)).total_seconds()


# Only the two public NFL inputs are shared. League scoring, lineups and
# credentials never enter this payload. Keep direct upstream fallbacks.
feed_lock = Lock()
feed_cache = None


def upstream_inputs(season, week):
    def read(url):
        with urlopen(Request(url,headers={"User-Agent":"GM-Dashboard-Live-Bonus-Watch/1.0"}),timeout=3) as r:
            body = r.read()
        return gzip.decompress(body) if body.startswith(b"\x1f\x8b") else body

    urls = {"raw":f"https://api.myfantasyleague.com/fflnetdynamic{season}/live_stats_idp_{week:02d}.txt",
            "events":f"https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates={season}&week={week}&seasontype=2"}
    result = dict(season=season,week=week,checked=datetime.now(timezone.utc).isoformat())
    jobs = {k:workers.submit(read,v) for k,v in urls.items()}
    done,_ = wait(jobs.values(),timeout=3.5)
    for k,j in jobs.items():
        if j not in done or j.exception():
            continue
        try:
            if k=="raw":
                text=j.result().decode("utf8",errors="replace")
                _,stamp=raw_stats(text)
                if stamp and -10 <= age(stamp) <= 60:
                    result[k]=text
            else:
                events=json.loads(j.result())["events"]
                if events:
                    result[k]=events
        except (ValueError,KeyError,TypeError):
            continue
    return result


def shared_inputs(season, week):
    global feed_cache
    with feed_lock:
        if feed_cache and (feed_cache["season"],feed_cache["week"])==(season,week) and 0<=age(feed_cache["checked"])<20:
            return feed_cache
        if LEAGUE=="ADL":
            data=upstream_inputs(season,week)
        else:
            token=os.environ.get("GAMEDAY_SHARED_FEEDS")
            if not token:
                return {}
            req=Request(f"https://adl-gameday-forecast.vercel.app/api/forecast?feeds={season}&week={week}",
                        headers={"X-Gameday-Feed":token})
            try:
                with urlopen(req,timeout=4) as response:
                    data=json.load(response)
                if (data["season"],data["week"])!=(season,week) or not -3<=age(data["checked"])<20:
                    return {}
            except (OSError,ValueError,KeyError,TypeError):
                return {}
        feed_cache=data
        return data


def previous_inputs(version):
    season, week, generated = version
    if last_success and last_success[0]==version and monotonic()-last_success[1]<100:
        return json.loads(last_success[2])
    try:
        return cached_inputs(version, locks_only=True)
    except (OSError,ValueError,KeyError,TypeError):
        return None


def cached_inputs(version, locks_only=False, current=False):
    season, week, generated = version
    if not locks_only and last_success and last_success[0] == version and monotonic() - last_success[1] < 120:
        base = json.loads(last_success[2])
    else:
        url = f"https://raw.githubusercontent.com/TheMathNinja/{LEAGUE}-GM-Dashboard/live-bonus-watch/gameday.json"
        try:
            with urlopen(Request(url, headers={"Cache-Control":"no-cache"}), timeout=4) as response:
                base = json.load(response)
        except (OSError,ValueError):
            # A versioned, read-only deployment seed survives worker eviction.
            # No seed score or clock can be served without current verification.
            with gzip.open(ROOT / "data/forecast-seed.json.gz","rt") as handle:
                base=json.load(handle)
    validate(base, season, week)
    origin = base.get("inputsAsOf", base["fetchedAt"])
    if (not 0 <= age(origin) <= (8*86400 if locks_only else 86400 if current else 1800) or origin < generated or
            base.get("publicationGeneratedAt", generated) != generated or
            base["liveProbabilityModel"]["parameters"] != load_model(LEAGUE)):
        raise ValueError("Cached forecast is expired or incompatible")
    base.pop("priorYtd",None)
    base["inputsAsOf"] = origin
    return base


def scoreboard(base):
    # Recover only the schedule from the snapshot. Never reuse an old game clock.
    matches = [{"kickoff": row["kickoff"], "team": [{"id": x} for x in key.split("|")]}
               for key, row in base["clockDiagnostics"]["games"].items()
               if row.get("kickoff") and "|" in key]
    class Scheduled(Collector):
        def get(self, kind, *args, **kwargs):
            if kind != "nflSchedule":
                raise ValueError(kind)
            return {"matchup": matches}
    reader=Scheduled(LEAGUE,base["season"])
    reader.nfl_inputs=shared_inputs(base["season"],base["week"])
    return reader.game_states(base["week"])


def raw_details(base, lid):
    season, week = base["season"], base["week"]
    rules = json.loads((ROOT / "data" / "recovery_rules.json").read_text())
    if (rules["season"], rules["league"]) != (season, LEAGUE):
        raise ValueError("Wrong scoring rules")
    players = {p["id"]:p["position"] for t in base["teams"] for p in t["starters"] + t["bench"]}
    url = f"https://api.myfantasyleague.com/fflnetdynamic{season}/live_stats_idp_{week:02d}.txt"
    text=shared_inputs(season,week).get("raw")
    if not text:
        with urlopen(url, timeout=5) as response:
            text = response.read().decode("utf8", errors="replace")
    _, stamp = raw_stats(text)
    if not stamp or not -10 <= age(stamp) <= 60:
        raise ValueError("Delayed raw stats")
    labels = json.loads((ROOT / "data/mfl_stat_labels.json").read_text())
    return details_from_raw(text, rules["rules"], players, season, lid, week, labels)


def rebuild(base, games, live, details, context):
    week = base["week"]
    model = load_model(LEAGUE)
    now = datetime.now(timezone.utc).isoformat()
    clubs = franchises(live) if live else {}
    if live and int(live["week"]) != week:
        raise ValueError("Wrong live week")
    stamps = {p["sourceUpdatedAt"] for p in details.values()}
    if len(stamps) != 1 or not -10 <= age(next(iter(stamps))) <= 60:
        details = {}
    if details and next(iter(stamps)) < base["fetchedAt"]:
        details = {}
    if not clubs and not details:
        raise ValueError("No fresh scoring source")
    diag = dict(clockPolicy="ESPN-first-v1", games={}, mflCheckedAt=now)
    snapshot = {k:base[k] for k in ("league","season","week","sourceWeek","complete",
        "bonusComplete","injuries","injuriesCheckedAt","completed","unitOnFieldDefinition","inputsAsOf")}
    snapshot.update(kickoffPolicy="kickoff-v1",metadataPaused=base.get("metadataPaused",False))
    snapshot.update(teams=deepcopy(base["teams"]), provisional=True, clockDiagnostics=diag,
                    source="MFL live scores with cached forecast inputs", fetchedAt=now)
    if not clubs:
        stamp = next(iter(stamps))
        if stamp <= base["fetchedAt"]:
            raise ValueError("No newer raw scoring report")
        snapshot["fetchedAt"] = stamp
    for team in snapshot["teams"]:
        club = clubs.get(team["id"], {})
        rows = {p["id"]:p for p in many(club.get("players",{}).get("player"))}
        starters = team["starters"]
        ids = {p["id"] for p in starters}
        if clubs and ids != {i for i,r in rows.items() if r.get("status","").lower()=="starter"}:
            raise ValueError("Lineup changed; full refresh required")
        for p in starters + team["bench"]:
            pid = p["id"]
            if p["gameStatus"] == "Bye" or (not p.get("nflGame") and pid not in ids and pid not in rows):
                continue
            row, detail = rows.get(pid), details.get(pid)
            game = games.get(p["nflTeam"], {})
            seconds = int(row["gameSecondsRemaining"]) if row else None
            if p["gameStatus"] != "Final":
                if not row and (p["gameStatus"] == "Pregame" or not
                        (valid_espn_clock(game) or game.get("completed"))):
                    raise ValueError("Unverified lineup or clock")
                if not row and not detail and p["score"] != 0:
                    raise ValueError("Missing scoring record")
                p["seconds"], p["gameStatus"] = game_clock(seconds or 0, game)
                if (not detail and row and valid_espn_clock(game) and
                        abs(seconds - p["seconds"]) > 120 and pid in ids and
                        p["gameStatus"] != "Final"):
                    raise ValueError("Unconfirmed score and clock divergence")
                p["nflScoreboard"] = game.get("scoreboard", [])
                p["projectionSeconds"] = (0 if unavailable_status(p.get("injuryStatus"))
                    else 600 if p["gameStatus"].startswith("Awaiting") else p["seconds"])
                annotate_player(p, game)
            if p.get("nflGame") and (p["gameStatus"]=="Final" or valid_espn_clock(game)):
                p["kickoffLocked"]=True
            if row or detail:
                if row and row.get("score") in (None, ""):
                    raise ValueError("Missing live points")
                score, source, stamp = current_player_score(row or {}, detail)
                if not row and not stamp:
                    raise ValueError("Unverified raw points")
                if not detail and p["gameStatus"]=="Final" and score==p["score"]:
                    detail=p.get("scoringDetails")
                p.update(score=score, scoreSource=source, scoreUpdatedAt=stamp,
                         scoringDetails=detail, mflReportedScore=float(row["score"]) if row else None)
            p["liveProjection"] = round(projected_points(p, model), 6)
            if pid in ids:
                record_clock_observation(diag,p,seconds,game)
        team.pop("postseasonWin", None)
        team.update(score=round(sum(p["score"] for p in starters),1),
                    projectedScore=round(sum(p["liveProjection"] for p in starters),6),
                    mflReportedScore=float(club["score"]) if club else None,
                    potential=None, projectedPotential=None, potentialComplete=False,
                    liveMatchups={}, **starter_progress(starters), **unit_summary(starters))
    return add_probabilities(snapshot, model, include_bonus=False, postseason_context=context)


def current_scores(league, season, week):
    reader = Collector(league, season)
    reader.read_timeouts = (2,)
    try:
        feed = reader.get("liveScoring", f"&DETAILS=1&W={week}")
        franchises(feed)
        if int(feed["week"]) != week:
            raise ValueError("Unexpected week")
        return feed, datetime.now(timezone.utc).isoformat(), "MFL"
    except Exception as exc:
        print(league, "direct scoring unavailable:", type(exc).__name__, flush=True)
    # Same independent MFL relay as GameDay. Only accept a fresh scoring sample.
    url = ("https://mfl-live-refresh.fili-mikey.chatgpt.site/live?"
           f"league={league}&week={week}&refresh={int(datetime.now().timestamp()*1000)}")
    with urlopen(Request(url, headers={"Cache-Control":"no-cache"}), timeout=5) as response:
        data = json.load(response)
    if (data["league"], data["season"], data["week"]) != (league, season, week):
        raise ValueError("Wrong relay publication")
    times = [data[k] for k in ("scoresCheckedAt","lineupsCheckedAt","rostersCheckedAt","checkedAt")]
    if not all(-3 <= age(t) <= 30 for t in times):
        raise ValueError("Delayed relay sample")
    active = {t["id"]:{p["id"] for p in t["players"] if p["status"]=="ROSTER"} for t in data["rosters"]}
    rows = []
    for t in data["teams"]:
        if any(p["id"] not in active[t["id"]] for p in t["players"] if p["status"]=="starter"):
            raise ValueError("Ineligible starter")
        rows.append(dict(id=t["id"],score=t["score"],players=dict(player=t["players"])))
    if len(rows)!=32:
        raise ValueError("Incomplete relay sample")
    return dict(week=week,franchise=rows,rosterStates={t["id"]:{p["id"]:p["status"] for p in t["players"]} for t in data["rosters"]}), min(times), "MFL relay"


def pregame_reports(base):
    reader = Collector(LEAGUE,base["season"])
    reader.read_timeouts = (2,)
    week = base["week"]
    jobs = {k:live_workers.submit(reader.get,k,f"&W={week}") for k in ("injuries","projectedScores")}
    done,_ = wait(jobs.values(),timeout=2.5)
    reports = {}
    for key,job in jobs.items():
        if job not in done or job.exception():
            continue
        feed=job.result()
        if str(feed.get("week"))!=str(week):
            continue
        rows=many(feed.get("injury" if key=="injuries" else "playerScore"))
        if not rows or (key=="projectedScores" and len(rows)<100):
            continue
        reports[key]={p["id"]:p for p in rows}
    return reports


def apply_reports(p, reports):
    from player_availability import status_code
    pid=p["id"]
    if "injuries" in reports:
        injury=reports["injuries"].get(pid,{})
        status=status_code(injury.get("status"))
        p.update(injuryStatus=status,injuryDetails=injury.get("details",""))
    if unavailable_status(p.get("injuryStatus")):
        p.update(projectionSource="Unavailable — "+p["injuryStatus"],pregameProjection=0.,
                 calibratedPregameProjection=0.,pregameCalibrationId=None)
        return
    projection=reports.get("projectedScores",{}).get(pid,{}).get("score")
    if projection not in ("",None):
        p.update(pregameProjection=float(projection),projectionSource="Fantasy Sharks",
                 fsProjectionFeedAvailable=True)
    elif p["projectionSource"].startswith("Unavailable —"):
        raise ValueError("Reactivated player requires new projection inputs")


def refresh_lineups(base, feed, peer, checked, reports):
    from pooled_start_counts import start_counts
    from fs_pregame_calibration import calibrated_projection, load_calibration
    week = base["week"]
    calibration = dict(load_calibration(LEAGUE),_startCountsContext=dict(season=base["season"],week=week))
    local = start_counts(feed, week)
    other = "FAFL" if LEAGUE=="ADL" else "ADL"
    remote = start_counts(peer, week) if peer else None
    if "injuries" in reports:
        base["injuries"]=reports["injuries"]
        base["injuriesCheckedAt"]=datetime.now(timezone.utc).isoformat()
    clubs = franchises(feed)
    # Direct liveScoring includes the current schedule. A scores-only relay
    # has no opponents, so retain the version-checked publication in that case.
    opponents = weekly_opponents(feed) if feed.get("matchup") else None
    directory = {p["id"]:p for t in base["teams"] for p in t["starters"]+t["bench"]
                 if p.get("gameStatus")=="Pregame" and (p.get("kickoff") or 0)>datetime.now().timestamp()
                 and p.get("rosterStatus")=="ROSTER" and p.get("pregameProjection") is not None}
    states = feed.get("rosterStates")
    for t in base["teams"]:
        if opponents is not None:
            t["opponentIds"] = opponents[t["id"]]
            t["liveMatchups"] = {}
            t.pop("postseasonWin",None)
        club = clubs[t["id"]]
        rows = many(club["players"]["player"])
        players = t["starters"] + t["bench"]
        known = {p["id"]:p for p in players}
        incoming = {r["id"] for r in rows}
        roster_changed = incoming != set(known)
        if roster_changed:
            if states is None:
                reader = Collector(LEAGUE,base["season"])
                reader.read_timeouts = (3,)
                states = {c["id"]:{p["id"]:p["status"] for p in many(c.get("player"))}
                          for c in many(reader.get("rosters").get("franchise"))}
            roster = states[t["id"]]
            players = []
            for row in rows:
                pid = row["id"]
                template = known.get(pid) or directory.get(pid)
                if not template or (row["status"].lower()=="starter" and roster.get(pid)!="ROSTER"):
                    raise ValueError("Roster change needs fresh projection inputs")
                players.append(dict(template,rosterStatus=roster[pid]))
            known = {p["id"]:p for p in players}
        was = {p["id"] for p in t["starters"]}
        ids = verified_starters(rows, club)
        for r in rows:
            pid = r["id"]
            p = known[pid]
            if p.get("kickoffLocked") or p["gameStatus"]!="Pregame" or not p.get("kickoff") or p["kickoff"]<=datetime.now().timestamp():
                continue
            counts = dict(p.get("pooledStarts") or {})
            counts[LEAGUE] = local.get(pid,0)
            if remote is not None:
                counts[other] = remote.get(pid,0)
            before=(p["projectionSource"],p["pregameProjection"])
            apply_reports(p,reports)
            if (before==(p["projectionSource"],p["pregameProjection"]) and
                    counts==p.get("pooledStarts") and pid not in (was ^ ids)):
                continue
            if p["projectionSource"] in ("Fantasy Sharks","YTD PPG"):
                from fs_pregame_calibration import candidate_b_fit, model_a_week
                if candidate_b_fit(calibration,p["projectionSource"],p["position"],pid):
                    p["pregameCalibrationId"]="Candidate-B-2026-v1"
                elif model_a_week(calibration,p["projectionSource"],p["position"],pid,p["fsProjectionFeedAvailable"],pid in ids):
                    p["pregameCalibrationId"]="Model-A-2026-v1"
                else:
                    p["pregameCalibrationId"]=calibration.get("id")
                p["calibratedPregameProjection"] = calibrated_projection(
                    p["pregameProjection"],p["position"],p["projectionSource"],calibration,
                    p["fsProjectionFeedAvailable"],pid in ids,counts,player_id=pid)
            p["pooledStarts"]=counts
            if remote is not None:
                p["pooledStartsContext"]=dict(season=base["season"],week=week,fetchedAt=checked,source="liveScoring")
        if ids!=was or roster_changed:
            t.update(starters=[p for p in players if p["id"] in ids],
                     bench=[p for p in players if p["id"] not in ids],
                     lineupSubmittedAt=None,lineupDefaulted=False)


def current_refresh(version, context):
    season, week, _ = version
    base = cached_inputs(version, current=True)
    other = "FAFL" if LEAGUE=="ADL" else "ADL"
    # Isolate live I/O from slow history requests and nested shared feed jobs.
    clocks = live_workers.submit(scoreboard,base)
    peer = live_workers.submit(current_scores,other,season,week)
    primary = live_workers.submit(current_scores,LEAGUE,season,week)
    reports=live_workers.submit(pregame_reports,base) if any(
        p["gameStatus"]=="Pregame" for t in base["teams"] for p in t["starters"]+t["bench"]) else None
    raw=live_workers.submit(raw_details,base,Collector(LEAGUE,season).lid)
    feed, checked, source = primary.result(timeout=8)
    games = clocks.result(timeout=5)
    remote = peer.result()[0] if peer.done() and not peer.exception() else None
    updates = reports.result(timeout=3) if reports else {}
    refresh_lineups(base,feed,remote,checked,updates)
    details=raw.result() if raw.done() and not raw.exception() else {}
    result = rebuild(base,games,feed,details,context)
    result["refreshedReports"]=sorted(updates)
    if not -3<=age(checked)<=30 or age(checked)>age(base["fetchedAt"]):
        raise ValueError("Expired score sample")
    result.update(fetchedAt=checked,source=source+" current scores and lineups with cached forecast inputs")
    result["clockDiagnostics"]["mflCheckedAt"]=checked
    if "projectedScores" in updates:
        result["projectionsCheckedAt"]=checked
    return result


live_workers = ThreadPoolExecutor(max_workers=9)


def recover(version, context):
    base = cached_inputs(version)
    reader = Collector(LEAGUE, base["season"])
    reader.read_timeouts = (4,)
    jobs = [workers.submit(scoreboard, base),
            workers.submit(reader.get, "liveScoring", f"&DETAILS=1&W={base['week']}"),
            workers.submit(raw_details, base, reader.lid)]
    done, _ = wait(jobs,timeout=6)
    games, live, details = [j.result() if j in done and not j.exception() else {} for j in jobs]
    return rebuild(base, games, live, details, context)


def full_refresh(active, week, context):
    # Live stats must bypass the metadata TTL even on consecutive requests.
    for key in list(active.cache):
        if key[0] == "scoring-details":
            del active.cache[key]
    old=workers.submit(previous_inputs,active.version)
    feeds=workers.submit(shared_inputs,active.season,week)
    prepare_inputs(active, week)
    active.kickoff_snapshot=old.result()
    active.nfl_inputs=feeds.result()
    if active.nfl_inputs and age(active.nfl_inputs["checked"])>30:
        active.nfl_inputs={}
    snapshot=active.collect(requested_week=week, include_bonus=False, postseason_context=context)
    snapshot["nflInputs"]={key:active.nfl_inputs["checked"] for key in ("events","raw") if key in active.nfl_inputs}
    return snapshot


def fresh_result(job, timeout):
    result = job.result(timeout=timeout)
    if not 0 <= age(result["clockDiagnostics"]["mflCheckedAt"]) <= 30:
        raise ValueError("Full refresh took too long")
    return result


def refresh(version, active, context):
    global pending
    # The caller holds lock. Consume late results once, only for this publication.
    if pending and pending[0] == version and pending[1].done():
        _, completed = pending
        pending = None
        try:
            return fresh_result(completed, 0)
        except Exception:
            pass
    if active is not None:
        try:
            return current_refresh(version, context)
        except Exception as exc:
            print("Current forecast unavailable:",type(exc).__name__,flush=True)
    if pending is None or pending[0] != version:
        pending = version, workers.submit(full_refresh, active, version[1], context)
    job = pending[1]
    deadline = monotonic() + 20
    try:
        result = fresh_result(job, 6)
    except Exception as exc:
        print("Checking cached inputs:", type(exc).__name__, flush=True)
        try:
            return recover(version, context)
        except Exception:
            # No usable cache. Let the same collector finish without a second fan-out.
            try:
                result = fresh_result(job, max(0, deadline - monotonic()))
            except Exception:
                if job.done() and job.exception() is not None:
                    pending = None
                raise
    pending = None
    return result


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
                active.version=version
                postseason_context = None
                if 13 <= week <= 17:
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
            snapshot = refresh(version, active, postseason_context)
            if last_success and last_success[0] == version and snapshot["fetchedAt"] < json.loads(last_success[2])["fetchedAt"]:
                raise ValueError("Forecast predates last successful refresh")
            snapshot["refreshPolicy"] = "coherent-v1"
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
    if environ.get("REQUEST_METHOD")=="GET" and "feeds" in query:
        token=os.environ.get("GAMEDAY_SHARED_FEEDS","")
        if not token or LEAGUE!="ADL" or not hmac.compare_digest(
                environ.get("HTTP_X_GAMEDAY_FEED","").encode(),token.encode()):
            start_response("404 Not Found",[("Cache-Control","no-store")])
            return [b""]
        current=read_publication()
        season,week=current["season"],current["currentWeek"]
        if query!={"feeds":[str(season)],"week":[str(week)]}:
            start_response("409 Conflict",[("Cache-Control","no-store")])
            return [b""]
        body=json.dumps(shared_inputs(season,week),separators=(",",":")).encode()
        start_response("200 OK",[("Content-Type","application/json"),("Cache-Control","private, no-store")])
        return [body]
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