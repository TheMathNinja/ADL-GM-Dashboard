"""Build fresh cloud bundles using the same file list as prepare.ps1."""
import argparse
import gzip
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def prepare(source, league, output):
    template = (HERE / 'prepare.ps1').read_text()
    common = template.split('$files = @(', 1)[1].split(')', 1)[0]
    files = re.findall("'([^']+)'", common)
    if league == 'ADL':
        files.append('scripts/adl_optimal.py')
    files.extend(path.relative_to(source) for path in
                 (source / 'docs/nfl-confirmed-finals').glob('*.json'))
    root = output / ('vercel-' + league)
    root.mkdir(parents=True, exist_ok=False)
    for path in files:
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / path, target)
    if json.loads((root / 'docs/bonus-games/matchups/index.json').read_text())['league'] != league:
        raise ValueError('Wrong dashboard checkout')
    seed=source / 'data/forecast-seed.json.gz'
    if seed.exists():
        with gzip.open(seed,'rt') as handle:
            data=json.load(handle)
        if data['league']!=league or len(data['teams'])!=32:
            raise ValueError("Invalid forecast seed")
        shutil.copyfile(seed,root/'data'/seed.name)
    (root / 'api').mkdir()
    shutil.copyfile(HERE / 'forecast.py', root / 'api/forecast.py')
    project = template.split('@(')[-1].split(') | Set-Content')[0]
    (root / 'pyproject.toml').write_text('\n'.join(re.findall("'([^']+)'", project)) + '\n')
    config = json.loads(template.split("' | Set-Content (Join-Path $target vercel.json)")[0].split("'")[-1])
    (root / 'vercel.json').write_text(json.dumps(config))
    subprocess.run([sys.executable, '-IB', str(HERE / 'test_bundle.py'), str(root)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('adl', 'fafl', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    for league in ('ADL', 'FAFL'):
        prepare(getattr(args, league.lower()), league, args.output)
