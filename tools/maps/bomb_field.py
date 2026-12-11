"""Bake only HP at simulator nodes from Source 2 Viewer's local Dust II KV3 export.

Usage: python bake_field.py <kit/Dust2Sim> <baked_bomb_damage.vdata> <c4-health.bin.gz>
SciPy and NumPy are needed only for this offline conversion.
"""
import gzip
import hashlib
import re
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree


def bake(kit, source, out):
    sys.path.insert(0, str(kit.resolve()))
    import cover
    from map_dust2 import SITES, XYZ

    data = source.read_bytes()
    kv = data.decode("utf-8-sig")
    def array(key, fmt):
        blob = re.search(r"\b" + key + r"\s*=\s*#\[(.*?)\]", kv, re.S)
        if blob is None:
            raise ValueError(f"Missing field {key}")
        return np.frombuffer(bytes.fromhex(blob[1]), dtype=fmt)

    boxes = array("bombsites", "<f4").reshape(-1, 7)
    samples = array("positions", "<i2").reshape(-1, 3)
    phases = array("damage_values", "<u2").reshape(len(boxes), len(samples), 2)[:, :, 0]
    feet = np.array([cover.world(p) for p in XYZ])
    _, nearest = cKDTree(samples).query(feet, k=12)
    nearest_open = []
    for point, candidates in zip(feet, nearest):
        # The trace only selects a sample on this side of thin map geometry.
        # Site-to-sample obstruction is already present in the official field.
        start = tuple(point + (0, 0, 24))
        nearest_open.append(next((i for i in candidates if
            cover.MESH.is_visible(start, tuple(samples[i].astype(float) + (0, 0, 24)))), candidates[0]))
    damage = []
    for site in ("A", "B"):
        p = feet[SITES[site]]
        idx, = np.flatnonzero(np.all((p >= boxes[:, :3]-2) & (p <= boxes[:, 3:6]+2), axis=1))
        power = boxes[idx, 6]
        phase = phases[idx, nearest_open].astype(float)
        loss = np.where(phase == 0, 100 if power > 0 else 0,
                        100 - 100 * (phase - power) / np.clip(phase, 1, 1800))
        damage.append(np.clip(np.floor(loss + .5), 0, 255).astype("u1"))
    raw = np.column_stack(damage).tobytes()
    out.write_bytes(gzip.compress(raw, mtime=0))
    print(f"{len(feet)} nodes; source sha256 {hashlib.sha256(data).hexdigest()}; "
          f"health table sha256 {hashlib.sha256(raw).hexdigest()}")


if __name__ == "__main__":
    bake(*(Path(s) for s in sys.argv[1:]))
