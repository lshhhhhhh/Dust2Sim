"""Merge verified smoke samples without changing any previous volume."""
import argparse
import json
import math
import os
from pathlib import Path
import sys
import zlib


def read_pack(path, world, map_name):
    header, payload = path.read_bytes().split(b"\n", 1)
    meta = json.loads(header)
    if meta["map"] != map_name:
        raise ValueError(f"Wrong map in {path}")
    blocks = {}
    off = 0
    for row in meta.pop("rows"):
        node,x,y,z,size = row
        if (node in blocks or not 0 <= node < len(world)
                or math.dist(world[node], (x,y,z-7)) > .04):
            raise ValueError(f"Wrong landing {node} in {path}")
        blob = payload[off:off+size]
        samples = zlib.decompress(blob)
        if (len(blob) != size or len(samples) != 32768*len(meta["ages"])
                or not all(any(samples[i:i+32768]) for i in range(0,len(samples),32768))):
            raise ValueError(f"Missing smoke samples for {node}")
        blocks[node] = row,blob
        off += size
    if off != len(payload):
        raise ValueError("Unexpected pack length")
    return meta,blocks


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("catalogue",type=Path)
    p.add_argument("additional",type=Path)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    report = json.loads(args.catalogue.with_suffix(".audit.json").read_bytes())
    os.environ["CS2SIM_MAP"] = os.environ["DUST2SIM_MAP"] = report["map"]
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0,str(root))
    from cs2_map import XYZ, MAP_NAME, world
    points = list(map(world,XYZ))
    old = root/"smoke_data"/(MAP_NAME+".smk")
    meta,blocks = read_pack(old,points,MAP_NAME)
    other,added = read_pack(args.additional,points,MAP_NAME)
    required = {v["target"] for v in json.loads(args.catalogue.read_bytes()).values()
                if v["kind"] == "smoke"}
    if (other != meta or added.keys() != required - blocks.keys()
            or added.keys() != set(report["missing_smoke"])):
        raise ValueError("Smoke samples do not match the new map and catalogue")
    blocks.update(added)
    keys = sorted(blocks)
    header = json.dumps(dict(meta,rows=[blocks[k][0] for k in keys]),separators=(",",":"))
    tmp = args.output.with_suffix(".smk.next")
    tmp.write_bytes(header.encode()+b"\n"+b"".join(blocks[k][1] for k in keys))
    if read_pack(tmp,points,MAP_NAME) != (meta,blocks):
        raise ValueError("Pack verification failed")
    tmp.replace(args.output)
    print(MAP_NAME,len(added),"new,",len(blocks),"verified")


if __name__ == "__main__":
    main()
