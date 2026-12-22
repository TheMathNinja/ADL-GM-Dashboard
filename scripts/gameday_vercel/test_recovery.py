"""Run against either prepared Vercel directory using two archived snapshots.

Usage: python test_recovery.py BUNDLE EARLIER.json LATER.json
Use a pair with identical starters and pregame inputs, and changed live scores.
No network or production writes. The raw-only case synthesizes fresh stat rows.
"""
import json
from pathlib import Path
import sys
from unittest.mock import patch
from threading import Event


def run(bundle, earlier, later):
    sys.path.insert(0, str(bundle / "api"))
    import forecast as f
    base, expected = [json.loads(path.read_text()) for path in (earlier, later)]
    base["inputsAsOf"] = base["fetchedAt"]
    season, week = base["season"], base["week"]
    assert expected["league"] == base["league"] == f.LEAGUE
    assert expected["season"] == season and expected["week"] == week
    context = tuple(json.loads((bundle / "docs" / name).read_text()) for name in
                    ("playoff-picture/bracket-data.json", "bonus-games/snapshots.json"))
    games, clubs, raw = {}, [], {}
    stamp = f.datetime.now(f.timezone.utc).isoformat()
    for t in expected["teams"]:
        rows = []
        for group in ("starters", "bench"):
            for p in t[group]:
                rows.append(dict(id=p["id"], score=p["score"], gameSecondsRemaining=p["seconds"],
                                 status="starter" if group == "starters" else "bench"))
                if not p.get("nflGame"):
                    continue
                raw[p["id"]] = dict(sourceUpdatedAt=stamp, total=p["score"], rows=[dict(points=p["score"])])
                game = expected["clockDiagnostics"]["games"].get(p["nflGame"])
                if game:
                    board = p["nflScoreboard"]
                    games[p["nflTeam"]] = dict(state=game["nflState"], period=game["nflPeriod"],
                        clock=game["nflClock"], completed=game["nflCompleted"], scoreboard=board,
                        scores=[x["score"] for x in board])
        clubs.append(dict(id=t["id"], score=t["score"], players=dict(player=rows)))
    live = dict(week=week, franchise=clubs)

    def check(result):
        f.validate(result, season, week)
        for key in ("score", "seconds", "projectedScore", "liveMatchups"):
            def values(data):
                return {t["id"]: t[key] for t in data["teams"]}
            assert values(base) != values(expected), key
            assert values(result) == values(expected), key

    blocked = Event()
    try:
        with patch.object(f, "full_refresh", side_effect=lambda *args: blocked.wait(20)), \
             patch.object(f, "cached_inputs", return_value=base), \
             patch.object(f, "scoreboard", return_value=games), \
             patch.object(f.Collector, "get", return_value=live), \
             patch.object(f, "raw_details", side_effect=TimeoutError):
            check(f.refresh((season, week, "test"), None, context))
    finally:
        blocked.set()
    check(f.rebuild(base, games, {}, raw, context))
    for invalid in ({}, {"x": dict(sourceUpdatedAt="2000-01-01T00:00:00+00:00")}):
        try:
            f.rebuild(base, games, {}, invalid, context)
        except ValueError:
            continue
        raise AssertionError("Accepted missing or expired scoring data")
    print(f.LEAGUE, "passed both recovery paths and stale scoring rejection")


if __name__ == "__main__":
    run(*(Path(arg).resolve() for arg in sys.argv[1:]))
