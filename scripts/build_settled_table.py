"""Generate the recovery sampler's pregame inverse CDF from production NIG fits."""
import json
from pathlib import Path
import numpy as np
from scipy.special import ndtr
from live_continuous_nig import nig_quantiles
from live_win_probability import load_model
m = load_model('ADL')
z = np.linspace(-6, 6, 601)
result = dict(shapes=m['continuousShapes'], tables={
    pos: np.round(nig_quantiles(ndtr(z),1,spec),7).tolist()
    for pos,spec in m['continuousShapes'].items()})
(Path(__file__).resolve().parents[1]/'docs/assets/settled-nig.json').write_text(
    json.dumps(result,separators=(',',':'))+'\n')
