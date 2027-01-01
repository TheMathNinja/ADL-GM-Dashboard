"""Read-only verification of the single shared ADL/FAFL publication."""
from datetime import datetime, timezone, timedelta
if __package__:
    from .chi_injury_report import verify_shared
else:
    from chi_injury_report import verify_shared


def check(read, now=None):
    now = now or datetime.now(timezone.utc)
    endpoint = 'defensive-playing-news'
    targets = read(endpoint, '&targets=all')
    week = targets['week']
    ids = [str(p['id']) for p in targets['players']]
    if (targets['season'] != 2026 or type(week) is not int or not 1 <= week <= 18
            or not ids or len(ids) != len(set(ids)) or not all(i.isdecimal() for i in ids)):
        raise SystemExit('Invalid CHI target coverage')
    shared = read(endpoint, '&view=shared')['snapshot']
    feed = read('play-probabilities', f'&week={week}&view=shared')
    if not shared or shared != feed.get('shared'):
        raise SystemExit('Missing or inconsistent shared views')
    if (feed.get('week'), feed.get('season')) != (week, 2026):
        raise SystemExit('Wrong feed period')
    def stamp(value):
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None or parsed > now + timedelta(minutes=5):
            raise ValueError('Invalid time')
        return parsed
    source = stamp(targets['sourceUpdatedAt'])
    published = stamp(shared['sourceUpdatedAt'])
    generated = stamp(shared['generatedAt'])
    print(f'ADL/FAFL 2026 Week {week} targets={len(ids)} shared={len(shared["players"])} '
          f'official={source.isoformat()} snapshotSource={published.isoformat()} generated={generated.isoformat()}')
    if published != source:
        raise SystemExit('Shared snapshot differs from official source')
    if set(ids) != set(shared['players']):
        raise SystemExit('Target set mismatch')
    try:
        verify_shared(targets, shared, feed, (now - timedelta(hours=24)).isoformat())
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    if source < now - timedelta(hours=24):
        raise SystemExit('Official source older than one day')
    print('Verified shared ADL/FAFL coverage on both paths (read only)')
    return shared
