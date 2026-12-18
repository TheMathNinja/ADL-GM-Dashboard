"""Shared source-specific pregame calibration with pooled submitted-start effects."""
import json,math
from functools import lru_cache
from pathlib import Path

@lru_cache(maxsize=2)
def load_calibration(league):
    model=json.loads((Path(__file__).resolve().parents[1]/'data/live_win_probability.json').read_text())
    calibration=dict(model[league]['pregameCalibration'])
    if model[league].get('shape')=='ContinuousNIG':
        calibration['conditionalLiveModel']={k:v for k,v in model[league].items() if k!='pregameCalibration'}
    return calibration

def model_a_week(calibration, source, position, player_id, feed_available, starter):
    if not (calibration and starter and feed_available and source == 'YTD PPG'):
        return None
    if str(player_id) in calibration.get('playerYTDOverrides', {}):
        return None
    context = calibration.get('_startCountsContext') or {}
    if str(context.get('season')) != '2026':
        return None
    week = int(context['week'])
    # Use the latest published fit for subsequent weeks until the next refit.
    fit = calibration.get('modelAWeeks', {}).get(str(202600 + min(15, week)))
    return fit if fit and position in fit['positions'] else None


def model_a_projection(value, position, counts, fit):
    if counts is None:
        raise ValueError('Model A requires ADL and FAFL starts')
    starts = [int(counts.get(lg, 0)) for lg in ('ADL', 'FAFL')]
    if min(starts) < 0:
        raise ValueError('Negative submitted start count')
    features = [1., max(0., value)] + [count >= k for count in starts for k in (1, 2)]
    narrow, broad = fit['positions'][position]
    def predict(weights):
        return max(0., sum(x * b for x, b in zip(features, weights, strict=True)))
    result = (predict(narrow) + predict(broad)) / 2
    if position in ('DT', 'DE'):
        offset, slope = fit['dl']
        result = max(0., offset + slope * result)
    return result


def candidate_b_fit(calibration, source, position, player_id):
    if source != 'Fantasy Sharks' or not calibration or str(player_id) in calibration.get('playerFSOverrides', {}):
        return None
    context = calibration.get('_startCountsContext') or {}
    if str(context.get('season')) != '2026':
        return None
    day = 202600 + min(15, int(context['week']))
    return calibration.get('candidateBWeeks', {}).get(str(day), {}).get(position)


def candidate_b_projection(value, counts, fit):
    if counts is None:
        raise ValueError('Candidate B requires ADL and FAFL starts')
    starts = [int(counts.get(lg, 0)) for lg in ('ADL', 'FAFL')]
    if min(starts) < 0:
        raise ValueError('Negative submitted start count')
    s = sum(min(n, 2) for n in starts)
    z = max(0., value) ** fit['power']
    steps = [n >= k for n in starts for k in (1, 2)]
    features = [1., z, *steps, s*z, s+(4-s)*z/(z+fit['median'])]
    return sum(x*b for x, b in zip(features, fit['weights'], strict=True))


def calibrated_projection(raw,position,source,calibration=None,fs_feed_available=True,submitted_starter=True,start_counts=None,player_id=None):
    if raw is None:return None
    value=float(raw)
    if not math.isfinite(value):raise ValueError('Nonfinite pregame projection')
    if not calibration:return value
    fit = candidate_b_fit(calibration, source, position, player_id)
    if fit:
        return candidate_b_projection(value, start_counts, fit)
    fit = model_a_week(calibration, source, position, player_id, fs_feed_available, submitted_starter)
    if fit:
        return model_a_projection(value, position, start_counts, fit)
    override_key='playerFSOverrides' if source=='Fantasy Sharks' else 'playerYTDOverrides' if source=='YTD PPG' else None
    spec=calibration.get(override_key,{}).get(str(player_id)) if override_key else None
    unified_key='unifiedFSPositions' if source=='Fantasy Sharks' else ('unifiedYTDPositions' if fs_feed_available else 'unifiedYTDGeneralPositions') if source=='YTD PPG' else None
    if spec is None and unified_key:spec=calibration.get(unified_key,{}).get(position)
    if spec is not None:
        result=float(spec['intercept'])+float(spec['slope'])*max(0.,value)
        if 'adlIncrements' in spec or 'faflIncrements' in spec:
            if start_counts is None:raise ValueError('Unified calibration requires same-week ADL and FAFL start counts')
            for league,key in [('ADL','adlIncrements'),('FAFL','faflIncrements')]:
                count=int(start_counts.get(league,0))
                if count<0:raise ValueError('Negative submitted start count')
                result+=sum(spec.get(key,[])[:count])
        return max(0.,result)
    key=('positions' if submitted_starter else 'fsBenchPositions') if source=='Fantasy Sharks' else (('ytdPositions' if submitted_starter else 'ytdRosteredPositions') if fs_feed_available else 'ytdGeneralPositions') if source=='YTD PPG' else None
    if submitted_starter and source=='YTD PPG' and calibration.get('continuousNIGStarterCalibration'):key='ytdPositions'
    spec=calibration.get(key,{}).get(position) if key else None
    if not spec:return value
    return max(0.,float(spec['intercept'])+float(spec['slope'])*max(0.,value))
