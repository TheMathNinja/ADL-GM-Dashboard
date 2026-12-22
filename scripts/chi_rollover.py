"""Initialize only an empty shared CHI week. Never reuse an editorial review."""
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from zoneinfo import ZoneInfo


def ensure_week(request, now=None):
    now = now or datetime.now(timezone.utc)
    day = now.astimezone(ZoneInfo("America/New_York")).date()
    if not "2026-09-08" <= day.isoformat() <= "2027-01-11":
        return
    news = "defensive-playing-news"
    targets = request(news, "&targets=all")
    week = targets["week"]
    ids = {str(p["id"]) for p in targets["players"]}
    stamp = targets.get("sourceUpdatedAt")
    if (targets["season"] != 2026 or not 1 <= week <= 18 or not stamp
            or not ids or len(ids) != len(targets["players"])):
        raise ValueError("Incomplete official CHI rollover targets")
    datetime.fromisoformat(stamp.replace("Z", "+00:00"))

    def read():
        first = request(news, "&view=shared")["snapshot"]
        second = request("play-probabilities", f"&view=shared&week={week}")["shared"]
        if first != second:
            raise RuntimeError("Shared CHI paths disagree, withholding rollover")
        if first is not None and (first["season"] != 2026 or first["week"] != week
                                  or not isinstance(first["players"], dict)):
            raise ValueError("Wrong CHI snapshot identity or shape")
        return first

    # Timestamp predates the guard reads. The server rejects older publications
    # and uses conditional storage writes to protect simultaneous reviews.
    current = read()
    if not current or not current["players"]:
        current = read()
        if not current or not current["players"]:
            try:
                request(news, value=dict(version=1, season=2026, week=week,
                                         generatedAt=now.isoformat(), players=[]))
            except HTTPError as exc:
                if exc.code not in (409, 502, 503, 504):
                    raise
            except (TimeoutError, URLError):
                pass
            current = read()
    if (not current or not current.get("sourceUpdatedAt") or not current.get("generatedAt")
            or not ids.issubset(current["players"])):
        raise RuntimeError("Shared rollover did not verify full player coverage")
    print(f"Verified shared ADL and FAFL Week {week} on both paths ({len(ids)} targets).")
