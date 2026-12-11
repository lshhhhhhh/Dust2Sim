"""Measure bilateral, reversible microsteps away from public navigation nodes."""
from array import array
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
from scan import run_scan


def measure(steps, output, log, port=27586, timeout=300):
    raw=(ROOT/"dust2/navigation.json").read_bytes()
    nav=json.loads(raw)
    air={n for route in nav["jumps"] for n in route[1:-1]}
    anchors=[[i,-2476+x*4.4,3239-y*4.4,z*4.4] for i,(x,y,z) in enumerate(nav["nodes"])
             if nav["walk_goal"][i]==i and i not in air]
    code=(HERE/"peek_scan.js").read_text().replace("/*__ANCHORS__*/ []",json.dumps(anchors,separators=(",",":")))
    code=code.replace("/*__STEPS__*/ 6",str(steps)).encode()
    frames=math.ceil(len(anchors)/12*5/64)+12
    text,build=run_scan(code,frames,log,port,timeout=timeout)
    if build!="2000952" or "PEEK_DONE" not in text:
        raise ValueError(f"Incomplete standing-hull check: {log}")
    expected={row[0] for row in anchors}
    values=array("h",[-32768])*(len(nav["nodes"])*16*steps)
    for idx,encoded in re.findall(r"PEEK_TRACK (\d+) ([-\d,|]*);",text):
        i=int(idx)
        expected.remove(i)
        dirs=encoded.split("|")
        if len(dirs)!=16:
            raise ValueError("Partial lateral record")
        for d,row in enumerate(dirs):
            heights=list(map(int,row.split(","))) if row else []
            if len(heights)>steps: raise ValueError("Unexpected lateral distance")
            for step,h in enumerate(heights):
                values[(i*16+d)*steps+step]=h
    if expected: raise ValueError(f"Missing {len(expected)} anchors")
    if sys.byteorder!="little": values.byteswap()
    output.write_bytes(gzip.compress(hashlib.sha256(raw).digest()+values.tobytes(),mtime=0))
    print("anchors",len(anchors),"usable 8-unit samples",sum(x!=-32768 for x in values))
