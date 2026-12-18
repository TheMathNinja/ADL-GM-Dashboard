"""Offline 2026 Model A fitter. See MODEL_A.md for replay schema and release checks."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import nnls


def design(rows):
    return np.column_stack([rows.avg.clip(0), *[
        rows[league] >= k for league in ('ADL', 'FAFL') for k in (1, 2)
    ]])


def fit(rows):
    x, y = design(rows), rows.score.to_numpy()
    slopes = nnls(x - x.mean(0), y - y.mean())[0]
    return [float(y.mean() - x.mean(0) @ slopes), *slopes.tolist()]


def train(d, target):
    keys = ['season', 'week', 'id']
    d = d.assign(dt=d.season * 100 + d.week)
    d = d[d.dt < target].copy()
    if d.duplicated(keys + ['league','team']).any() or d.dt.max() != target - 1:
        raise ValueError('Check roster duplicates and last completed week')
    for league in ('ADL','FAFL'):
        starts = d[d.league == league].groupby(keys).start.sum()
        if starts.empty or starts.max() > 2:
            raise ValueError('Check submitted starts for ' + league)
        d = d.join(starts.rename(league), on=keys).fillna({league: 0})
    history, result = [], {}
    for day in sorted(set(d.dt[d.dt >= 202401]) | {target}):
        positions = {}
        if day >= 202601:
            x, y = np.array(history).T
            z = x - x.mean()
            slope = max(0., z @ y / (z @ z))
            result[str(day)] = dict(positions=positions, dl=[y.mean()-slope*x.mean(), slope],
                                    dlStarts=len(history))
        for pos, g in d.groupby('pos'):
            defensive_line = pos in ('DT', 'DE')
            if day < 202601 and not defensive_line:
                continue
            h = g[g.active & (g.id != '17074') & ~g.source.isin(['Off','Missing']) & (g.dt < day)]
            narrow = h[h.source == 'YTD']
            broad = h[h.avg.notna()]
            if len(narrow.drop_duplicates(keys)) < 30:
                narrow = broad
            positions[pos] = [fit(narrow), fit(broad)]
            if defensive_line:
                t = g[(g.dt == day) & (g.source == 'YTD') & (g.start == 1)]
                inputs = np.column_stack([np.ones(len(t)), design(t)])
                preds = np.maximum(0, inputs @ np.array(positions[pos]).T).mean(1)
                history.extend(zip(preds, t.score))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('replay', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--week', type=int, choices=range(2,18), default=15)
    args = parser.parse_args()
    rows = pd.read_csv(args.replay, dtype={'id':str}, float_precision='round_trip')
    args.output.write_text(json.dumps(train(rows, 202600 + args.week), allow_nan=False))
