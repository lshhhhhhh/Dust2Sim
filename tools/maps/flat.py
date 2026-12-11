"""Bake standing-hull clearance for contact sliding on flat Dust II floors."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
from scan import run_scan


def main():
    raw=(ROOT/"dust2/navigation.json").read_bytes()
    nav = json.loads(raw)
    tiles = set()
    for node, (x, y, z) in enumerate(nav["nodes"]):
        if nav["walk_goal"][node] != node:
            continue
        i, j = math.floor(x*4.4/16), math.floor(y*4.4/16)
        layer = round(z*4.4/16)
        tiles.update((i+dx, j+dy, layer) for dx in range(-3,4) for dy in range(-3,4))
    tiles = sorted(tiles)
    print("checking", len(tiles), "candidate tiles", flush=True)
    script = (HERE/"flat_scan.js").read_text().replace("/*__TILES__*/ []", json.dumps(tiles,separators=(",",":")))
    log = ROOT/".cache/contact-rc5/flat-scan.log"
    text, build = run_scan(script.encode(), math.ceil(len(tiles)/160*5/64)+18, log, 27668, timeout=300)
    if build != "2000952" or "SLIDE_DONE" not in text:
        raise ValueError(f"Incomplete native clearance survey: {log}")
    valid = set()
    cursor = 0
    for begin, end, values in re.findall(r"SLIDE_TILE (\d+) (\d+) \[([\d:,/\-]*)\]", text):
        if int(begin) != cursor:
            raise ValueError("Missing tile batch")
        for pair in filter(None, values.split(",")):
            offset, heights = pair.split(":")
            x,y,_ = tiles[cursor+int(offset)]
            valid.add((x,y,*map(int,heights.split("/"))))
        cursor = int(end)
    if cursor != len(tiles) or not valid:
        raise ValueError("Missing tile results")
    data = b"".join(struct.pack("<6h", *t) for t in sorted(valid))
    (ROOT/"dust2/flat-tiles.bin.gz").write_bytes(gzip.compress(hashlib.sha256(raw).digest()+data,mtime=0))
    print("accepted", len(valid), "flat tiles")


if __name__ == "__main__":
    main()
