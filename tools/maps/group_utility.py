"""Group installed routes by actual coverage for the default seat catalogue.

Run offline *after* installing both the throw pack and its smoke measurements.
No representative can confer its launch sites, trajectory or effect on a variant.
"""
import argparse
from functools import lru_cache
import json
import math
import os
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree


# Editorial similarity settings, not game rules. Use a tighter spatial guard
# for flashes than their very long visibility radius would imply.
MIN_OVERLAP = .70
FLASH_SEPARATION = 350  # CS units


def fingerprints(kind, names):
    import build_utility as g
    import cover
    from cs2_map import SCALE, XYZ, world
    from league import (BODY_CENTRE, EFFECT_RADIUS, HE_RADIUS, CT_FIRE_TICKS,
                        FIRE_TICKS, TICK_MS, cell_touches, flash_seconds,
                        he_damage, smoke_radius)
    from utility_lineups import LINEUPS, burn_pattern, sampled_track

    feet = [tuple(XYZ[n]) for n in g.GROUND]
    eyes = [cover.eye(p) for p in feet]
    bodies = [(x,y,z+BODY_CENTRE) for x,y,z in feet]
    count = len(feet)

    if kind == 'smoke':
        # Probe clear sightlines between real eye positions. Thin out dense
        # patches of nav mesh, then look at short, local crossings of a lane.
        samples = {}
        for p in eyes:
            samples.setdefault(tuple(math.floor(x*SCALE/100) for x in p), p)
        probes = list(samples.values())
        pairs = sorted(cKDTree(probes).query_pairs(750/SCALE))
        rays = [(probes[a],probes[b]) for a,b in pairs
                if math.dist(probes[a],probes[b])*SCALE >= 200 and cover.clear(probes[a],probes[b])]
        mid = cKDTree((np.array([a for a,b in rays])+np.array([b for a,b in rays]))/2)

        @lru_cache(None)
        def blocked(node):
            result = {}
            for slot, age in enumerate((5,20)):
                fog = cover.landed_smoke(node, age, smoke_radius(age))
                for i in mid.query_ball_point(XYZ[node], (375+350)/SCALE):
                    if fog.blocks(*rays[i]):
                        result[slot*len(rays)+i] = 1.
            return result
    elif kind in ('flash','he'):
        tree = cKDTree(eyes if kind == 'flash' else bodies)

    def signature(name):
        result = {}
        if kind == 'fire':
            for ct, duration in enumerate((FIRE_TICKS, CT_FIRE_TICKS)):
                for onset, cell in burn_pattern(name, ct):
                    fraction = 1 - onset * 1000 / (64 * TICK_MS * duration)
                    for i in g.TREE.query_ball_point(world(cell)[:2],120):
                        if cell_touches(cell,feet[i]):
                            key = ct*count+i
                            result[key] = max(result.get(key,0.), fraction)
        elif kind == 'smoke':
            return blocked(LINEUPS[name].target)
        elif kind == 'he':
            point = sampled_track(name)[-1]
            for i in tree.query_ball_point(point,HE_RADIUS):
                raw = he_damage(math.dist(point,bodies[i]))
                if raw and cover.clear(point,bodies[i]):
                    result[i] = raw
        else:
            path = sampled_track(name)
            point = path[-1]
            for i in tree.query_ball_point(point,EFFECT_RADIUS):
                eye = eyes[i]
                if not cover.clear(eye,point):
                    continue
                effect = flash_seconds(math.dist(point,eye),0)
                if effect > 0:
                    result[i] = effect
                    # A flash hidden until the final tick deserves separate
                    # weight. This tests geometry, not an opponent's reaction.
                    if not cover.clear(eye,path[-2]):
                        result[count+i] = effect
        return result

    rows, cols, weights = [], [], []
    for j,name in enumerate(names):
        for i,value in signature(name).items():
            rows.append(j)
            cols.append(i)
            weights.append(value)
    matrix = csr_matrix((weights,(rows,cols)),shape=(len(names),max(cols,default=0)+1))
    dots = (matrix @ matrix.T).toarray()
    squares = dots.diagonal()
    # Weighted Dice overlap penalizes similar shapes with very different damage.
    score = 2*dots / np.maximum(1.e-12,squares[:,None]+squares)
    # A throw with no sampled effect cannot be merged on speculation.
    np.fill_diagonal(score,1.)
    return score


def group(kind, names, book, pins):
    from bodies import HEIGHT
    from cs2_map import SCALE, WALK_GOAL, XYZ

    scores = fingerprints(kind,names)
    end = np.asarray([book[n]['track'][-1][1:] for n in names])
    start = np.asarray([book[n]['track'][0][1:] for n in names])
    # Don't hide the attacking entry behind a defensive throw in reverse.
    heading = (end-start)[:,:2]
    scores[heading @ heading.T < 0] = 0
    targets = [book[n]['target'] for n in names]
    different_level = np.abs(end[:,None,2]-end[:,2]) > HEIGHT*SCALE
    if kind == 'flash':
        scores[np.linalg.norm(end[:,None]-end,axis=-1)>FLASH_SEPARATION] = 0
        # Keep low pops apart from high throws. The target can itself be
        # an elevated reference, so also guard the actual burst height.
        low = end[:,2] <= np.array([XYZ[n][2]+HEIGHT for n in targets])*SCALE
        different_level &= low[:,None] | low
    if kind in ('fire','smoke'):
        prop = np.array([WALK_GOAL[n]!=n for n in targets])
        scores[prop[:,None]!=prop] = 0
    scores[different_level] = 0
    order = sorted(range(len(names)),key=lambda i:(-book[names[i]].get('support',0),names[i]))
    primary = [i for i in order if names[i] in pins]
    covered = np.any(scores[primary] >= MIN_OVERLAP,axis=0)
    for i in order:
        if not covered[i]:
            primary.append(i)
            covered |= scores[i] >= MIN_OVERLAP
    # No transitive clusters. Every alternative must match the displayed
    # representative itself, even when A ~ B and B ~ C.
    rest = sorted(set(order)-set(primary))
    for i in rest:
        owner = primary[int(np.argmax(scores[i,primary]))]
        if scores[i,owner] < MIN_OVERLAP:
            raise ValueError(names[i])
        book[names[i]]['variant_of'] = names[owner]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('map',choices=('dust2','inferno'))
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    os.environ['CS2SIM_MAP'] = os.environ['DUST2SIM_MAP'] = args.map
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from utility_lineups import _RECORDS
    book = {n:dict(row) for n,row in _RECORDS.items()}
    pins = set(json.loads(Path(__file__).with_name('utility_pins.json').read_bytes())[args.map])
    if not pins <= book.keys():
        raise ValueError(sorted(pins-book.keys()))
    for row in book.values():
        row.pop('variant_of',None)
    for kind in ('fire','he','smoke','flash'):
        names = [n for n,row in book.items() if row['kind']==kind]
        group(kind,names,book,pins)
        print(args.map, kind, len(names), '->', sum('variant_of' not in book[n] for n in names),flush=True)
    def compact(v):
        return json.dumps(v,ensure_ascii=False,separators=(',',':'))
    text = compact(book) if args.map=='inferno' else (
        "{\n"+",\n".join(compact(k)+":"+compact(v) for k,v in book.items())+"\n}")
    args.output.write_text(text+'\n',encoding='utf8')


if __name__ == '__main__':
    main()
