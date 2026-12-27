"""Refresh both War Room consensus rankings in a single validated snapshot."""
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import subprocess
from zoneinfo import ZoneInfo
if __package__:
    from . import war_room_profiles as profiles
else:
    import war_room_profiles as profiles

YEAR = 2027
DEST = Path(__file__).resolve().parents[1] / "docs/war-room/mock-draft.js"
SOURCE = f"https://www.profootballnetwork.com/nfl-draft-hq/mock-draft-index?tab=players&year={YEAR}"
SUMMARY = re.compile(r"Showing (\d+) of (\d+) players · from (\d+) mocks · Last month", re.I)
POSITIONS = {pos: pos for pos in "QB RB WR TE PK PN DT DE LB CB S".split()}
POSITIONS.update(EDGE="DE", SAF="S", NB="CB", K="PK", P="PN")
OFFENSIVE_LINE = {"OT", "OL", "OG", "OC", "C", "G", "IOL"}


def projections(page):
    page.goto(SOURCE, wait_until="domcontentloaded", timeout=60000)
    page.get_by_role("tab", name="Player Projections").click()
    page.get_by_text(f"{YEAR} player projections", exact=True).first.wait_for()
    page.locator("#mdi-player-time").select_option(label="Last Month")
    summary = page.get_by_text(SUMMARY).first
    summary.wait_for()
    shown, total, mocks = map(int, SUMMARY.search(summary.inner_text()).groups())
    if shown != total:
        raise ValueError("PFN projections are filtered")
    table = page.locator("table:visible").filter(has_text="Avg Pick").first
    table.locator("tr").nth(total).wait_for(state="attached")
    rows = table.evaluate("t => Array.from(t.rows, r => Array.from(r.cells, c => c.innerText.trim()))")
    if len(rows) != total + 1:
        raise ValueError("Incomplete PFN player table")
    return mocks, rows


def consensus(mocks, rows):
    columns = rows[0]
    players = []
    seen = set()
    for cells in rows[1:]:
        row = dict(zip(columns, cells, strict=True))
        name, pos, school = row["Player"], row["Position"], row["School"]
        # PFN can show a two-letter avatar when a photo is unavailable.
        name = re.sub(r"^[A-Z]{1,3}\n", "", name)
        if "\n" in name or any(s in name + school for s in "<>"):
            raise ValueError("Unexpected player label")
        count = int(row["# of Mocks"])
        if not name or name in seen or not 1 <= count <= mocks:
            raise ValueError(f"Review PFN player and mock count for {name}")
        seen.add(name)
        if count < 2 or pos in OFFENSIVE_LINE:
            continue
        # Use PFN's average overall NFL pick. User ADP is a separate simulator metric.
        avg = float(row["Avg Pick"])
        low, high = map(int, re.split(r"[–-]", row["Pick Range"]))
        if not 1 <= low <= avg <= high <= 300:
            raise ValueError(f"Review PFN pick range for {name}")
        if school in ("", "N/A"):
            # Retain the previous board's school from Tankathon for this missing value.
            if (YEAR, name, pos) == (2027, "Brendan Sorsby", "QB"):
                school = "Texas Tech"
            else:
                raise ValueError(f"Review missing college for {name}")
        players.append(dict(name=name, pos=POSITIONS[pos], school=school, avg=avg,
                            mocks=count, low=low, high=high))
    if len(players) < 96:
        raise ValueError("Too few consensus players to cover an ADL draft")
    return sorted(players, key=lambda p: (p["avg"], -p["mocks"], p["name"]))


BOARD_SOURCE = "https://nutshellsportz.com/nutshell-weighted-big-board.html"
PREFIX = "window.ADL_MOCK_DRAFT = "
# Reviewed alternate names. School is part of every identity, including both Ben Robertses.
ALIASES = {("Notre Dame", "taejohnson"): "brauntaejohnson",
           ("South Carolina", "fredjayrjohnson"): "fredjohnson"}


def identity(name, school):
    key = re.sub(r"(?:jr|sr|iii|ii|iv)$", "", re.sub("[^a-z]", "", name.lower()))
    return school, ALIASES.get((school, key), key)


def nutshell(html):
    if not re.search(fr"<title>\s*{YEAR} NFL Draft Consensus Big Board", html, re.I):
        raise ValueError("Wrong Nutshell class")
    raw = json.loads(html.split('id="board-data" type="application/json">', 1)[1].split('</script>', 1)[0])
    boards, mocks = raw["currentBigBoardSourceCount"], raw["currentMockSourceCount"]
    as_of = raw["rankingAsOf"]
    if not (boards > 0 and mocks > 0 and datetime.fromisoformat(as_of).year in (YEAR-1, YEAR)):
        raise ValueError("Incomplete Nutshell coverage")
    top = [r for r in raw["players"] if r["rank"] <= 350]
    if sorted(r["rank"] for r in top) != list(range(1, 351)):
        raise ValueError("Incomplete Nutshell top 350")
    rows = []
    for r in top:
        if r["position"] in OFFENSIVE_LINE or not r["mentions"]:
            continue
        if not r["player"].strip() or not r["school"].strip() or not 1 <= r["mentions"] <= boards + mocks:
            raise ValueError("Invalid Nutshell player")
        rows.append(dict(name=r["player"], school=r["school"], pos=POSITIONS[r["position"]],
                         rank=r["rank"], mentions=r["mentions"]))
    if len(rows) < 200:
        raise ValueError("Review Nutshell eligibility")
    # Preserve the rank for the canonical spelling if a source lists the same athlete twice.
    listed = {(r["school"], r["name"]) for r in rows}
    rows = [r for r in rows if (r["school"], profiles.SPELLINGS.get((r["school"], r["name"]))) not in listed]
    for r in rows:
        r["name"] = profiles.SPELLINGS.get((r["school"], r["name"]), r["name"])
    return dict(source=BOARD_SOURCE, date=as_of, boards=boards, mocks=mocks), rows


def combine(pfn, rankings):
    # Preserve PFN order, average picks, assigned positions and ranges. Store each player once.
    players = [dict(row, mockRank=i) for i, row in enumerate(pfn, 1)]
    matches = {identity(p["name"], p["school"]): p for p in players}
    if len(matches) != len(players):
        raise ValueError("Ambiguous PFN player")
    seen = set()
    for r in sorted(rankings, key=lambda row: row["rank"]):
        key = identity(r["name"], r["school"])
        if key in seen:
            raise ValueError("Ambiguous big board player")
        seen.add(key)
        p = matches.get(key)
        if p is None:
            players.append(dict(r))
        else:
            p.update(rank=r["rank"], mentions=r["mentions"])
            if p["name"] != r["name"]:
                p["boardName"] = r["name"]
    return players


def refresh(page):
    today = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    old = json.loads(DEST.read_text().removeprefix(PREFIX).strip().removesuffix(";"))
    if old["year"] != YEAR or old["date"] > today:
        raise ValueError("Check draft class and date")
    html = subprocess.check_output(["curl", "-fsSL", "--max-time", "25", BOARD_SOURCE], text=True)
    meta, ranks = nutshell(html)
    if meta["date"] > today or meta["date"] < old.get("board", {}).get("date", ""):
        raise ValueError("Check Nutshell snapshot date")
    mocks, rows = projections(page)
    pfn = consensus(mocks, rows)
    merged = combine(pfn, ranks)
    if sum("rank" in p for p in merged[:len(pfn)]) < len(pfn) * .6:
        raise ValueError("Review player matches")
    statuses = profiles.declarations(profiles.get(profiles.TRACKER, 20), YEAR)
    merged, excluded = profiles.eligible(merged, statuses)
    if (len(merged) < 120 or len(statuses) < old.get("tracked", 0) * .75
            or (old.get("excluded", 0) >= 10 and not excluded)):
        raise ValueError("Review incomplete declaration coverage")
    logos = DEST.with_name("college-logos.js").read_text().split(" = ", 1)[1]
    profiles.enrich(merged, old["players"], json.loads(logos.strip().removesuffix(";")),
                    datetime.fromisoformat(today).date(), YEAR)
    board = dict(year=YEAR, date=today, source=SOURCE, mocks=mocks, board=meta,
                 tracker=profiles.TRACKER, excluded=excluded, tracked=len(statuses), players=merged)
    # Dates alone do not warrant a commit or a Pages build.
    if "board" in old and dict(old, date=today, board=dict(old["board"], date=meta["date"])) == board:
        print("No source changes")
        return
    tmp = DEST.with_suffix(".tmp")
    tmp.write_text(PREFIX + json.dumps(board, ensure_ascii=False, indent=2) + ";\n", encoding="utf-8")
    tmp.replace(DEST)
    print(f"Saved {len(merged)} prospects after {excluded} declaration exclusions")


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright

    with sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=shutil.which("google-chrome") or shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1380, "height": 1050})
        page.route("**/*", lambda route: route.abort() if route.request.resource_type in
                   ("image", "media", "font") else route.continue_())
        refresh(page)
        browser.close()
