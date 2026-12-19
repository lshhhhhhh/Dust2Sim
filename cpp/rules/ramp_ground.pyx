"""Walk a segment across measured ground, following one continuous floor layer."""
cimport mechanics as mech
import gzip
import hashlib
import math
import struct
from functools import lru_cache

from bodies import SCALE
from map_dust2 import ASSETS

TILE = 8
EDGE_TILE = 2
SEAM = .35  # Sub-unit seam between two independently surveyed patches.
MAP_HASH = hashlib.sha256((ASSETS/'navigation.json').read_bytes()).digest()
ROW = struct.Struct('<6h')


def load_floors(name):
    data = gzip.decompress((ASSETS/name).read_bytes())
    if data[:32] != MAP_HASH or (len(data)-32)%ROW.size:
        raise ValueError(f'{name} belongs to a different navigation mesh')
    index = {}
    for offset,(i,j,*_) in enumerate(ROW.iter_unpack(memoryview(data)[32:])):
        index.setdefault(i<<16 | (j&65535),32+offset*ROW.size)

    @lru_cache(maxsize=8192)
    def layers(i,j):
        if not (-32768<=i<=32767 and -32768<=j<=32767):
            return ()
        k = index.get(i<<16 | (j&65535))
        values = []
        while k is not None and k<len(data):
            x,y,*h = ROW.unpack_from(data,k)
            if (x,y)!=(i,j):
                break
            values.append(tuple(v/16+.125 for v in h))
            k += ROW.size
        return tuple(values)
    return layers


def height(layer,x,y):
    a,b,c,d = layer
    return mech.floor_height(a,b,c,d,x,y)


coarse = load_floors('ramp-tiles.bin.gz')
flat = load_floors('flat-tiles.bin.gz')
edges = load_floors('ramp-edges.bin.gz')
creases = load_floors('ramp-creases.bin.gz')


@lru_cache(maxsize=8192)
def floors(i,j):
    layers = coarse(i,j)
    x,y = i%2,j%2
    for layer in flat(i//2,j//2):
        child = tuple(height(layer,(x+a)/2,(y+b)/2) for b in (0,1) for a in (0,1))
        if child not in layers:
            layers += (child,)
    return layers


def nearest(layers,x,y,z,tolerance):
    best, distance = None, math.inf
    for layer in layers:
        h = height(layer,x,y)
        diff = abs(h-z)
        if diff <= tolerance and diff < distance:
            best,distance = layer,diff
    return best


def walk(grid,size,x,y,z,ex,ey,tolerance):
    dx,dy = ex-x,ey-y
    # Split at every crossed grid line, including a possible exit and re-entry
    # at a different height. Looking up just the endpoints can cross a ledge.
    cuts = [0.,1.]
    for start,end,delta in ((x,ex,dx),(y,ey,dy)):
        lo,hi = sorted((start,end))
        for k in range(math.floor(lo/size)+1,math.ceil(hi/size)):
            cuts.append((k*size-start)/delta)
    cuts.sort()
    previous = 0.
    for t in cuts[1:]:
        if t-previous < 1e-12:
            continue
        mid = .5*(previous+t)
        i,j = math.floor((x+dx*mid)/size),math.floor((y+dy*mid)/size)
        u,v = x/size-i,y/size-j
        du,dv = dx/size,dy/size
        gap = tolerance if previous==0 else SEAM
        layer = nearest(grid(i,j),u+previous*du,v+previous*dv,z,gap)
        if layer is None:
            if size==1:
                return None
            finer,span = (creases,1) if size==EDGE_TILE else (edges,EDGE_TILE)
            z = walk(finer,span,x+previous*dx,y+previous*dy,z,x+t*dx,y+t*dy,gap)
            if z is None:
                return None
        else:
            z = height(layer,u+t*du,v+t*dv)
        previous = t
    return z


def trace(a,b,*,project=False):
    """Return grounded endpoint. Only a generated horizontal step may project its final Z."""
    x,y,z = (v*SCALE for v in a)
    ex,ey,ez = (v*SCALE for v in b)
    z = walk(floors,TILE,x,y,z,ex,ey,1.25)
    if z is None or (not project and abs(z-ez)>1.25):
        return None
    return (b[0],b[1],z/SCALE)


def inclined(point):
    """The flat referee admits up to one unit of relief across a 16-unit tile."""
    x,y,z = (v*SCALE for v in point)
    for size,grid in ((TILE,coarse),(EDGE_TILE,edges),(1,creases)):
        i,j = math.floor(x/size),math.floor(y/size)
        layer = nearest(grid(i,j),x/size-i,y/size-j,z,1.25)
        if layer is not None:
            a,b,c,d = layer
            return max(abs(b-a),abs(d-c),abs(c-a),abs(d-b))>size/16
    return False
