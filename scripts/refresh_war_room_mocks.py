"""Refresh the dated PFN Last Month snapshot for the War Room."""
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
from zoneinfo import ZoneInfo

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


def refresh(page):
    mocks, rows = projections(page)
    board = dict(year=YEAR, date=datetime.now(ZoneInfo("America/New_York")).date().isoformat(),
                 source=SOURCE, mocks=mocks, players=consensus(mocks, rows))
    DEST.write_text("window.ADL_MOCK_DRAFT = " + json.dumps(board, ensure_ascii=False, indent=2) + ";\n",
                    encoding="utf-8")
    print(f"Saved {len(board['players'])} prospects from {mocks} monthly PFN mocks for {YEAR}")


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright

    with sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=shutil.which("chromium"))
        refresh(browser.new_page(viewport={"width": 1380, "height": 1050}))
        browser.close()
