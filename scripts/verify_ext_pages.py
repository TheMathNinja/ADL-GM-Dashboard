"""Verify the actual Pages asset. Never launch a legacy Shiny deployment."""
import argparse
import json
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

URL = 'https://themathninja.github.io/ADL-GM-Dashboard/team-tools/board.json'


def matches(expected, url=URL):
    try:
        with urlopen(url, timeout=8) as response:
            return response.status == 200 and response.read(len(expected)+1) == expected
    except (OSError, TimeoutError):
        return False


def verify(expected, publish=False, war=None):
    board = json.loads(expected)
    if not board.get('quotes') or not board.get('teams') or not board.get('season'):
        raise ValueError('Incomplete EXT export')
    assets = {URL:expected}
    if war is not None:
        assets[URL.replace('team-tools/board.json','war-room/snapshot.json')] = war
    for attempt in range(12):
        for url in list(assets):
            if matches(assets[url], url):
                del assets[url]
        if not assets:
            print('Live EXT board matches the reviewed export')
            return
        if attempt == 0 and publish:
            subprocess.run(['gh', 'api', '--method', 'POST',
                            'repos/TheMathNinja/ADL-GM-Dashboard/pages/builds'],
                           check=True, timeout=20, stdout=subprocess.DEVNULL)
        if attempt < 11:
            # Roster Pages builds can take six minutes. Space the same 12
            # probes farther apart after the initial fast publication check.
            time.sleep(36 if publish and war is not None and attempt else 12)
    raise RuntimeError('Published data mismatch for '+', '.join(assets))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--publish-if-needed', action='store_true')
    parser.add_argument('--war', action='store_true')
    args = parser.parse_args()
    verify(Path('docs/team-tools/board.json').read_bytes(), args.publish_if_needed,
           Path('docs/war-room/snapshot.json').read_bytes() if args.war else None)
