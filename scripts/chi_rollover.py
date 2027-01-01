"""Verify the Site-owned shared CHI initializer without issuing another PUT."""
from datetime import datetime, timezone
from urllib.error import HTTPError
import time
from zoneinfo import ZoneInfo


def ensure_week(request, now=None):
    now = now or datetime.now(timezone.utc)
    day = now.astimezone(ZoneInfo("America/New_York")).date()
    if not "2026-09-08" <= day.isoformat() <= "2027-01-11":
        return
    if __package__:
        from .chi_snapshot_check import check
    else:
        from chi_snapshot_check import check

    # Both shared views use the same conditional server initializer. Never send
    # an empty publication here, even after a timeout or a concurrent update.
    for attempt in range(2):
        try:
            check(request, now)
            break
        except HTTPError as exc:
            if attempt or exc.code not in (408, 409, 429, 500, 502, 503, 504):
                raise
            hint = (exc.headers or {}).get("Retry-After", "5")
            if not hint.isdecimal() or int(hint) > 90:
                raise
            time.sleep(max(5, int(hint)))
        except OSError:
            if attempt:
                raise
            time.sleep(5)
        except SystemExit as exc:
            raise ValueError(str(exc)) from None
    # Injury-only initialization cannot certify weekly forecast publication.
    if __package__:
        from .lineup_publication_check import missing, period
    else:
        from lineup_publication_check import missing, period
    active = period(now)
    if not active:
        return
    expected = active[0]
    try:
        absent = missing(request('weekly-projections', '&snapshot=1'), expected, now)
    except (OSError, KeyError, TypeError, ValueError, AttributeError, RuntimeError):
        absent = ['ADL', 'FAFL']
    if absent:
        message = (f'Lineup Pro — Week {expected} forecasts unverified for {", ".join(absent)}. '
                   'Injury rollover alone does not verify forecasts. The shared reporter will recheck.')
        print('::warning::' + message)
    else:
        message = f'Lineup Pro — Week {expected} forecasts verified for ADL and FAFL.'
    import os
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as summary:
            print(message, file=summary)
