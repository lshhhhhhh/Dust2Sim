"""Bake walkable ramp patches and resolve their boundaries with the isolated CS2 standing hull."""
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


def main(fine=False,crease=False):
    raw=(ROOT/"dust2/navigation.json").read_bytes()
    rays=gzip.decompress((ROOT/"dust2/lateral-heights.bin.gz").read_bytes())
    nav = json.loads(raw)
    fingerprint = hashlib.sha256(raw).digest()
    assert rays[:32] == fingerprint
    tiles = set()
    for node,(u,v,w) in enumerate(nav['nodes']):
        if nav['walk_goal'][node] != node:
            continue
        x,y,z = (c*4.4 for c in (u,v,w))
        for axis in range(16):
            angle = axis*math.pi/8
            dx,dy = math.cos(angle),math.sin(angle)
            heights = struct.unpack_from('<24h',rays,32+(node*16+axis)*48)
            last = 0
            for k,h in enumerate(heights,1):
                if h == -32768:
                    break
                if h != last:
                    i,j = math.floor((x+dx*k*8)/16), math.floor((y+dy*k*8)/16)
                    layer = round((z+h/16)/16)
                    # Covers oblique body deflections on either side of the guide.
                    tiles.update((i+a,j+b,layer) for a in range(-2,3) for b in range(-2,3))
                last = h
    tiles = sorted({(i*2+a,j*2+b,level) for i,j,level in tiles for a in (0,1) for b in (0,1)})
    size,name = (2,'ramp-edges') if fine else (8,'ramp-tiles')
    if fine:
        # Only refine holes bordering a verified layer. Interior solid geometry
        # and unsupported drops must stay closed.
        base = gzip.decompress((ROOT/'dust2/ramp-tiles.bin.gz').read_bytes())
        assert base[:32] == fingerprint
        levels = {}
        for i,j,*corners in struct.iter_unpack('<6h',base[32:]):
            levels.setdefault((i,j),[]).append(sum(corners)/64)
        def close(i,j,z):
            return any(abs(h-z)<=13 for h in levels.get((i,j),()))
        missing = [(i,j,level) for i,j,level in tiles if not close(i,j,16*level) and
                   any(close(i+a,j+b,16*level) for a,b in ((-1,0),(1,0),(0,-1),(0,1)))]
        tiles = sorted({(4*i+a,4*j+b,level) for i,j,level in missing for a in range(4) for b in range(4)})
        if crease:
            name = 'ramp-creases'
            data = gzip.decompress((ROOT/'dust2/ramp-edges.bin.gz').read_bytes())
            assert data[:32] == fingerprint
            levels.clear()
            for i,j,*corners in struct.iter_unpack('<6h',data[32:]):
                levels.setdefault((i,j),[]).append(sum(corners)/64)
            tiles = [(i,j,level) for i,j,level in tiles if not close(i,j,16*level) and
                     any(close(i+a,j+b,16*level) for a,b in ((1,0),(0,1),(-1,0),(0,-1)))]
    print(name,len(tiles),'tile/layer requests',flush=True)
    script = (HERE/'ramp_scan.js').read_text().replace('/*__TILES__*/ []',json.dumps(tiles,separators=(',',':')))
    script = script.replace('/*__SIZE__*/ 8',str(size))
    script = script.replace('/*__CREASE__*/ false','true' if crease else 'false')
    log = ROOT/'.cache/contact-rc6'/f'{name}-scan.log'
    text,build = run_scan(script.encode(),math.ceil(len(tiles)/(80 if crease else 160)*5/64)+18,log,27680,timeout=480)
    if build != '2000952' or 'RAMP_DONE' not in text:
        raise ValueError(f'Incomplete native survey: {log}')
    rows = set()
    cursor = 0
    for start,end,values in re.findall(r'RAMP_TILE (\d+) (\d+) \[([\d:,/\-]*)\]',text):
        if int(start) != cursor:
            raise ValueError('Missing native batch')
        for item in filter(None,values.split(',')):
            offset,heights = item.split(':')
            i,j,_ = tiles[cursor+int(offset)]
            h = list(map(int,heights.split('/')))
            if crease:
                for x in (0,1):
                    for y in (0,1):
                        idx = 3*y+x
                        rows.add((2*i+x,2*j+y,h[idx],h[idx+1],h[idx+3],h[idx+4]))
            else:
                rows.add((i,j,*h))
        cursor = int(end)
    if cursor != len(tiles) or not rows:
        raise ValueError('Missing native ramp records')
    data = b''.join(struct.pack('<6h',*row) for row in sorted(rows))
    (ROOT/'dust2'/f'{name}.bin.gz').write_bytes(gzip.compress(fingerprint+data,mtime=0))
    print('Certified',len(rows),'ground tiles near changes of elevation')


if __name__=='__main__':
    if '--all' in sys.argv:
        main()
        main(fine=True)
        main(fine=True,crease=True)
    else:
        main('--edges' in sys.argv or '--creases' in sys.argv,'--creases' in sys.argv)
