"""Validate small early-week NFL reports without accepting missing sections."""
import re


def validate_sparse_report(source, teams, rows):
    if len(rows) > 100:
        return
    parts = re.split(r'<div class="d3-o-section-sub-title"><span>([^<]+)</span></div></div>', source)
    labels = parts[1::2]
    if not teams or len(labels) != len(teams) or set(labels) != set(teams):
        raise ValueError('Incomplete official NFL report')
    for label, section in zip(labels, parts[2::2]):
        count = sum(len(entries) for (team, _), entries in rows.items() if team == teams[label])
        if section.startswith('<section class="d3-l-grid--outer d3-l-section-row nfl-o-no-results">'):
            if not count and re.search(r'>No Injuries Reported</p>', section.split('</section>', 1)[0]) and '</section>' in section:
                continue
        else:
            table = re.match(r'<div class="d3-o-table--horizontal-scroll"><table[^>]*>(.*?)</table>', section, re.S)
            if table and count:
                headers = re.findall(r'<th>(.*?)</th>', table[1])
                if headers == ['Player', 'Position', 'Injuries', 'Practice Status', 'Game Status'] and len(re.findall(r'<tr\b', table[1])) == count + 1:
                    continue
        raise ValueError('Incomplete NFL injury section for ' + label)


def practice_source(source, final_url, season, week):
    """An NFL redirect to last week supplies no evidence for this week."""
    base = f'https://www.nfl.com/injuries/league/{season}/reg'
    def heading(number):
        return re.search(rf'Injuries\s*-\s*WEEK\s*{number}\b', source, re.I)
    if final_url == base + str(week) and heading(week):
        return source
    prior = week - 1
    if (prior >= 1 and final_url == base + str(prior) and heading(prior)
            and not heading(week) and
            f'Official NFL Injury Report for Players - Week {prior} of the {season} Season' in source):
        return None
    raise ValueError('Unexpected NFL injury report identity')


def verify_shared(targets, shared, feed, generated):
    from datetime import datetime
    def stamp(value):
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError('Missing timestamp offset')
        return parsed
    if (not shared or shared != feed.get('shared') or shared['season'] != targets['season']
            or shared['week'] != targets['week'] or stamp(shared['generatedAt']) < stamp(generated)
            or stamp(shared['sourceUpdatedAt']) < stamp(targets['sourceUpdatedAt'])):
        raise RuntimeError('Shared publication is stale or inconsistent')
    players = shared['players']
    ids = {str(p['id']) for p in targets['players']}
    if not ids or len(ids)!=len(targets['players']) or set(players)!=ids:
        raise RuntimeError('Shared publication target set mismatch')
    for p in targets['players']:
        row = players.get(str(p['id']))
        if not row or any(row.get(k) != p.get(k) for k in ('team','position','kickoff','injury')):
            raise RuntimeError('Shared publication missing current player or designation')
    if any(row.get('percent') is not None and not row.get('updatedAt') for row in players.values()):
        raise RuntimeError('Shared estimate missing timestamp')
