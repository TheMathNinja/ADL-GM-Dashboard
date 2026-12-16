"""Validate small early-week NFL reports without accepting missing sections."""
import re


def validate_sparse_report(source, teams, rows):
    if len(rows) > 100:
        return
    parts = re.split(r'<div class="d3-o-section-sub-title"><span>([^<]+)</span></div></div>', source)
    labels = parts[1::2]
    if not rows or len(labels) != len(teams) or set(labels) != set(teams):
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
