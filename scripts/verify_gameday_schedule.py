"""Verify the Gameday feed before publishing a postseason rollover."""
import json
import sys
from pathlib import Path

from write_mfl import schedule_rows


def verify(plan, payload):
    week = plan['week']
    if (payload['league'], payload['season'], payload['week']) != (
        plan['league'], plan['season'], week
    ):
        raise ValueError('Gameday payload has the wrong league, season or week')
    expected = {}
    for away, home in schedule_rows(plan):
        expected[away] = [] if home == 'BYE' else [home]
        if home != 'BYE':
            expected[home] = [away]
    actual = {team['id']: team['opponentIds'] for team in payload['teams']}
    if len(payload['teams']) != len(expected) or actual != expected:
        raise ValueError(f'Gameday Week {week} does not match the verified MFL slate')


if __name__ == '__main__':
    plan = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    week = plan['week']
    payload = json.loads(Path(f'docs/bonus-games/matchups/week-{week:02}.json').read_text(encoding='utf-8'))
    verify(plan, payload)
    print(f'Gameday Week {week} matches the verified MFL slate')
