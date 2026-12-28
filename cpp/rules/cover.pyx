"""Standing-player sightlines in continuous radar coordinates, including height."""
cimport mechanics as mech
import math
import json
import zlib
from bisect import bisect_left
from functools import lru_cache
from typing import NamedTuple

from cs2_map import PACK, SCALE, SMOKE_RADIUS, ASSETS, MAP_NAME, XYZ, world

def _visibility_checker():
    # Standalone match kits already ship the native module. In a normal
    # installation the same extension sits inside awpy. Importing the whole
    # package would also start the DEM analytics stack in all ten workers.
    import sys
    if "awpy._awpy" in sys.modules:
        from awpy._awpy import VisibilityChecker
        return VisibilityChecker
    try:
        from _awpy import VisibilityChecker
        return VisibilityChecker
    except ModuleNotFoundError:
        pass
    from importlib.machinery import ExtensionFileLoader, PathFinder
    from importlib.util import find_spec, module_from_spec
    package = find_spec("awpy")
    if package is not None and package.submodule_search_locations:
        # Only look inside the installed package. The standalone name keeps
        # a later regular import of awpy and awpy._awpy intact.
        spec = PathFinder.find_spec("_awpy", package.submodule_search_locations)
        if spec is not None and isinstance(spec.loader, ExtensionFileLoader):
            try:
                native = module_from_spec(spec)
                spec.loader.exec_module(native)
                return native.VisibilityChecker
            except ImportError:
                # A platform may require its package to locate shared libraries.
                pass
    from awpy._awpy import VisibilityChecker
    return VisibilityChecker


VisibilityChecker = _visibility_checker()


EYE = 60 / SCALE
MESH = VisibilityChecker(ASSETS / (MAP_NAME + ".mesh"))
SAMPLES = ((0, 60), (-12, 45), (12, 45), (0, 27))
# Same head, shoulders and abdomen as perception, plus a centre chest
# and two lower legs. Match the sign of the lateral offset in bullet_entry.
_DAMAGE_SAMPLES = ((1, 0, 60), (2, 0, 45), (3, 0, 27), (4, -12, 45),
                   (5, 12, 45), (6, -5, 13), (7, 5, 13))


def eye(p):
    return (p[0], p[1], p[2] + EYE)


@lru_cache(maxsize=65536)
def clear(a, b):
    if a == b:
        return True
    # A ray grazing a shared triangle edge can round differently in reverse.
    # Only accept an unobstructed segment if both endpoint orders agree.
    start, end = world(a), world(b)
    return MESH.is_visible(start, end) and MESH.is_visible(end, start)


@lru_cache(maxsize=65536)
def silhouette(start, target):
    dx, dy = target[0]-start[0], target[1]-start[1]
    width = math.hypot(dx, dy) or 1.
    source = eye(start)
    points = []
    for lateral, height in SAMPLES:
        offset = lateral / (SCALE * width)
        p = (target[0]+dy*offset, target[1]-dx*offset, target[2]+height/SCALE)
        if clear(source, p):
            points.append(p)
    return tuple(points)


@lru_cache(maxsize=16384)
def _damage_silhouette(start, target):
    """Cache only map geometry. A live plume is tested at shot time."""
    dx, dy = target[0]-start[0], target[1]-start[1]
    width = math.hypot(dx, dy) or 1.
    source = eye(start)
    result = []
    for group, lateral, height in _DAMAGE_SAMPLES:
        offset = lateral / (SCALE * width)
        p = (target[0]+dy*offset, target[1]-dx*offset, target[2]+height/SCALE)
        result.append((group, p, clear(source, p)))
    return tuple(result)


def damage_points(start, target, clouds):
    """Possible aim points once the four-sample perception test has succeeded."""
    origin = eye(start)
    return {group:p for group,p,clear_ray in _damage_silhouette(start, target)
            if clear_ray and not (clouds and obscured(origin, p, clouds))}


def uphill_points(source, feet, clouds):
    """Additional centre and upper samples inside the near face of the head.

    Inputs are an eye position and target feet. The normal eye ray must
    already be visible. Do not use these points to discover hidden players.
    """
    dx, dy = source[0]-feet[0], source[1]-feet[1]
    distance = math.hypot(dx, dy)
    inset = min(5 / SCALE / distance, .5) if distance else 0.
    x, y = feet[0]+dx*inset, feet[1]+dy*inset
    result = []
    for height in (64, 68):
        point = (x, y, feet[2]+height/SCALE)
        if clear(source, point) and not (clouds and obscured(source, point, clouds)):
            result.append(point)
    return tuple(result)


def aim_point(start, target, group):
    """Also available behind cover for recording a stopped bullet."""
    return _damage_silhouette(start, target)[group-1][1]


# Fit to the standing eye at the long crossing and the raised A-site boxes.
# The visible plume can be wider than its opaque interior.
SMOKE_CENTER_Z = 8.
SMOKE_HALF_HEIGHT = 21.
_Z_SCALE = SMOKE_RADIUS / SMOKE_HALF_HEIGHT


class Smoke(NamedTuple):
    """An immutable optical snapshot. The origin is the recorded ground landing."""
    origin: tuple
    radius: float

    def eye_radius(self, floor_z):
        dz = (floor_z + EYE - self.origin[2] - SMOKE_CENTER_Z) * _Z_SCALE
        return math.sqrt(max(0., self.radius**2 - dz*dz))

    def contains(self, feet):
        dx, dy = feet[0]-self.origin[0], feet[1]-self.origin[1]
        dz = (feet[2]+EYE-self.origin[2]-SMOKE_CENTER_Z)*_Z_SCALE
        return self.radius > 0 and dx*dx + dy*dy + dz*dz <= self.radius**2

    def blocks(self, start, end):
        # Scale the vertical axis once, then test a finite 3D segment.
        if self.radius <= 0:
            return False
        x, y, z = self.origin
        a, b, c = start[0]-x, start[1]-y, (start[2]-z-SMOKE_CENTER_Z)*_Z_SCALE
        dx, dy, dz = end[0]-start[0], end[1]-start[1], (end[2]-start[2])*_Z_SCALE
        return mech.smoke_blocks(a,b,c,dx,dy,dz,self.radius)


# The smoke index ships beside the map loader. Only the referee ever
# opens a volume, and only for the current map and exact landing node.
cdef extern from "smoke_volume.hpp" namespace "dust":
    double smoke_density(const unsigned char*,double,double,double) noexcept
    double smoke_depth(const unsigned char*,double,double,double,double,double,double) noexcept

_SAMPLE_AGES = (3, 5, 15, 50, 95, 101, 104)
_PACK = ASSETS.parent / "smoke_data" / (MAP_NAME + ".smk")


@lru_cache(maxsize=1)
def _volume_index():
    with _PACK.open("rb") as source:
        header = json.loads(source.readline())
        offset = source.tell()
    if (header["format"] != 1 or header["map"] != MAP_NAME or header["build"] != PACK.hull_build
            or tuple(header["ages"]) != _SAMPLE_AGES):
        raise ValueError(f"Incompatible smoke volume table: {_PACK}")
    index = {}
    for node, x, y, z, size in header["rows"]:
        px, py, pz = world(XYZ[node])
        if node in index or size <= 0 or math.dist((px,py,pz+7.),(x,y,z)) > .04:
            raise ValueError(f"Smoke landing {node} does not match {MAP_NAME}")
        index[node] = (offset,size)
        offset += size
    if offset != _PACK.stat().st_size:
        raise ValueError(f"Truncated smoke volume table: {_PACK}")
    return index


@lru_cache(maxsize=16)
def _volume_samples(node):
    offset, size = _volume_index()[node]
    with _PACK.open("rb") as source:
        source.seek(offset)
        raw = zlib.decompress(source.read(size))
    if len(raw) != len(_SAMPLE_AGES) * 32768:
        raise ValueError(f"Incorrect smoke grid size for node {node}")
    return tuple(raw[i:i+32768] for i in range(0,len(raw),32768))


def baked_nodes():
    return frozenset(_volume_index())


def _threshold(age):
    # Contrast attenuation fitted to stationary target rows in CS2. The
    # server already describes a dense field while the client is blooming.
    if age == 3:
        return 3650.
    if age <= 98:
        # Cross-check against the A-short high-box shot: head above the
        # cloud, both shoulders obscured.
        return 220.
    return (430.,680.,970.,1260.,1550.,2200.)[age-99]


cdef class BakedSmoke:
    cdef readonly tuple origin
    cdef readonly int node, age
    cdef readonly double radius
    cdef bytes low, high
    cdef double mix, threshold

    def __init__(self, node, age, radius):
        if not 3 <= age <= 104:
            raise ValueError("Baked smoke only covers the optical lifetime")
        self.node, self.age = node, age
        self.origin = tuple(XYZ[node])
        self.radius = radius
        samples = _volume_samples(node)
        hi = bisect_left(_SAMPLE_AGES,age)
        lo = max(0,hi-1) if _SAMPLE_AGES[hi]!=age else hi
        self.low, self.high = samples[lo], samples[hi]
        self.mix = 0. if hi==lo else (age-_SAMPLE_AGES[lo])/(_SAMPLE_AGES[hi]-_SAMPLE_AGES[lo])
        self.threshold = _threshold(age)

    def eye_radius(self, floor_z):
        # Approximate display radius retained for the original radar API.
        return Smoke(self.origin,self.radius).eye_radius(floor_z)

    def contains(self, feet):
        cdef double x=(feet[0]-self.origin[0])*SCALE
        cdef double y=(self.origin[1]-feet[1])*SCALE
        cdef double z=(feet[2]-self.origin[2])*SCALE+53.
        cdef double d=smoke_density(self.low,x,y,z)
        if self.mix:
            d += self.mix*(smoke_density(self.high,x,y,z)-d)
        # Local plume membership for the smoke-exit cue, not a sight ray.
        return d >= 5.*math.sqrt(self.threshold / 220.)

    def opacity(self, start, end):
        cdef double x=(start[0]-self.origin[0])*SCALE
        cdef double y=(self.origin[1]-start[1])*SCALE
        cdef double z=(start[2]-self.origin[2])*SCALE-7.
        cdef double dx=(end[0]-start[0])*SCALE
        cdef double dy=(start[1]-end[1])*SCALE
        cdef double dz=(end[2]-start[2])*SCALE
        cdef double total=smoke_depth(self.low,x,y,z,dx,dy,dz)
        if self.mix:
            total += self.mix*(smoke_depth(self.high,x,y,z,dx,dy,dz)-total)
        return total/self.threshold

    def blocks(self, start, end):
        return self.opacity(start,end) >= 1.


def landed_smoke(node, age, radius):
    if radius>0 and 3<=age<=104 and node in _volume_index():
        return BakedSmoke(node,age,radius)
    return Smoke(tuple(XYZ[node]),radius)


def obscured(start, end, clouds):
    """Different smoke layers can obscure a ray together."""
    cdef double depth = 0.
    for cloud in clouds:
        if isinstance(cloud, BakedSmoke):
            depth += cloud.opacity(start,end)
            if depth >= 1.:
                return True
        elif cloud.blocks(start,end):
            return True
    return False


def crosses_smoke(start, end, center, radius):
    """Compatibility helper for callers passing two floor positions."""
    return Smoke(center, radius).blocks(eye(start), eye(end))


def exposed(start, target, clouds, radius=None):
    points = silhouette(start, target)
    if not clouds or not points:
        return points
    if radius is not None:  # Pre-1.1.4 callers supply uniform ground centers.
        clouds = tuple(Smoke(c, radius) for c in clouds)
    origin = eye(start)
    return tuple(p for p in points if not obscured(origin, p, clouds))
