"""Fit smoke defuse steering and recoil from the local post-plant DEM extract.

Usage: python tools/fit_sound_spray.py <defuse-research> cpp/rules/spray_profile.pyx
Reads data/*.json.gz (extract.py) and enriched.json (enrich.py). Does not read
damage, kill or final round outcomes. No player identifiers in the output.
"""
import argparse
from collections import defaultdict
import gzip
import json
import math
from pathlib import Path
from statistics import median, quantiles

GUNS = {7: 'ak', 16: 'm4', 17: 'mac', 34: 'mp9', 4: 'glock', 61: 'usp', 1: 'deagle', 9: 'awp'}


def wrap(angle):
    return (angle + 180) % 360 - 180


def kick(shot):
    return (wrap(shot['angles_y'] - shot['user_yaw']), wrap(shot['angles_x'] - shot['user_pitch']))


def chains(shots, limit=10):
    out = []
    for s in sorted(shots, key=lambda x: x['tick']):
        last = out[-1][-1] if out else None
        if (not last or s['tick'] - last['tick'] > limit or s['item_def_index'] != last['item_def_index']
                or s['recoil_index'] <= last['recoil_index']):
            out.append([])
        out[-1].append(s)
    return out


def strict_taps(index):
    groups = defaultdict(list)
    for s in index:
        groups[s['mid'], s['r'], s['tap'], s['shooter']].append(s)
    for key, rows in groups.items():
        runs = []
        for s in sorted(rows, key=lambda x: x['t']):
            if not runs or s['t'] - runs[-1][-1]['t'] > 32 or s['gun'] != runs[-1][-1]['gun']:
                runs.append([])
            runs[-1].append(s)
        selected = []
        for run in runs:
            if min(s['gap'] for s in run) > 15 or max(s['gap'] for s in run) > 30:
                continue
            if all(s['vis'] and not s['seen'] and s['sd'] <= 120 and s['age'] >= 32
                   and s['left'] >= 128 and not s['he'] for s in run):
                selected.extend(run)
        if selected:
            yield key, selected


def relative(s, tap):
    dx, dy = tap[0] - s['origin_x'], tap[1] - s['origin_y']
    d = math.hypot(dx, dy)
    angle = wrap(s['angles_y'] - math.degrees(math.atan2(dy, dx)))
    z = s['origin_z'] - tap[2] - d * math.tan(math.radians(s['angles_x']))
    return angle, wrap(s['angles_x'] - math.degrees(math.atan2(s['origin_z'] - tap[2] - 40, d))), d, z


def fit(source):
    groups = dict(strict_taps(json.loads((source / 'enriched.json').read_bytes())))
    wanted = {key[0] for key in groups}
    guns, rounds = defaultdict(list), {}
    samples = [[], []]
    maps = total = 0
    for path in sorted((source / 'data').glob('*.json.gz')):
        m = json.loads(gzip.decompress(path.read_bytes()))
        mid = m['metadata']['map_uid']
        maps += 1
        for r in m['rounds']:
            if mid in wanted:
                rounds[mid, r['n']] = r
            by_user = defaultdict(list)
            for s in r['events'].get('fire_bullets', []):
                total += 1
                if s['item_def_index'] in GUNS:
                    guns[GUNS[s['item_def_index']]].append(s)
                by_user[s['user_steamid']].append(s)
            for rows in by_user.values():
                for run in chains(rows):
                    if len(run) < 6 or run[0]['recoil_index'] != 0:
                        continue
                    # Robust across bursts, including target changes. Estimate
                    # compensation only along axes with discernible recoil.
                    for axis, key in enumerate(('user_yaw', 'user_pitch')):
                        k = [kick(s)[axis] - kick(run[0])[axis] for s in run]
                        if max(map(abs, k)) < 2:
                            continue
                        hand = [wrap(s[key] - run[0][key]) for s in run]
                        samples[axis].append(-sum(a*b for a,b in zip(hand,k))/sum(a*a for a in k))
    pull = tuple(round(median(x), 4) for x in samples)
    profiles = {}
    for gun in GUNS.values():
        bins = defaultdict(list)
        for s in guns[gun]:
            i = int(s['recoil_index'])
            if i == s['recoil_index']:
                bins[i].append((*kick(s), s['inaccuracy'], s['spread']))
        profile = []
        while len(bins[len(profile)]) >= 5:
            profile.append(tuple(round(median(c), 6) for c in zip(*bins[len(profile)])))
        profiles[gun] = tuple(profile)

    offsets, slopes, heights, strokes, steps = [], [], [], [], []
    for (mid, n, t, name), rows in groups.items():
        r = rounds[mid, n]
        tap = next(q for q in r['taps'] if q['start'] == t)['body'][str(t)][:3]
        ticks = {s['t'] for s in rows}
        seq = chains([s for s in r['events']['fire_bullets'] if s['user_name'] == name and s['tick'] in ticks])
        a, _, d, h = relative(seq[0][0], tap)
        slopes.append(abs(math.tan(math.radians(a))))
        offsets.append(slopes[-1]*d)
        heights.append(h)
        for run in seq:
            if len(run) < 3:
                continue
            stroke = []
            for a,b in zip(run,run[1:]):
                dt = (b['tick'] - a['tick'])*1000/64
                # Remove the estimated uncompensated kick before transferring
                # the motion to a different gun, cadence or handedness.
                delta = tuple(wrap(relative(b,tap)[i]-relative(a,tap)[i])
                              - (1-pull[i])*(kick(b)[i]-kick(a)[i]) for i in range(2))
                stroke.append((dt, *delta))
                steps.append(tuple(abs(x)*100/dt for x in delta))
            strokes.append(stroke)
    caps = [quantiles(c, n=10, method='inclusive')[8] for c in zip(*steps)]
    tracks = []
    for stroke in strokes:
        tracks.append(tuple((round(dt, 3), *(round(max(-c*dt/100, min(c*dt/100,x)), 4)
                                             for c,x in zip(caps, delta))) for dt,*delta in stroke))
    mu = median(heights)
    params = (median(offsets)/.67449, median(slopes)/.67449, mu, median(abs(x-mu) for x in heights)/.67449)
    print('maps, shots, taps, blind shots, strokes, pull samples:', maps, total, len(groups),
          sum(map(len, groups.values())), len(strokes), list(map(len, samples)))
    print('90th percentile deg/100ms', caps, 'bias SD, slope SD, height, height SD', params, 'pull', pull)
    print('supported recoil bins', {k:len(x) for k,x in profiles.items()})
    lines = ['"""Generated by tools/fit_sound_spray.py. Angle units are degrees."""',
             f'# {maps} maps, {total} post-plant shots, {len(groups)} smoke cues, {len(strokes)} sustained bursts.',
             f'LOCATION = {tuple(round(x,4) for x in params)}', f'PULL = {pull}',
             '# Duration (ms), change in horizontal and vertical search angle.',
             'TRACKS = (', *(f'    {v!r},' for v in tracks), ')',
             '# Median yaw kick, pitch kick, inaccuracy and spread by recoil index.',
             'PROFILES = {']
    for k,v in profiles.items():
        lines.extend([f'    {k!r}: (', *(f'        {row!r},' for row in v), '    ),'])
    return '\n'.join(lines+['}', ''])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_text(fit(args.source), encoding='utf8', newline='\n')
