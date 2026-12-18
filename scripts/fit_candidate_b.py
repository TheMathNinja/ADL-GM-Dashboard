"""Run on the Model A replay all.pkl with season, week, id, league, start, active, source, pos, x and score."""
import json
import sys

import numpy as np
import pandas as pd
from scipy.optimize import nnls


def fit(data):
    keys = ['season', 'week', 'id']
    counts = data.groupby(keys + ['league']).start.sum().unstack(fill_value=0)
    rows = data.join(counts, on=keys)
    rows = rows[rows.active & (rows.source == 'FS') & (rows.id.astype(str) != '17074')]
    result = {}
    for day in range(202601, 202616):
        fits = {}
        for pos, h in rows[rows.season * 100 + rows.week < day].groupby('pos'):
            power = {'TE': 2, 'DT': 1.5, 'DE': 1.5, 'CB': .3, 'LB': .3, 'S': .3}.get(pos, 1)
            z = h.x.to_numpy().clip(0) ** power
            median = np.median(z[z > 0])
            s = (h.ADL + h.FAFL).to_numpy()
            steps = [h[lg] >= k for lg in ('ADL', 'FAFL') for k in (1, 2)]
            design = np.column_stack([np.ones(len(z)), z, *steps, s*z, s+(4-s)*z/(z+median)])
            fits[pos] = dict(power=power, median=float(median), weights=nnls(design, h.score.values)[0].tolist())
        assert len(fits) == 11
        result[str(day)] = fits
    return result


if __name__ == '__main__':
    print(json.dumps(fit(pd.read_pickle(sys.argv[1])), allow_nan=False))
