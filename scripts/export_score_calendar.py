"""Publish verified MFL correction dates to the R scorer in the same checkout."""
from pathlib import Path
from football_season import current_season, correction_dates


def export(directory, year):
    dates = correction_dates(year)
    body = ''.join(dates[w].isoformat() + '\n' for w in range(1, 18))
    dest = directory / f'score_thursdays_{year}.txt'
    staging = dest.with_suffix('.tmp')
    staging.write_text(body, encoding='ascii')
    staging.replace(dest)


if __name__ == '__main__':
    export(Path(__file__).resolve().parents[1] / 'data', current_season())
