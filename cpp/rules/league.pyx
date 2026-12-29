"""Economy rounds and observer-specific flash cues for the 2D league."""
cimport mechanics as mech
import math
import heapq
import cover
import aim_ray
import c4_blast
import weapon_loot
from sound_spray import SoundSpray
from team_buy import BUY_TICKS, TRANSFERABLE, shop_tick
import lateral
from cs2_map import PACK, EDGES, WALK_GOAL, SCALE
from _dust2sim_physics import __version__ as RULES_REVISION
import random
from collections import Counter, defaultdict
from functools import lru_cache
from bodies import EYE, HEIGHT, RADIUS, WIDTH, bullet_entry

from locomotion import GroundGame, Rail, RUN_SPEED, KNIFE_SPEED, GRENADE_SPEED, STEP_MS, WALK_RATIO
from game import (Game, C4_DETONATED, ROUND_TIME_EXPIRED, TICK_MS, ROUND_TICKS, FUSE_TICKS, PLANT_TICKS, DEFUSE_TICKS,
                  KIT_DEFUSE_TICKS, SMOKE_TICKS, distance2, ticks)
from loadout import (GRENADE_LIMITS, TOTAL_GRENADES, MAX_CASH, PRICES, SIDE_PRICES, WEAPONS, magazine, HIT_LOCATIONS, bullet_damage, issue_ammo,
                     new_half, purchase, wallet, weapon_side)
from cs2_map import (AIR_NEXT, JUMP_ROUTES, JUMP_STEPS, MID_DOORS, NAV, SITES, SMOKE_RADIUS, STEP, XY, XYZ, advance,
                       exposure_percent, smoke_landing, SMOKE_SPOTS, static_visible, stride_path, shot_clearance)
from utility_lineups import LINEUPS, find_lineup, upcoming_lineup, lineup_table, sampled_track, world_track, burn_pattern


POST_ROUND_TICKS = ticks(5)
FLASH_TICKS = ticks(1.625)
# Flashbang, measured on a CS2 2000952 server and client, 2026-12-11.
# Effect length falls linearly with distance (CS2 units) and is scaled by the
# angle between the view and the burst. The screen stays fully white for the
# effect length minus FLASH_FADE_SECONDS, then fades.
FLASH_BASE_SECONDS = 5.36
FLASH_SECONDS_PER_UNIT = 0.00178
FLASH_FADE_SECONDS = 3.25
FLASH_ANGLE_BANDS = ((53, 1.), (72, .7), (101, .4), (180, .2))
FLASH_FULL_SECONDS = FLASH_BASE_SECONDS - FLASH_FADE_SECONDS   # nearest possible full white
FLASH_EFFECT_SECONDS = FLASH_BASE_SECONDS
FLASH_RANGE = 125  # 550 CS units for unaided direct throws
EFFECT_RADIUS = FLASH_BASE_SECONDS / FLASH_SECONDS_PER_UNIT / SCALE


def flash_seconds(distance, angle):
    """Effect length for a burst at a radar distance seen at an angle in degrees."""
    strength = next(k for limit, k in FLASH_ANGLE_BANDS if angle <= limit)
    return mech.flash(distance, strength, FLASH_BASE_SECONDS, FLASH_SECONDS_PER_UNIT, SCALE)
TURN_SPEED = 60
# Match the 16:9 observer projection (focal length = 2/3 of screen height).
HALF_FOV = math.degrees(math.atan(4 / 3))
HE_TICKS = ticks(1.625)
FIRE_TRAVEL_TICKS = ticks(1.171875)
SMOKE_TRAVEL_TICKS = ticks(1.9765625)
# Public compatibility default for callers that only check whether a path exists.
AREA_TICKS = HE_TICKS
TRAVEL_TICKS = {"he": HE_TICKS, "fire": FIRE_TRAVEL_TICKS, "smoke": SMOKE_TRAVEL_TICKS}
AREA_RANGE = SMOKE_RANGE = FLASH_RANGE
REACH_BY_KIND = {"flash": FLASH_RANGE, "he": AREA_RANGE, "fire": AREA_RANGE, "smoke": SMOKE_RANGE}
# Measured on a CS2 2000952 dedicated server, 2026-12-11.
# Health loss of an unarmored enemy by distance from the burst to the body centre, CS2 units.
DEFUSED = "守方解除装置"
HE_CURVE = ((0,98),(16,96),(48,89),(80,76),(120,57),(160,37),(200,19),(250,8),(300,3),(340,1),(350,0))
HE_RADIUS = 350 / SCALE
HE_ARMOR_SHARE = .4      # part of HE damage an armored body takes on armor
BODY_CENTRE = 36 / SCALE


def he_damage(distance):
    """Unarmored HE health loss at a distance in radar units."""
    d = distance * SCALE
    for (a,va),(b,vb) in zip(HE_CURVE,HE_CURVE[1:]):
        if d <= b:
            return round(mech.between(d,a,va,b,vb))
    return 0
FIRE_RADIUS = 28  # Unrecorded direct throws only.
# Fitted to victim hulls and controls at the same GOTV damage events.
CELL_REACH = 61 / SCALE
SMOKE_EXTINGUISH_RADIUS = 24
# Decision ticks after detonation, fraction of the opaque semi-axes. Keep the
# original entity lifetime and the native detonation clock independent.
SMOKE_PROFILE = ((0, 0.), (2, 0.), (3, .45), (4, .8), (5, 1.),
                 (99, 1.), (101, .8), (104, .4), (105, 0.), (SMOKE_TICKS, 0.))
THROW_WINDUP = 6
THROW_REDRAW = 1
# Compatibility field for scripts waiting whole ticks for any firearm.
# Individual release times use the deployed weapon, as for ordinary switches.
THROW_TO_GUN = math.ceil(max(weapon_loot.DEPLOY_MS.values()) / TICK_MS)
THROW_SPEED = 750  # weapons.vdata, m_flThrowVelocity
FIRE_TICKS = ticks(7.03)
CT_FIRE_TICKS = ticks(5.5)
# Modal ticks after ignition on CS2 2000955. Keep the 64 Hz timing for
# cumulative damage even though the referee resolves areas at 5 Hz.
FIRE_RAMP_64 = (27,40,53,65,78,91,104,117)
FIRE_FIRST = ticks(FIRE_RAMP_64[0]/64)
FIRE_FULL = FIRE_FIRST + len(FIRE_RAMP_64)
FIRE_PEAK = 8
FIRE_HP_SCALE = 80  # sixteenths of HP and the friendly 2/5 are both exact


def fire_pulse(age):
    """Fixed point HP by age of the fire, not time inside it."""
    if age < FIRE_FIRST:
        return 0
    if age >= FIRE_FULL:
        return FIRE_PEAK * FIRE_HP_SCALE
    # Linear 0 -> 8 HP over two seconds. See docs/hit-response.md.
    return FIRE_RAMP_64[age-FIRE_FIRST] * FIRE_PEAK * FIRE_HP_SCALE // (2*64)


WALK_SPEED = WALK_RATIO
# CS2 client 2000955, soundevents/game_sounds_{footsteps,weapons}.vsndevts.
# Ordinary concrete and disarmstart have separate zero-volume endpoints.
FOOTSTEP_RADIUS = 1100 / SCALE
DEFUSE_RADIUS = 2000 / SCALE
# Unsuppressed shots have a SingleDistant child. Its last knot is NONZERO.
# Use the broadcast limit for that layer, not the end of the primary curve.
GUN_BROADCAST = 9000 / SCALE
GUN_BLEND_START = 800 / SCALE
GUN_MAIN_END = {
    "AK-47": 2500 / SCALE, "M4A4": 2500 / SCALE, "AWP": 2800 / SCALE,
    "Desert Eagle": 2500 / SCALE, "Glock-18": 2500 / SCALE,
    "MAC-10": 2500 / SCALE, "MP9": 2500 / SCALE,
    "USP-S": 1400 / SCALE,  # SilencedShot ends at zero with no distant layer.
}
GUN_SECTORS = len(lateral.DIRECTIONS)


def gunshot_cue(weapon, source, listener):
    """Lossy direction in the existing look convention, no speaker or aim target."""
    # Both the CS2 muzzle event and the listener's eye are 60 units above the feet.
    distance = math.dist(source, listener)
    main = GUN_MAIN_END[weapon]
    if distance >= (main if weapon == "USP-S" else GUN_BROADCAST):
        return None
    band = "near" if distance <= GUN_BLEND_START else "mid" if distance < main else "far"
    dx, dy = source[0] - listener[0], source[1] - listener[1]
    yaw = None
    if dx or dy:
        sector = round(math.atan2(dy, dx) * GUN_SECTORS / math.tau) % GUN_SECTORS
        yaw = round(360 * sector / GUN_SECTORS) % 360
    return dict(weapon=weapon, yaw=yaw, range=band)


DEFUSE_SOUND_TICKS = ticks(4)
SMOKE_SOUND_HIT_CAP = .25
SMOKE_SOUND_HIT_FLOOR = .05
SMOKE_SOUND_RANGE = 800.  # CS units, independent of the listener's current hearing radius


def smoke_sound_chance(distance_cs):
    """Legacy distance hint for scripts only. Never used to resolve a sound shot."""
    fraction = min(1., max(0., distance_cs / SMOKE_SOUND_RANGE))
    return SMOKE_SOUND_HIT_CAP - (SMOKE_SOUND_HIT_CAP - SMOKE_SOUND_HIT_FLOOR) * fraction


def _ray(start, end):
    length = math.dist(start, end)
    if not length:
        return None
    return tuple((b-a)/length for a,b in zip(start,end))


@lru_cache(maxsize=16384)
def high_cover_target(start, feet):
    """Refine a *static* head-only contact. Do not acquire new contacts.

    None means outside the fitted population. Otherwise return one legal
    upper-body aim point, or the head when every upper-body ray is blocked.
    Test against the near surface of the same cylinders as bullet_path.
    Smoke and intervening players are live and never enter this cache.
    """
    points = cover.damage_points(start, feet, ())
    if len(points) != 1 or 1 not in points:
        return None
    source = cover.eye(start)
    dx, dy = feet[0]-start[0], feet[1]-start[1]
    width = math.hypot(dx, dy) or 1.
    # Same 9 x 5 grid as the DEM fit. Prefer a central chest hit to a
    # shoulder. A ray entering the head first is not a body alternative.
    for side in (0, -3, 3, -6, 6, -9, 9, -12, 12):
        offset = side/(width*SCALE)
        x, y = feet[0]+dy*offset, feet[1]-dx*offset
        for height in (51, 53, 49, 55, 47):
            axis = _ray(source, (x,y,feet[2]+height/SCALE))
            if axis is None:
                continue
            entry = bullet_entry(source,axis,feet)
            if entry is None or entry[1] not in (2,4,5):
                continue
            point = tuple(a+d*(entry[0]+1e-6) for a,d in zip(source,axis))
            if cover.clear(source, point):
                return entry[1], point
    return 1, points[1]


def smoke_shot_point(spray, start, gun, side, ms, cycle, recovery):
    return spray.shoot(start,gun,side,ms,cycle,recovery)


PLAYER_RADIUS = RADIUS
FRIENDLY_BULLET_SCALE = .33
FRIENDLY_HE_SCALE = .85
FRIENDLY_FIRE_SCALE = .4
AREA_NAMES = {"he":"手雷","fire":"燃烧弹","smoke":"烟雾弹"}
BRAKING_PER_TICK = 0.6  # Fraction of full movement speed recovered per 200 ms.


def bearing(source, target):
    x,y = XY[source]
    tx,ty = XY[target]
    return math.degrees(math.atan2(ty-y, tx-x)) % 360


def delta_angle(target, current):
    return (target-current+180) % 360-180


def in_view(start, yaw, point):
    dx, dy = point[0]-start[0], point[1]-start[1]
    return mech.in_view(dx, dy, yaw, HALF_FOV + 1e-9)


def smoke_radius(age):
    if age < 0:
        return 0.
    for (a, lo), (b, hi) in zip(SMOKE_PROFILE, SMOKE_PROFILE[1:]):
        if age <= b:
            return SMOKE_RADIUS * mech.between(age,a,lo,b,hi)
    return 0.


@lru_cache(maxsize=512)
def smoke_field(tick, layers):
    """A same-node refresh never erases a fully bloomed earlier cloud."""
    field = []
    for node, ends in layers:
        # On equal radii keep the older, developed volume.
        radius, age = max((smoke_radius(a), a) for a in
                          (tick + SMOKE_TICKS - end for end in ends))
        if radius > 0:
            field.append((node, cover.landed_smoke(node, age, radius)))
    return tuple(field)


# The presence of a walking route never authorizes a throw.
# A generic action models a short direct toss only. Any ricochet,
# blind throw over cover or long lineup needs a measured track.
def _direct(kind, feet, target, duration):
    floor = tuple(XYZ[target])
    if math.dist(feet, floor) > REACH_BY_KIND[kind]:
        return ()
    start = cover.eye(feet)
    end = (floor[0],floor[1],floor[2]+{"he":18,"flash":48,"smoke":7,"fire":4}[kind]/SCALE)
    if not cover.clear(start,cover.eye(floor)) or not cover.clear(start,end):
        return ()
    # A dropped smoke hits the ground early, then waits there for bloom.
    drop = kind == "smoke" and math.dist(feet,floor)*SCALE < 32
    flight = min(duration, 3) if drop else duration
    seconds = flight*TICK_MS/1000
    lift = 160*seconds**2/SCALE
    velocity = ((end[0]-start[0])/seconds,(end[1]-start[1])/seconds,(end[2]-start[2]+lift)/seconds)
    if math.hypot(*velocity)*SCALE > THROW_SPEED:
        return ()
    dx,dy = end[0]-start[0],end[1]-start[1]
    radius = 2/SCALE
    lateral = radius / (math.hypot(dx,dy) or 1)
    offsets = ((0,0,0),(-dy*lateral,dx*lateral,0),(dy*lateral,-dx*lateral,0),
               (0,0,radius),(0,0,-radius))
    samples = [start]
    # Subdivide each 200 ms step so the chords stay within 0.1 CS units
    # of the parabola. Sweep the centre and four sides of the projectile.
    last = start
    for i in range(1,flight*4+1):
        u = i/(flight*4)
        p = (start[0]+u*dx,start[1]+u*dy,start[2]+u*(end[2]-start[2])+lift*u*(1-u))
        for a,b,c in offsets:
            if not cover.clear((last[0]+a,last[1]+b,last[2]+c),(p[0]+a,p[1]+b,p[2]+c)):
                return ()
        last = p
        samples.append(p)
    samples[-1] = end
    samples.extend([end]*((duration-flight)*4))
    return tuple(samples)


@lru_cache(maxsize=4096)
def _solution(kind, source, target, feet, duration):
    if not (0 <= source < len(XYZ) and 0 <= target < len(XYZ)):
        return None
    if source in AIR_NEXT or target in AIR_NEXT:
        return None
    name = find_lineup(kind, source, target, feet)
    if name:
        return name, sampled_track(name), world_track(name)
    # A measured grenade can land on a crate the thrower cannot walk onto.
    # This exception applies only to the complete, position-checked setup.
    if target != source and WALK_GOAL[target] != target:
        return None
    samples = _direct(kind,feet,target,duration)
    if not samples:
        return None
    track = tuple((i,*PACK.world(p)) for i,p in enumerate(samples))
    return None, samples[::4], track


def throw_solution(kind, source, target, feet=None):
    if kind not in REACH_BY_KIND or not (0 <= source < len(XYZ) and 0 <= target < len(XYZ)):
        return None
    duration = FLASH_TICKS if kind=="flash" else TRAVEL_TICKS[kind]
    return _solution(kind,source,target,tuple(XYZ[source] if feet is None else feet),duration)


@lru_cache(maxsize=1)
def _cue_grid():
    grid = defaultdict(list)
    for n,(x,y,z) in enumerate(XYZ):
        if n not in AIR_NEXT and n==WALK_GOAL[n]:
            grid[int(x//32),int(y//32)].append(n)
    return grid


@lru_cache(maxsize=8192)
def _cue_node(point):
    # Older scripts expect a nav ID. Only the cue ID is quantized.
    grid = _cue_grid()
    x,y = int(point[0]//32),int(point[1]//32)
    local = [n for i in range(x-1,x+2) for j in range(y-1,y+2) for n in grid.get((i,j),())]
    return min(local or (n for nodes in grid.values() for n in nodes),
               key=lambda n: math.dist(XYZ[n],point))


def _flash_nodes(source,target,points):
    return (source, *(_cue_node(p) for p in points[1:-1]), target)


def flash_path(source,target):
    solution = throw_solution("flash",source,target)
    return _flash_nodes(source,target,solution[1]) if solution else ()


def area_path(source,target,travel_ticks=AREA_TICKS,*,kind=None,exact=False):
    """The public path query applies the same gates as start and release."""
    if kind is None:
        kind = {SMOKE_TRAVEL_TICKS:"smoke", FIRE_TRAVEL_TICKS:"fire"}.get(travel_ticks,"he")
    if not 0 <= target < len(XYZ):
        return ()
    if kind == "smoke" and not exact and not find_lineup(kind,source,target):
        target = smoke_landing(target)
    solution = throw_solution(kind,source,target)
    return tuple(list(p[:2]) for p in solution[1]) if solution else ()


def _flash_trail(f):
    return [list(p[:2]) for p in f["points"]] if "points" in f else [XY[n] for n in f["path"]]


def in_patch(center,node,radius):
    return math.dist(XYZ[center],XYZ[node])<=radius and static_visible(center,node)


def gun_ready_at(unit):
    return max(unit["ready"], unit["gun_after_throw"])


def throw_ready_at(unit):
    return max(unit["ready"], unit["hands_after_throw"], unit.get("weapon_action_turn", 0))


def throw_status(unit):
    pending = unit["throwing"]
    return dict(ready=gun_ready_at(unit),next_throw_turn=throw_ready_at(unit),
                throwing=dict(pending) if pending is not None else None)


@lru_cache(maxsize=8192)
def smoke_touches_fire(cloud, fire):
    if math.dist(XYZ[cloud], XYZ[fire]) > SMOKE_EXTINGUISH_RADIUS + FIRE_RADIUS:
        return False
    if static_visible(cloud, fire):
        return True
    # A ledge can hide both centers while the effects reach common ground.
    return any(in_patch(cloud,node,SMOKE_EXTINGUISH_RADIUS) and in_patch(fire,node,FIRE_RADIUS)
               for node in range(len(XYZ)))


@lru_cache(maxsize=65536)
def cell_touches(cell, feet):
    # A growing plume extends up from the recorded surface. Test the sphere
    # at its top against the player's actual hull, then reject a solid divider.
    dx = max(0., abs(feet[0]-cell[0])-RADIUS)
    dy = max(0., abs(feet[1]-cell[1])-RADIUS)
    dz = max(0., feet[2]-cell[2]-HEIGHT, cell[2]-feet[2])
    if dx*dx + dy*dy + dz*dz > CELL_REACH**2:
        return False
    return cover.clear((cell[0], cell[1], cell[2]+BODY_CENTRE),
                       (feet[0], feet[1], feet[2]+BODY_CENTRE))


def _cell_xyz(point):
    # Use the same map coordinates and precision on the wire and in the tape.
    return [round(c,4) for c in point]


def _seen_cells(cells, eye, yaw, clouds):
    # Trace to the plume sample used by cell_touches. The recorded base itself
    # can be embedded in the floor. Never quantize the ray to a nav node.
    seen = []
    for point in cells:
        if not in_view(eye, yaw, point):
            continue
        target = (point[0], point[1], point[2]+BODY_CENTRE)
        if cover.clear(eye, target) and not (clouds and cover.obscured(eye, target, clouds)):
            seen.append(_cell_xyz(point))
    return seen


@lru_cache(maxsize=16384)
def smoke_touches_cell(cloud, cell):
    return (math.dist(XYZ[cloud], cell) <= SMOKE_EXTINGUISH_RADIUS and
            cover.clear(cover.eye(XYZ[cloud]), cover.eye(cell)))


class BurnField:
    """Per-throw state. Only the immutable measurement is shared between games."""
    def __init__(self, name, ct, start):
        self.name = name
        self.start = start
        self.pattern = burn_pattern(name, ct)
        self.extinguished = set()
        self.cells = ()

    def advance(self, tick, smoke):
        age_ms = (tick-self.start)*TICK_MS
        cells = []
        last_cloud = None
        for onset, point in self.pattern:
            if onset*1000 > age_ms*64:
                break
            if point in self.extinguished:
                continue
            for cloud, end in smoke.items():
                if end > tick and smoke_touches_cell(cloud, point):
                    self.extinguished.add(point)
                    last_cloud = cloud
                    break
            else:
                cells.append(point)
        self.cells = tuple(cells)
        return None if cells else last_cloud

    def touches(self, feet):
        return any(cell_touches(point, feet) for point in self.cells)


class LeagueGame(GroundGame, Game):
    round_ticks = ROUND_TICKS + BUY_TICKS

    def __init__(self, n, seed, accounts=None):
        super().__init__(n, seed)
        # Assign the objective independently of the random stream used for shots.
        self.c4_carrier = random.Random(f"dust-c4:{seed}").randrange(5)
        self.fire_order_rng = random.Random(f"dust-fire-order:{seed}")
        self.sound_seed = seed
        self.sound_sprays = {}
        self.smoke_axes = []
        self.shot_clock = 0
        self.dropped_c4 = None
        self.c4_damage = []
        self.last_dropper = None
        self.reclaim_at = 0
        accounts = accounts or [new_half(), new_half()]
        self.losses = [account["losses"] for account in accounts]
        self.flashes = []
        self.airborne = []
        self.throw_events = []
        self.fires = {}
        self.burn_fields = {}
        # A seat learns only patches it physically touches. A new fire on the
        # same node gets a fresh contact set, even before the old one expires.
        self.fire_contacts = {}
        # Preserve fractional fire loss across pulses and exits in this round.
        self.fire_remainder = [0] * len(self.units)
        self.in_fire = set()
        self.damage_taken = defaultdict(Counter)
        self.area_events = []
        self.area_damage = []
        self.flash_events = []
        self.next_flash = 0
        self.edge_markers = {}
        self.smoke_overlaps = {}
        self.at_boundary = False
        self.next_markers = {}
        self.exit_watches = {}
        self.hits = {}
        self.priority_offset = seed % 10
        self.detours = {}
        self.blocked = set()
        self.penetrations = []
        self.impact_records = {}
        self.shot_intents = {}
        self.friendly_fire = []
        self.walking = set()
        self.footstep_nodes = {}
        self.gunshots = [{} for _ in self.units]
        # Private snapshots taken at the instant a CT starts a new defuse.
        self.defuse_sounds = [{} for _ in self.units]
        self.buy_receipts = []
        self.shop_trades = []
        self.shop_primary = set()
        self.angle_watches = {}
        self.next_shot_ms = [0] * len(self.units)
        self.start_yaw = [0.] * len(self.units)
        self.moving_preaim = {}
        # Preserve the last active movement only while using the hands to throw.
        self.move_intent = [None] * len(self.units)
        self.shot_offsets_ms = []
        self.shot_hitgroups = []
        self.shot_health = []
        self.killfeed = []
        self.dropped_kits = Counter()
        self.ground_weapons = {}
        self.weapon_events = []
        self.next_weapon_id = 1
        self.won_at = None
        for u in self.units:
            u.update(he=False,fire=False,defuse_kit=False,throwing=None,hands_after_throw=0,gun_after_throw=0)
            u.update(accounts[u["side"]]["players"][u["id"]%5])
            u.update(hp=100, yaw=270 if u["side"] == 0 else 90, blind_until=0, reload_at=0,
                     speed=0.0, steadiness=100, flash_fade_until=0)
            issue_ammo(u)
        self.init_ground()

    def header(self):
        return dict(super().header(), rules="league", rules_version=21, rules_revision=RULES_REVISION, prices=PRICES,side_prices=dict(T=SIDE_PRICES[0],CT=SIDE_PRICES[1]),
                    fire_contact=True, damage_taken=True,
                    pickup=dict(reach=STEP,auto_empty_primary=True,action="pickup",draw_ticks=weapon_loot.DRAW_TICKS),
                    weapon_timing=dict(build=2000955,deploy_ms=weapon_loot.DEPLOY_MS.copy(),
                                       grenade_speed_ups=GRENADE_SPEED,
                                       reload_ms=weapon_loot.RELOAD_MS.copy(),reserve_as_clips=True),
                    magazines={k:dict(T=w.magazines[0],CT=w.magazines[1]) for k,w in WEAPONS.items()},
                    reserve_ammo={k:dict(T=w.reserve_clips[0]*w.magazines[0],CT=w.reserve_clips[1]*w.magazines[1])
                                  for k,w in WEAPONS.items()},mid_doors=MID_DOORS,
                    shop=dict(grenade_limits=GRENADE_LIMITS.copy(), total_grenades=TOTAL_GRENADES,
                              ordered_items=True, transferable=sorted(TRANSFERABLE),
                              slots={k:w.slot for k,w in WEAPONS.items()}),
                    aim_turn_deg_per_tick=TURN_SPEED, horizontal_fov_deg=2*HALF_FOV,
                    fire_cycle_ms={k:w.cycle_ms for k,w in WEAPONS.items()},
                    timing=dict(buy_ticks=BUY_TICKS, round_ticks=ROUND_TICKS, post_round_ticks=POST_ROUND_TICKS, fuse_ticks=FUSE_TICKS, plant_ticks=PLANT_TICKS,
                                defuse_ticks=DEFUSE_TICKS, kit_defuse_ticks=KIT_DEFUSE_TICKS),
                    hearing=dict(defuse_radius=DEFUSE_RADIUS,defuse_sound_ticks=DEFUSE_SOUND_TICKS,
                                 sound_build=2000955, gunshot_sectors=GUN_SECTORS,
                                 gunshot_near=GUN_BLEND_START, gunshot_main_end=GUN_MAIN_END.copy(),
                                 gunshot_radius={name: end if name=="USP-S" else GUN_BROADCAST
                                                 for name,end in GUN_MAIN_END.items()},
                                 smoke_hit_cap_pct=100*SMOKE_SOUND_HIT_CAP,
                                 smoke_hit_floor_pct=100*SMOKE_SOUND_HIT_FLOOR,
                                 smoke_hit_range_cs=SMOKE_SOUND_RANGE,
                                 smoke_spread="sound_spray_v2", smoke_hit_pct="legacy_distance_hint"),
                    movement=dict(lateral=dict(units="CS2",directions=16,sample_spacing=lateral.SPACING,
                                               max_from_anchor=lateral.SPACING*lateral.SAMPLES),run_speed_ups=dict(RUN_SPEED), physics_ms=STEP_MS, replay_sample_ms=STEP_MS, walk_speed_ratio=WALK_SPEED,step_radius=FOOTSTEP_RADIUS,
                                  knife_speed_ups=KNIFE_SPEED,bullet_tagging=True,
                                  contact_response="sweep_slide",body_width=WIDTH,body_height=HEIGHT,objective_reach=STEP,
                                  jump_routes=[list(route) for route in JUMP_ROUTES],
                                  sampled_edges=NAV["sampled_edges"]),
                    penetration={k:dict(max_bodies=w.max_bodies,retained_damage=w.retained_damage)
                                 for k,w in WEAPONS.items()},
                    friendly_damage=dict(bullet=FRIENDLY_BULLET_SCALE,he=FRIENDLY_HE_SCALE,fire=FRIENDLY_FIRE_SCALE),
                    utility=dict(travel_ticks=AREA_TICKS,reach=AREA_RANGE,he_radius=HE_RADIUS,
                                 windup_ticks=THROW_WINDUP,redraw_ticks=THROW_REDRAW,gun_after_release_ticks=THROW_TO_GUN,
                                 smoke_extinguish_radius=SMOKE_EXTINGUISH_RADIUS,
                                 reach_by_kind=REACH_BY_KIND.copy(),
                                 travel_by_kind={**TRAVEL_TICKS,"flash":FLASH_TICKS},
                                 lineups=lineup_table(recommended=True),throw_policy="recorded_or_clear_arc",
                                 fire_radius=FIRE_RADIUS,fire_ticks=FIRE_TICKS,ct_fire_ticks=CT_FIRE_TICKS,
                                 fire_cell_reach=CELL_REACH,
                                 fire_first_ticks=FIRE_FIRST,fire_full_ticks=FIRE_FULL,fire_max_hp=FIRE_PEAK,
                                 smoke_ticks=SMOKE_TICKS,smoke_radius=SMOKE_RADIUS,smoke_spots=SMOKE_SPOTS.copy(),
                                 smoke_profile=SMOKE_PROFILE, smoke_center_z=cover.SMOKE_CENTER_Z,
                                 smoke_half_height=cover.SMOKE_HALF_HEIGHT,
                                 flash_full_ticks=ticks(FLASH_FULL_SECONDS),
                                 flash_effect_ticks=ticks(FLASH_EFFECT_SECONDS)),
                    weapons={k:w.names for k,w in WEAPONS.items()})

    def valid_action(self, op, args):
        if op == "pickup":
            return len(args)==1 and type(args[0]) is int and args[0]>0
        if op in ("move","walk") and args and isinstance(args[0],str):
            return lateral.valid(args)
        if op in ("give", "buy_for"):
            return len(args) == 2 and type(args[0]) is int and isinstance(args[1], str)
        if op == "buy":
            return all(isinstance(v,str) for v in args)
        if op in ("strafe","walk") and len(args)==2:
            return all(type(node) is int and 0 <= node < len(XY) for node in args)
        if op == "smoke" and len(args)==2:
            return type(args[0]) is int and 0 <= args[0] < len(XY) and args[1]=="exact"
        if op in ("flash", "strafe", "walk", "hold", "watch_exit","he","fire") or (op=="smoke" and args):
            return len(args) == 1 and type(args[0]) is int and 0 <= args[0] < len(XY)
        if op == "look":
            return len(args) == 1 and type(args[0]) is int and 0 <= args[0] < 360
        if op in ("reload", "switch", "knife", "drop_c4"):
            return not args
        return super().valid_action(op,args)

    def point_heading(self,u,point):
        x,y,_=self.coordinate(u)
        return math.degrees(math.atan2(point[1]-y,point[0]-x))%360 if (point[0],point[1])!=(x,y) else u["yaw"]

    def angle_to(self, u, node):
        return abs(delta_angle(self.point_heading(u,XYZ[node]), u["yaw"]))

    def cloud_field(self, tick=None):
        if not self.smoke:
            return ()
        if tick is None:
            tick = self.turn + int(self.at_boundary)
        return smoke_field(tick, tuple((n, (end, *self.smoke_overlaps.get(n, ())))
                                       for n, end in self.smoke.items()))

    def optical_smoke(self):
        return tuple(cloud for _, cloud in self.cloud_field())

    def visible(self, a, b):
        return static_visible(a,b) and (not self.smoke or not cover.obscured(
            cover.eye(XYZ[a]), cover.eye(XYZ[b]), self.optical_smoke()))

    def node_in_view(self, u, node):
        return u["blind_until"] <= self.turn and in_view(self.coordinate(u), u["yaw"], XYZ[node])

    def terrain_clear(self, u, node):
        origin = self.coordinate(u)
        if tuple(origin) == tuple(XYZ[u["pos"]]):
            return static_visible(u["pos"], node)
        return bool(cover.silhouette(tuple(origin), tuple(XYZ[node])))

    def clear_node(self, u, node, *, exclude=None):
        if not self.terrain_clear(u, node):
            return False
        origin = self.coordinate(u)
        return not self.smoke or not cover.obscured(cover.eye(origin), cover.eye(XYZ[node]),
                                                   (c for n,c in self.cloud_field() if n != exclude))

    def perceives(self, u, node):
        return self.node_in_view(u, node) and self.clear_node(u, node)

    def player_points(self,u,v,*,ignore_smoke=False):
        clouds = () if ignore_smoke else self.optical_smoke()
        return cover.exposed(tuple(self.coordinate(u)),tuple(self.coordinate(v)),clouds)

    def sees_player(self,u,v):
        if u["blind_until"] > self.turn:
            return False
        return (in_view(self.coordinate(u), u["yaw"], self.coordinate(v))
                and bool(self.player_points(u,v)))

    def state(self, side):
        state = super().state(side)
        state.update(phase="buy" if self.turn < BUY_TICKS else "live", loss_streak=self.losses[side])
        state["post_round"] = self.post_round()
        if self.winner is not None:
            state.update(site=None, fuse=None)
        for contact in state["allies"] + state["enemies"]:
            contact["pos"] = list(self.coordinate(self.units[contact["id"]])[:2])
        for enemy in state["enemies"]:
            enemy["node"] = self.units[enemy["id"]]["pos"]
            enemy["has_c4"] = self.winner is None and enemy["id"] == self.c4_carrier
        state["dropped_c4"] = None
        for u in state["allies"]:
            actor = self.units[u["id"]]
            u.update(self.damage_feedback(actor))
            u["ground_weapons"] = weapon_loot.seen(self,actor)
            u.update(throw_status(actor))
            u["use_site"] = self.site_for_unit(actor)
            u["smoke_cues"] = self.smoke_cues(self.units[u["id"]])
            u["zones"] = self.visible_zones(self.units[u["id"]])
            u["footsteps"] = self.heard_steps(self.units[u["id"]], state["seen"][u["id"]])
            u["gunshots"] = self.heard_gunshots(actor)
            u["defuse_sounds"] = self.heard_defuses(self.units[u["id"]])
            u["has_c4"] = self.winner is None and u["id"] == self.c4_carrier
            if self.knows_dropped_c4(self.units[u["id"]]):
                state["dropped_c4"] = self.dropped_c4
            u["cues"] = []
            for flash in self.flashes:
                node = flash["path"][self.turn-flash["start"]]
                actor = self.units[u["id"]]
                if u["hp"] and self.flash_visible(actor, flash):
                    u["cues"].append({"id":flash["id"], "node":node})
        return state

    def knows_dropped_c4(self, unit):
        return self.winner is None and self.dropped_c4 is not None and (
            unit["side"] == 0 or (unit["hp"] > 0 and self.perceives(unit,self.dropped_c4)))

    def resolve_area_items(self):
        self.in_fire.clear()
        if not self.airborne and not self.fires:
            return
        tick=self.turn+1
        landed=[p for p in self.airborne if tick >= p["lands"]]
        self.airborne=[p for p in self.airborne if tick < p["lands"]]
        self.fires={n:f for n,f in self.fires.items() if f[1]>tick}
        for n in tuple(self.burn_fields):
            if n not in self.fires:
                del self.burn_fields[n]
        for n in tuple(self.fire_contacts):
            if n not in self.fires:
                del self.fire_contacts[n]
        damage=defaultdict(Counter)
        # Place every cloud first, including simultaneous throws from opposite sides.
        for p in landed:
            n=p["node"]
            if p["kind"]=="smoke":
                if n in self.smoke and tick < self.smoke[n] < tick+SMOKE_TICKS:
                    older = self.smoke_overlaps.get(n, ())
                    self.smoke_overlaps[n] = tuple(t for t in (*older, self.smoke[n]) if t > tick)
                self.smoke[n]=tick+SMOKE_TICKS
        for p in landed:
            kind,owner,n=p["kind"],p["owner"],p["node"]
            event=dict(kind=kind,owner=owner,pos=list(p["impact"][:2]) if "impact" in p else XY[n],node=n)
            if p.get("lineup"):
                event.update(lineup=p["lineup"], travel_ticks=p["lands"]-p["start"])
            if "requested_node" in p:
                event["requested_node"]=p["requested_node"]
            self.area_events.append(event)
            self.events.append(f"{owner} 号的{AREA_NAMES[kind]}落地")
            if kind=="fire":
                duration = CT_FIRE_TICKS if self.units[owner]["side"] else FIRE_TICKS
                self.fires[n]=(owner,tick+duration)
                if p.get("lineup"):
                    self.burn_fields[n]=BurnField(p["lineup"],self.units[owner]["side"],tick)
                else:
                    self.burn_fields.pop(n,None)
                self.fire_contacts.pop(n,None)
            elif kind=="he":
                affected={}
                for u in self.units:
                    if not u["hp"]:
                        continue
                    x,y,z=self.coordinate(u)
                    centre=(x,y,z+BODY_CENTRE)
                    impact=p.get("impact",tuple(XYZ[n]))
                    if "impact" in p:
                        affected_here = math.dist(impact,centre)<=HE_RADIUS and cover.clear(impact,centre)
                    else:
                        affected_here = self.affected_at(n,u,HE_RADIUS)
                    if affected_here:
                        raw=he_damage(math.dist(impact,centre))
                        amount=self.scaled_damage(owner,u,raw,FRIENDLY_HE_SCALE)
                        if amount <= 0:
                            continue  # the measured curve reaches 0 at the edge
                        damage[u["id"]][owner,"he"]+=amount
                        affected[u["id"]]=amount
                event["affected"]=affected
        for n in list(self.fires):
            if n in self.burn_fields:
                cloud=self.burn_fields[n].advance(tick,self.smoke)
            else:
                cloud=next((c for c,until in self.smoke.items()
                            if until>tick and smoke_touches_fire(c,n)),None)
            if cloud is not None:
                del self.fires[n]
                self.burn_fields.pop(n,None)
                self.fire_contacts.pop(n,None)
                self.area_events.append(dict(kind="extinguish",pos=XY[n],node=n,smoke_node=cloud))
                self.events.append("烟雾熄灭火区")
        pulses={}
        for n,(owner,until) in self.fires.items():
            lifetime = CT_FIRE_TICKS if self.units[owner]["side"] else FIRE_TICKS
            pulses[n] = fire_pulse(tick + lifetime - until)
        for u in self.units:
            if not u["hp"] or not self.fires:
                continue
            touched=[n for n in self.fires if (self.burn_fields[n].touches(tuple(self.coordinate(u)))
                     if n in self.burn_fields else self.affected_at(n,u,FIRE_RADIUS))]
            if touched:
                self.in_fire.add(u["id"])
                for n in touched:
                    self.fire_contacts.setdefault(n,set()).add(u["id"])
                # A fresh edge cannot cancel an older patch. Only one pulse
                # per player, nearest source breaks ties as before.
                source=min(touched,key=lambda n:(-pulses[n],math.dist(XYZ[n],self.coordinate(u)),n))
                owner=self.fires[source][0]
                uid=u["id"]
                raw=self.scaled_damage(owner,u,pulses[source],FRIENDLY_FIRE_SCALE)
                hp,self.fire_remainder[uid]=divmod(self.fire_remainder[uid]+raw,FIRE_HP_SCALE)
                if hp:
                    damage[uid][owner,"fire"]+=hp
        for uid,sources in damage.items():
            victim=self.units[uid]
            before=victim["hp"]
            self.apply_combat_damage(victim,sources)
            self.area_damage.append(dict(seat=uid,hp=before-victim["hp"],node=victim["pos"]))
            if not victim["hp"]:
                self.events.append(f"{uid} 号出局")

    def inside_smoke(self, node):
        return any(c.contains(XYZ[node]) for _, c in self.cloud_field())

    def exits_smoke(self, start, end):
        # Stepping into a second cloud is not an exit. Nor is clearing in place.
        if not self.smoke:
            return False
        field = self.cloud_field()
        if not any(c.contains(start) for _, c in field) or any(c.contains(end) for _, c in field):
            return False
        following = self.cloud_field(self.turn+1)
        return (any(c.contains(start) for _, c in following)
                and not any(c.contains(end) for _, c in following))

    def damage_feedback(self,u):
        return dict(in_fire=bool(u["hp"] and u["id"] in self.in_fire),
                    damage_taken=dict(self.damage_taken.get(u["id"],{})))

    def visible_zones(self,u):
        if not u["hp"]:
            return []
        zones = []
        blind = u["blind_until"] > self.turn
        if self.burn_fields and not blind:
            eye = cover.eye(self.coordinate(u))
            clouds = self.optical_smoke()
        for n, (_, until) in self.fires.items():
            if until <= self.turn:
                continue
            known = u["id"] in self.fire_contacts.get(n,()) or self.perceives(u,n)
            field = self.burn_fields.get(n)
            if field is None:
                if known:
                    zones.append(dict(kind="fire", node=n, until=until))
                continue
            # Contact remembers the source, not the changing shape behind cover.
            cells = [] if blind else _seen_cells(field.cells, eye, u["yaw"], clouds)
            if known:
                zones.append(dict(kind="fire", node=n, until=until, cells=cells))
            elif cells:
                # A visible fringe must not disclose the hidden landing point.
                zones.append(dict(kind="fire", node=_cue_node(tuple(cells[0])), until=until,
                                  cells=cells, node_is_estimate=True))
        if blind:
            return zones
        for p in self.airborne:
            if self.perceives(u,p["node"]):
                zones.append(dict(kind="incoming_"+p["kind"],node=p["node"],until=p["lands"]))
        for n,cloud in self.cloud_field():
            if self.node_in_view(u,n) and self.clear_node(u,n,exclude=n):
                zones.append(dict(kind="smoke",node=n,until=self.smoke[n],
                                  eye_radius=cloud.eye_radius(XYZ[n][2])))
        return zones

    def smoke_cues(self, observer):
        if (not self.edge_markers or not observer["hp"] or
                any(c.contains(self.coordinate(observer)) for _,c in self.cloud_field())):
            return []
        return sorted({node for uid,node in self.edge_markers.items()
                       if self.units[uid]["side"] != observer["side"] and self.perceives(observer,node)})

    def reactive_targets(self):
        for uid,node in self.exit_watches.items():
            actor = self.units[uid]
            if not actor["hp"] or not self.perceives(actor,node):
                continue
            for target_id,exit_node in self.edge_markers.items():
                target = self.units[target_id]
                if (exit_node==node and target["hp"] and target["side"]!=actor["side"]
                        and (target["pos"]==node or isinstance(self.rails[target_id],lateral.Offset)) and self.sees_player(actor,target)):
                    yield uid, target_id, None, "预瞄烟口"
                    break
        yield from self.angle_targets()

    def after_movement(self, orders):
        self.resolve_area_items()
        # Movement is committed at the decision boundary. A new contact here
        # gets one reaction at the boundary, never a retroactive 200 ms burst.
        self.at_boundary = True
        try:
            self.fire_window(self.reactive_targets(), TICK_MS, TICK_MS+1)
        finally:
            self.at_boundary = False
        self.edge_markers = {i:n for i,n in self.next_markers.items() if self.units[i]["hp"]}
        for ct in self.units[5:]:
            if not ct["hp"] and ct["defuse_kit"]:
                self.dropped_kits[ct["pos"]] += 1
                ct["defuse_kit"] = False
        for ct in self.units[5:]:
            if ct["hp"] and not ct["defuse_kit"]:
                for node in self.dropped_kits:
                    if self.dropped_kits[node] and self.body_in_reach(ct,node):
                        self.dropped_kits[node] -= 1
                        ct["defuse_kit"] = True
                        break
        weapon_loot.collect(self, orders)
        if self.site is not None or self.winner is not None:
            return
        if self.c4_carrier is not None:
            carrier = self.units[self.c4_carrier]
            if carrier["hp"] and orders.get(self.c4_carrier, ["wait"])[0] != "drop_c4":
                return
            self.dropped_c4 = carrier["pos"]
            self.last_dropper = self.c4_carrier
            self.reclaim_at = self.turn + 5
            self.events.append(f"{self.c4_carrier} 号掉落 C4")
            self.c4_carrier = None
        for u in self.units[:5]:
            if not u["hp"] or not self.body_in_reach(u,self.dropped_c4):
                continue
            if u["id"] == self.last_dropper and self.turn < self.reclaim_at:
                continue
            self.c4_carrier, self.dropped_c4 = u["id"], None
            self.events.append(f"{u['id']} 号拾取 C4")
            break

    def can_plant(self, unit):
        return unit["id"] == self.c4_carrier

    @staticmethod
    def in_reach(node, target):
        return target is not None and math.dist(XYZ[node],XYZ[target]) <= STEP and static_visible(node,target)

    def site_for_unit(self,u):
        return next((site for site,n in SITES.items() if self.body_in_reach(u,n)),None)

    def affected_at(self,center,u,radius):
        if not (isinstance(self.rails[u["id"]],lateral.Offset) or self.off_guide(u)):
            return in_patch(center,u["pos"],radius)
        feet=self.coordinate(u)
        return math.dist(XYZ[center],feet)<=radius and cover.clear(cover.eye(XYZ[center]),cover.eye(feet))

    def body_in_reach(self,u,node):
        if not (isinstance(self.rails[u["id"]],lateral.Offset) or self.off_guide(u)):
            return self.in_reach(u["pos"],node)
        return node is not None and math.dist(self.coordinate(u),XYZ[node])<=STEP and cover.clear(cover.eye(self.coordinate(u)),cover.eye(XYZ[node]))

    def site_at(self,node):
        return next((site for site,target in SITES.items() if self.in_reach(node,target)),None)

    def plant(self, unit, site):
        super().plant(unit,site)
        unit["cash"] = min(MAX_CASH,unit["cash"]+300)  # cash_player_bomb_planted
        self.c4_carrier = None
        self.events.append(f"{unit['id']} 号在 {site} 点安放 C4")

    def detonate(self):
        for unit in self.units:
            before = unit["hp"]
            if before <= 0:
                continue
            damage = c4_blast.health_loss(self.site, self.coordinate(unit), unit["pos"])
            if damage:
                Game.take_damage(self, unit, damage)  # Objective damage has no shooter.
                self.damage_taken[unit["id"]]["c4"]+=before-unit["hp"]
                if not unit["hp"]:
                    self.record_kill(unit, None, "c4")
                    weapon_loot.on_death(self,unit)
                after = unit["hp"]
                self.c4_damage.append(dict(seat=unit["id"], hp_before=before, hp_after=after,
                                           damage=before-after))
                if not after:
                    self.events.append(f"{unit['id']} 号被 C4 爆炸淘汰")
        super().detonate()

    def c4_frame(self):
        if self.site is not None:
            node = SITES[self.site]
            state = "planted" if self.winner is None else "inactive"
            if self.reason == DEFUSED:
                state = "defused"
            if self.reason == C4_DETONATED:
                state = "detonated"
        elif self.c4_carrier is not None:
            state, node = "carried", self.units[self.c4_carrier]["pos"]
        else:
            state, node = "dropped", self.dropped_c4
        frame = dict(state=state, carrier=self.c4_carrier, node=node, pos=XY[node])
        if self.winner is not None and self.site is None:
            frame.update(state="inactive", carrier=None)
        if state == "detonated" and self.turn == self.won_at:
            frame["damage"] = list(self.c4_damage)
        return frame

    def cue_visible(self, u, node):
        return math.dist(XYZ[u["pos"]],XYZ[node]) <= EFFECT_RADIUS and self.perceives(u,node)

    def flash_visible(self, u, flash):
        age = self.turn-flash["start"]
        if "points" not in flash:
            return self.cue_visible(u, flash["path"][age])
        p = flash["points"][age]
        eye = cover.eye(self.coordinate(u))
        return (u["blind_until"] <= self.turn and math.dist(eye,p) <= EFFECT_RADIUS
                and in_view(eye,u["yaw"],p) and cover.clear(eye,p)
                and (not self.smoke or not cover.obscured(eye,p,self.optical_smoke())))

    def step(self, orders):
        if self.done:
            raise ValueError("Round already settled")
        # All seats read the same completed tick, including after death.
        self.killfeed = []
        self.damage_taken.clear()
        if self.turn >= BUY_TICKS:
            self.shop_trades = []
            self.weapon_events = []
            self.first_new_weapon = self.next_weapon_id
            self.step_end = self.turn+1
            normalized = {s:{uid:(["smoke",self.units[uid]["pos"],"feet"] if a==["smoke"] else a)
                             for uid,a in squad.items()} for s,squad in orders.items()}
            return super().step(normalized)
        self.events = []
        shop_tick(self, orders)
        self.turn += 1
        if self.turn == BUY_TICKS:
            self.events.append("购买结束")
        return self.frame()

    def throw_path(self, kind, source, target):
        if kind == "flash":
            return flash_path(source,target)
        return area_path(source,target,kind=kind,exact=True)

    def airborne_thrower(self, u):
        rail = self.rails[u["id"]]
        return (u["pos"] in AIR_NEXT or
                (isinstance(rail,Rail) and 0 < rail.fraction < 1 and (rail.a,rail.b) in JUMP_STEPS))

    def approaching_throw(self, u, kind, target):
        move = self.move_intent[u["id"]]
        if not move or not 0 <= move[1] < len(XY) or (move[0] == "move" and len(move) != 2):
            return None
        return upcoming_lineup(kind, u["pos"], target, move[1])

    def start_throw(self, u, kind, args):
        if not u[kind] or self.turn < throw_ready_at(u) or self.airborne_thrower(u):
            return
        requested = args[0]
        feet = self.coordinate(u)
        target = requested
        at_feet = kind == "smoke" and args[1:] == ["feet"]
        lineup = None
        if not at_feet and u["speed_ups"] > 0:
            lineup = self.approaching_throw(u, kind, requested)
        if (not lineup and kind == "smoke" and len(args) == 1
                and not find_lineup(kind, u["pos"], requested, feet)):
            target = smoke_landing(requested)
        if not lineup and not throw_solution(kind, u["pos"], target, feet):
            return
        u["throwing"] = dict(kind=kind, requested=requested, target=target, feet=at_feet)
        if lineup is not None:
            u["throwing"]["lineup"] = lineup
        self.set_release(u, self.turn + THROW_WINDUP)
        self.throw_events.append(dict(phase="prepare",kind=kind,owner=u["id"],at=self.turn))

    def set_release(self, u, release):
        u["throwing"]["release"] = release
        u["hands_after_throw"] = release + THROW_REDRAW
        u["gun_after_throw"] = release + (THROW_REDRAW if u.get("knife") else weapon_loot.switch_delay(u))

    def stow_throw(self, u):
        # A voluntary interruption must not grant an instant shot.
        kind = u["throwing"]["kind"]
        self.set_release(u, self.turn)
        self.redraw_after_throw(u)
        u["throwing"] = None
        self.throw_events.append(dict(phase="cancel",kind=kind,owner=u["id"],at=self.turn))

    def redraw_after_throw(self, u):
        # A chained grenade can interrupt the gun draw. A bullet cannot.
        if not u.get("knife"):
            uid = u["id"]
            delay = weapon_loot.DEPLOY_MS[WEAPONS[u["gun"]].names[weapon_side(u)]]
            self.next_shot_ms[uid] = max(self.next_shot_ms[uid], self.turn*TICK_MS + delay)
            u["change_after_throw"] = self.turn + math.ceil(delay/TICK_MS)

    def release_throws(self):
        for u in self.units:
            pending = u["throwing"]
            if pending is None or (u["hp"] and self.turn < pending["release"]):
                continue
            kind, uid = pending["kind"], u["id"]
            target = u["pos"] if pending["feet"] else pending["target"]
            feet = self.coordinate(u)
            name = pending.get("lineup")
            if name and u["hp"]:
                # An early pull is legal only on the chosen approach. Recheck
                # the actual feet after movement, including blocks and turns.
                if self.airborne_thrower(u) or find_lineup(kind,u["pos"],target,feet) != name:
                    if self.approaching_throw(u, kind, target) == name:
                        self.set_release(u, self.turn + 1)
                    else:
                        self.stow_throw(u)
                    continue
            u["throwing"] = None
            solution = None if not u["hp"] or self.airborne_thrower(u) else throw_solution(kind,u["pos"],target,feet)
            if not solution:
                self.throw_events.append(dict(phase="cancel",kind=kind,owner=uid,at=self.turn))
                u["hands_after_throw"] = u["gun_after_throw"] = u["change_after_throw"] = self.turn
                continue
            # Set the clock from the revalidated release position, never the
            # position six ticks ago. A moving throw can change setups.
            lineup, points, track = solution
            travel = len(points)-1
            extra = dict(lineup=lineup, travel_ticks=travel) if lineup else {}
            if kind=="flash":
                path = _flash_nodes(u["pos"],target,points)
                self.flashes.append(dict(id=self.next_flash,owner=uid,start=self.turn,path=path,
                                         points=points,first_seen={},**extra))
                self.next_flash += 1
                u[kind] -= 1
            else:
                path = tuple(list(p[:2]) for p in points)
                flight = dict(kind=kind,owner=uid,node=target,start=self.turn,lands=self.turn+travel,
                              path=path,impact=points[-1],**extra)
                if not pending["feet"] and target != pending["requested"]:
                    flight["requested_node"] = pending["requested"]
                self.airborne.append(flight)
                u[kind] = False
            self.redraw_after_throw(u)
            self.events.append(f"{uid} 号投出{AREA_NAMES.get(kind,'闪光弹')}")
            self.throw_events.append(dict(phase="release",kind=kind,owner=uid,at=self.turn,node=target,
                                          speed_ups=u["speed_ups"],walking=uid in self.walking,
                                          world_track=track,**extra))

    def prepare_actions(self, orders, units):
        self.start_yaw = [u["yaw"] for u in self.units]
        self.aim_nodes = [None]*len(self.units)
        self.moving_preaim.clear()
        self.shot_offsets_ms = []
        self.shot_hitgroups = []
        self.shot_floor = []
        self.shot_points = []
        self.smoke_axes = []
        self.shot_motion = []
        self.shot_health = []
        self.flash_events = []
        self.area_events = []
        self.area_damage = []
        self.throw_events = []
        self.hits = defaultdict(dict)
        self.shot_intents.clear()
        self.penetrations = []
        self.impact_records.clear()
        self.friendly_fire = []
        self.next_markers = {}
        self.exit_watches = {}
        self.walking.clear()
        self.footstep_nodes.clear()
        for reports in self.gunshots:
            reports.clear()
        self.angle_watches.clear()
        for u in units:
            uid, pos = u["id"], u["pos"]
            self.coordinate(u)
            if pos in AIR_NEXT or ((self.rails[uid].a,self.rails[uid].b) in JUMP_STEPS and 0 < self.rails[uid].fraction < 1):
                # Committed traversal, including when a player requests a stop or shot.
                orders[uid] = ["move", AIR_NEXT.get(pos,self.rails[uid].b)]
            else:
                order = orders.get(uid, ["wait"])
                op = order[0]
                if op in REACH_BY_KIND and len(order) > 1:
                    if not u["throwing"] and not u["speed_ups"]:
                        self.move_intent[uid] = None
                    self.start_throw(u, op, list(order[1:]))
                if u["throwing"]:
                    if op in ("shoot", "switch", "knife"):
                        self.stow_throw(u)
                    elif op == "wait" or op in REACH_BY_KIND:
                        # A grenade command occupies the hands, not the feet.
                        # Relative steps already have a fixed endpoint; don't
                        # re-issue them or their distance would grow each tick.
                        order = self.move_intent[uid] or ["wait"]
                        orders[uid] = order
                if order[0] in ("move", "walk", "strafe") and type(order[1]) is int:
                    self.move_intent[uid] = tuple(order)
                else:
                    self.move_intent[uid] = None
            op, *args = orders.get(uid, ["wait"])
            # Only bullets can be scheduled partway through the decision tick.
            change_ready = (not u["reload_at"] and gun_ready_at(u) <= self.turn
                            and u.get("change_after_throw", 0) <= self.turn
                            and u.get("weapon_action_turn", 0) <= self.turn)
            # The knife is a movement stance. Keep gun, ammo and inventory intact.
            # Knife is movement-only. Switching back deploys the actual firearm.
            if op == "knife" or (u.get("knife") and op == "switch"):
                if change_ready:
                    if op == "switch":
                        u.pop("knife")
                        weapon_loot.lock_weapon(self, u)
                    elif not u.get("knife"):
                        u["knife"] = True
                        u["ready"] = self.turn + 1
                orders[uid] = ["wait"]
                op, args = "wait", []
            if u.get("knife") and op in ("shoot", "reload"):
                orders[uid] = ["wait"]
                op, args = "wait", []
            if op in ("use","drop_c4") and self.turn < u["hands_after_throw"]:
                orders[uid] = ["wait"]
                op, args = "wait", []
            heading = u["yaw"]
            relative = op in ("move","walk") and args and isinstance(args[0],str)
            if relative:
                focus = args[2] if len(args) == 3 else self.gaze_nodes[uid]
                self.relative_moves[uid] = lateral.request(
                    self.rails[uid], heading, args[0], args[1], focus, op == "walk")
                # Local destinations have their own continuous coordinates.
                orders[uid] = ["wait"]
            elif op != "wait":
                self.relative_moves.pop(uid, None)
            if uid in self.relative_moves:
                request = self.relative_moves[uid]
                if request.walking:
                    self.walking.add(uid)
                if request.focus is not None:
                    self.aim_nodes[uid] = self.moving_preaim[uid] = request.focus
                    heading = self.point_heading(u, XYZ[request.focus])
            elif op == "look":
                heading = args[0]
            elif op == "hold":
                self.aim_nodes[uid] = args[0]
                heading = self.point_heading(u, XYZ[args[0]])
                if (not u.get("knife") and pos != args[0] and u["speed"] == 0 and gun_ready_at(u) <= self.turn
                        and u["ammo"][u["gun"]] and self.perceives(u,args[0])
                        and self.covers_angle(u, u["yaw"], args[0])):
                    self.angle_watches[uid] = (heading,args[0])
            elif op == "watch_exit" and args[0] in self.smoke_cues(u):
                self.aim_nodes[uid] = args[0]
                heading = self.point_heading(u, XYZ[args[0]])
                if not u.get("knife") and gun_ready_at(u) <= self.turn and u["ammo"][u["gun"]]:
                    self.exit_watches[uid] = args[0]
            elif op in ("strafe","walk") and len(args)==2:
                goal, focus = args
                self.moving_preaim[uid] = focus
                if XY[focus] != XY[pos]:
                    self.aim_nodes[uid] = focus
                    heading = self.point_heading(u, XYZ[focus])
                if op=="walk":
                    self.walking.add(uid)
                orders[uid] = ["move",goal]
            elif op in ("move","walk") and len(args) == 1 and 0 <= args[0] < len(XY):
                next_node = advance(pos,args[0])
                # A single adjacent adjustment after deliberate pre-aim moves
                # the feet first. The automatic heading resumes on the next
                # move; explicit look/hold/focus requests always take priority.
                adjusting = self.gaze_nodes[uid] is not None and args[0] in EDGES[pos]
                if next_node != pos and not adjusting:
                    heading = self.point_heading(u, XYZ[next_node])
                if op == "walk":
                    self.walking.add(uid)
                    orders[uid] = ["move",args[0]]
            elif op == "shoot" and 0 <= args[0] < len(self.units):
                target = self.units[args[0]]
                aim = self.shot_aim(u,target)
                if aim is not None:
                    self.aim_nodes[uid] = aim
                    heading = self.point_heading(u,self.coordinate(target) if self.sees_player(u,target) else XYZ[aim])
                else:
                    orders[uid] = ["wait"]
            elif op == "strafe":
                orders[uid] = ["move", args[0]]
            elif op == "reload" and change_ready:
                gun = u["gun"]
                if u["ammo"][gun] < magazine(gun,weapon_side(u)) and u["reserve"][gun]:
                    weapon_loot.lock_weapon(self, u, reload=True)
            elif op == "switch" and u["primary"] and change_ready:
                u["gun"] = u["secondary"] if u["gun"] == u["primary"] else u["primary"]
                weapon_loot.lock_weapon(self, u)
            if self.aim_nodes[uid] is not None or op in ("look","move","walk","strafe","shoot"):
                self.gaze_nodes[uid] = self.aim_nodes[uid]
            change = delta_angle(heading,u["yaw"])
            u["yaw"] = (u["yaw"]+max(-TURN_SPEED,min(TURN_SPEED,change))) % 360

    def move_destination(self, unit, goal):
        return WALK_GOAL[goal] if 0 <= goal < len(XYZ) else unit["pos"]

    def heard_steps(self, listener, visible_ids):
        if not listener["hp"]:
            return []
        return [dict(id=uid,side=self.units[uid]["side"],node=node,pos=XY[node],hit_pct=0)
                for uid,node in self.footstep_nodes.items()
                if self.units[uid]["hp"] and self.units[uid]["side"] != listener["side"]
                and uid not in visible_ids and math.dist(self.coordinate(self.units[uid]), self.coordinate(listener)) < FOOTSTEP_RADIUS]

    def record_gunshot(self, shooter):
        # Called at the firing sub-tick. Later movement, pickup and death must
        # not relocate, recolor or erase the already emitted report.
        uid = shooter["id"]
        weapon = WEAPONS[shooter["gun"]].names[weapon_side(shooter)]
        for other in self.units:
            if not other["hp"] or other["side"] == shooter["side"]:
                continue
            listener = other["id"]
            reports = self.gunshots[listener]
            if uid not in reports:
                cue = gunshot_cue(weapon, self.coords[uid], self.coords[listener])
                if cue is not None:
                    reports[uid] = cue

    def heard_gunshots(self, listener):
        if not listener["hp"]:
            return []
        # Never serialize the deduplication key or order cues by seat number.
        return [cue.copy() for cue in self.gunshots[listener["id"]].values()]

    def covers_angle(self, actor, heading, node):
        distance = math.dist(self.coordinate(actor)[:2],XY[node])
        width = math.degrees(math.atan2(PLAYER_RADIUS,distance))
        return abs(delta_angle(self.point_heading(actor,XYZ[node]),heading)) <= width

    def angle_targets(self):
        for uid,(heading,aim_node) in list(self.angle_watches.items()):
            actor = self.units[uid]
            if not actor["hp"]:
                continue
            origin = self.coordinate(actor)
            aim_distance = math.dist(origin[:2],XY[aim_node])
            if not aim_distance:
                continue
            slope = (XYZ[aim_node][2]-origin[2])/aim_distance
            targets = (v for v in self.units if v["side"] != actor["side"] and v["hp"]
                       and self.sees_player(actor,v) and abs(delta_angle(self.point_heading(actor,self.coordinate(v)),heading)) <= math.degrees(math.atan2(PLAYER_RADIUS,math.dist(self.coordinate(actor)[:2],self.coordinate(v)[:2])))
                       and abs(self.coordinate(v)[2]-self.coordinate(actor)[2]
                               -slope*math.dist(self.coordinate(actor)[:2],self.coordinate(v)[:2])) <= PLAYER_RADIUS)
            target = min(targets,key=lambda v: math.dist(origin,self.coordinate(v)),default=None)
            if target is not None:
                del self.angle_watches[uid]
                yield uid, target["id"], None, "架枪"

    def pauses_at_smoke(self,unit,destination):
        uid,origin=unit["id"],unit["pos"]
        return (self.smoke and destination != origin and self.edge_markers.get(uid) != destination
                and in_view(self.coordinate(unit),unit["yaw"],XYZ[destination])
                and self.exits_smoke(self.coordinate(unit), XYZ[destination]))

    def move_units(self, units, moves):
        self.ground_step(units,moves)
        for uid,focus in self.moving_preaim.items():
            u=self.units[uid]
            if u["hp"] and (XY[u["pos"]]!=XY[focus] or uid in self.relative_moves):
                start=self.start_yaw[uid]
                delta=delta_angle(self.point_heading(u,XYZ[focus]),start)
                u["yaw"]=(start+max(-TURN_SPEED,min(TURN_SPEED,delta)))%360

    def can_aim_at_sound(self, u, node):
        if not self.node_in_view(u,node):
            return False
        if isinstance(self.rails[u["id"]],lateral.Offset) or self.off_guide(u):
            return cover.clear(cover.eye(self.coordinate(u)),cover.eye(XYZ[node]))
        return static_visible(u["pos"],node)

    def sound_obscured(self, u, point):
        return bool(self.smoke) and cover.obscured(cover.eye(self.coordinate(u)),
                                                  cover.eye(point),self.optical_smoke())

    def smoke_sound_probability(self, u, point):
        """Backward compatible observation only, independent of hidden movement."""
        if self.sound_obscured(u, point):
            return smoke_sound_chance(math.dist(self.coordinate(u), point) * SCALE)
        return None

    def heard_defuses(self, listener):
        if not listener["hp"]:
            return []
        sounds = []
        for uid, (node, until) in self.defuse_sounds[listener["id"]].items():
            chance = 0.
            if self.can_aim_at_sound(listener, node):
                chance = self.smoke_sound_probability(listener, XYZ[node])
                if chance is None:
                    chance = self.chance_at_node(listener, node, 0)
            sounds.append(dict(id=uid, side=1, node=node, pos=XY[node], until=until,
                               hit_pct=round(100*chance)))
        return sounds

    def shot_aim(self, u, v):
        if v is u:
            return None
        if v["hp"] and self.sees_player(u,v):
            return v["pos"]
        sound = self.defuse_sounds[u["id"]].get(v["id"])
        if sound and self.can_aim_at_sound(u,sound[0]):
            return sound[0]
        return None

    def can_target(self, u, v):
        return self.shot_aim(u,v) is not None

    def shot_line(self, u, target, *, sound_node=None):
        """Unscattered centre line for queries. Never draw random numbers."""
        if sound_node is None:
            points = self.player_points(u,target)
            if not points:
                return []
            end = points[0]
        else:
            end = cover.eye(XYZ[sound_node])
        return [body for body,_ in self.bullet_path(u,end)]

    def bullet_path(self, u, end, *, stopped_at=None):
        """Actual 3D ray, sorted by first body entry. Smoke is not solid."""
        start = cover.eye(self.coordinate(u))
        direction = _ray(start,end)
        if direction is None:
            return []
        limit = math.dist(start,end) if stopped_at is not None else math.inf
        entries = []
        for body in self.units:
            if not body["hp"] or body is u or body is stopped_at:
                continue
            intersection = bullet_entry(start,direction,self.coordinate(body))
            if intersection is None:
                continue
            entry,group = intersection
            if entry >= limit:
                continue
            point = tuple(a+d*(entry+1e-6) for a,d in zip(start,direction))
            if cover.clear(start,point):
                entries.append((entry,body["id"],group))
        return [(self.units[i],group) for _,i,group in sorted(entries)]

    def resolve_fire(self, orders, units):
        self.firing_orders=orders

    def fire_window(self, targets, begin, end):
        base = self.turn * TICK_MS
        pending = []
        for uid, target, steadiness, watch in targets:
            actor = self.units[uid]
            if actor.get("knife"):
                continue
            opponent = self.units[target]
            node = self.shot_aim(actor,opponent)
            if node is None:
                continue
            # A post-movement watch can only use the angle held at this boundary.
            target_point=self.coordinate(opponent) if self.sees_player(actor,opponent) else XYZ[node]
            dx,dy = (b-a for a,b in zip(self.coordinate(actor)[:2],target_point[:2]))
            heading=self.point_heading(actor,target_point)
            gap=abs(delta_angle(heading,self.start_yaw[uid]))
            half_width = math.degrees(math.atan2(PLAYER_RADIUS,math.hypot(dx,dy)))
            if begin==TICK_MS and abs(delta_angle(heading,actor["yaw"]))>half_width:
                continue
            align = math.ceil(max(0.,gap-half_width)*TICK_MS/TURN_SPEED) if dx or dy else 0
            at = max(begin, self.next_shot_ms[uid]-base, align)
            clock_gun=actor["gun"]
            if (hasattr(self,"aim_clock") and actor["side"]!=opponent["side"]
                    and self.sees_player(actor,opponent)
                    and (clock_gun!="awp" or (clock_gun:=self.posted_trigger(actor,opponent)))):
                state=self.aim_clock.request(self.view_samples,uid,target,actor["blind_until"]*TICK_MS,clock_gun)
                if state is None:
                    continue
                at=max(at,state.deadline-base)
            if gun_ready_at(actor) <= self.turn and at < end:
                # A boundary reaction uses the angle already held after movement.
                preaim_gap = abs(delta_angle(heading,actor["yaw"])) if begin == TICK_MS else gap
                exposure = (25*len(self.player_points(actor,opponent))
                            if node == opponent["pos"] and self.sees_player(actor,opponent) else 0)
                # Round only numerical noise in geometrically equal bearings.
                aim_error = round(preaim_gap, 6) if dx or dy else 0.
                heapq.heappush(pending, (at, aim_error, -exposure, uid, target, steadiness, watch))
        while pending:
            priority = pending[0][:3]  # Earliest ms, closest preaim, most exposed target.
            tied = []
            while pending and pending[0][:3] == priority:
                tied.append(heapq.heappop(pending))
            # Canonical heap order makes a true tie reproducible with the round seed.
            if len(tied) > 1:
                self.fire_order_rng.shuffle(tied)
            for offset, _, neg_exposure, uid, target, steadiness, watch in tied:
                actor, opponent = self.units[uid], self.units[target]
                if not actor["hp"] or not opponent["hp"]:
                    continue
                self.shot_clock = base+offset
                self.sample_motion(offset)
                damage = {}
                if not self.fire_bullet(actor, opponent, damage, steadiness=steadiness):
                    continue
                self.shot_offsets_ms.append(offset)
                self.shot_motion.append([actor["speed_ups"],actor["steadiness"]])
                if watch:
                    self.events.append(f"{uid} 号{watch}开火")
                self.resolve_damage(damage)
                self.shot_health.extend([offset, victim, uid, self.units[victim]["hp"]]
                                        for victim in damage)
                following = offset + WEAPONS[actor["gun"]].cycle_ms[weapon_side(actor)]
                self.next_shot_ms[uid] = base + following
                # Public ready is the first decision window containing a legal shot.
                actor["ready"] = self.next_shot_ms[uid] // TICK_MS
                if following < end:
                    # Subsequent bullets in this window already track the same static target.
                    heapq.heappush(pending, (following, 0., neg_exposure, uid, target, steadiness, ""))

    def shot_locations(self, u, first, *, ignore_smoke=False):
        return HIT_LOCATIONS[u["gun"]]

    def visual_profile(self, u, v):
        """Keep the fitted head share. Allocate body hits to exposed body points."""
        points = cover.damage_points(tuple(self.coordinate(u)), tuple(self.coordinate(v)),
                                     self.optical_smoke())
        weights = self.shot_locations(u, v)
        if not points:
            return points, {}, 0.
        if len(points) == len(weights):
            return points, weights, 1.
        allowed = {g:w for g,w in weights.items() if g in points}
        if 1 not in allowed:
            return points, allowed, 1.
        if len(allowed) == 1:
            # A shot that would hit the body must now miss, never turn into
            # a guaranteed headshot. Expose this same reduction to hit_pct.
            return points, weights, weights[1] / sum(weights.values())
        # Exposure already affects the aim fit. A rare arm hit in an open
        # duel does not imply a near-zero hit chance on a visible shoulder.
        body = sum(w for g,w in weights.items() if g != 1)
        visible_body = sum(w for g,w in allowed.items() if g != 1)
        allowed[1] *= visible_body / body
        return points, allowed, 1.

    def visual_aim(self, u, v, points, weights):
        """Split the existing head roll, never retry a shot or skip a blocker."""
        if 1 in points and 1 in weights:
            feet = tuple(self.coordinate(v))
            source = cover.eye(self.coordinate(u))
            eye = points[1]
            if eye[2] > source[2]:
                entry = bullet_entry(source, _ray(source, eye), feet)
                if entry is not None and entry[1] != 1:
                    # An uphill eye ray can enter the wider torso before the
                    # head. Sample the exposed head vertically, keeping the
                    # original low ray. One weighted draw still selects the
                    # point for the entire bullet, including penetrations.
                    rays = cover.uphill_points(source, feet, self.optical_smoke())
                    if rays:
                        choices, mass = [], []
                        for group, weight in weights.items():
                            options = (eye, *rays) if group == 1 else (points.get(group),)
                            for point in options:
                                choices.append((group, point))
                                mass.append(weight / len(options))
                        return self.rng.choices(choices, weights=mass)[0]
        group = self.rng.choices(tuple(weights), weights=tuple(weights.values()))[0]
        return group, points.get(group)

    def fire_bullet(self, u, v, damage, *, steadiness=None):
        gun,uid=u["gun"],u["id"]
        if not u["ammo"][gun]:
            return
        weapon=WEAPONS[gun]
        sound_node = None
        if not (v["hp"] and self.sees_player(u,v)):
            sound_node = self.shot_aim(u,v)
            if sound_node is None:
                return
        axis = None
        stopped_at = None
        visual_ray = sound_node is None and self.uses_visual_ray(u,v,steadiness)
        if visual_ray:
            point = aim_ray.fire(self,u,v)
        elif sound_node is None:
            point = self.player_points(u,v)[0]
            # Roll the fit and then the location, in the same order as in
            # open duels. An occluded body roll can still hit a player in front.
            hit = self.rng.random() < self._body_chance(u, v, steadiness)
            if hit:
                points, weights, _ = self.visual_profile(u, v)
                # Sample once on the intended player, then trace this same ray
                # through any intervening players and on to the back wall.
                group, point = self.visual_aim(u, v, points, weights)
                if point is None:
                    point = cover.aim_point(tuple(self.coordinate(u)),tuple(self.coordinate(v)),group)
                    stopped_at = v
        else:
            tap = XYZ[sound_node]
            if not self.sound_obscured(u,tap):
                point = cover.eye(tap)
            else:
                start = cover.eye(self.coordinate(u))
                until = self.defuse_sounds[uid][v["id"]][1]
                key = (uid,v["id"],sound_node,until)
                if key not in self.sound_sprays:
                    self.sound_sprays[key] = SoundSpray(f"cs2sim-sound:{self.sound_seed}:{key}",start,tap)
                side = weapon_side(u)
                index = self.recovery_state(u)[0] if hasattr(self,"recovery_state") else None
                axis,point = smoke_shot_point(self.sound_sprays[key],start,gun,side,
                    max(self.turn*TICK_MS,self.shot_clock),weapon.cycle_ms[side],index)
        if visual_ray:
            line = aim_ray.path(self,u,point)[:weapon.max_bodies]
        else:
            line = self.bullet_path(u,point,stopped_at=stopped_at)[:weapon.max_bodies]
        first = line[0][0] if line else None
        if visual_ray:
            hit = bool(line)
        elif sound_node is None:
            hit = hit and bool(line)
        elif first and axis is None:
            # A cleared tap may be empty with another pawn farther down the
            # ray. Do not dispatch the legacy sound estimate for that pawn.
            chance = self.body_chance(u, first, steadiness)
            hit = self.rng.random() < chance
        else:
            hit = bool(line)
        u["ammo"][gun]-=1
        floor = self.coords[first["id"]] if first else self.coords[v["id"]]
        if not first and sound_node is not None:
            floor = XYZ[sound_node]
        self.shot_floor.append(floor[2])
        self.shot_points.append(point)
        self.smoke_axes.append(axis)
        self.shots.append([uid,first["id"] if first else v["id"],self.coords[uid][:2],floor[:2],hit])
        self.record_gunshot(u)
        self.shot_hitgroups.append(None)
        if not hit:
            return True
        impacts=[]
        for depth,(body,group) in enumerate(line):
            if depth == 0:
                self.shot_hitgroups[-1]=group
            victim=body["id"]
            distance=math.dist(self.coords[uid],self.coords[victim])*SCALE
            health,armor_loss=bullet_damage(gun,weapon_side(u),group,distance,body["armor"],body.get("helmet",False))
            scale=weapon.retained_damage**depth
            if uid != victim and self.units[victim]["side"] == u["side"]:
                scale*=FRIENDLY_BULLET_SCALE
            amount=round(health*scale)
            body["armor"]=max(0,body["armor"]-round(armor_loss*scale))
            self.shot_intents[uid,victim]=v["id"]
            self.hits[victim][uid,gun]=amount
            damage[victim]=damage.get(victim,0)+amount
            if len(line)>1:
                impact=dict(target=victim,pos=XY[body["pos"]],hp=0,kill=False,hitgroup=group)
                self.impact_records[uid,victim]=impact
                impacts.append(impact)
        if impacts:
            self.penetrations.append(dict(shooter=uid,aimed_at=v["id"],gun=gun,hits=impacts))
        return True

    def uses_visual_ray(self,u,v,steadiness):
        # The calibrated match wrapper opts in for both Standard and Pro.
        return False

    def hit_chance(self, u, v, *, steadiness=None):
        if not self.sees_player(u,v):
            return 0.
        if self.uses_visual_ray(u,v,steadiness):
            return aim_ray.estimate(self,u,v)
        return self.body_chance(u,v,steadiness)

    def body_chance(self,u,v,steadiness,*,ignore_smoke=False):
        if ignore_smoke:
            chance = self.smoke_sound_probability(u, self.coordinate(v))
            if chance is not None:
                return chance
            share = 1.
        else:
            share = self.visual_profile(u,v)[2]
        if not share:
            return 0.
        return share * self._body_chance(u, v, steadiness, ignore_smoke=ignore_smoke)

    def _body_chance(self,u,v,steadiness,*,ignore_smoke=False):
        exposure = 25*len(self.player_points(u,v,ignore_smoke=ignore_smoke))
        distance = distance2(self.coordinate(u),self.coordinate(v))
        return self.chance_at_node(u,v["pos"],v["speed"],steadiness,exposure=exposure,distance=distance)

    def chance_at_node(self, u, node, speed, steadiness=None, *, exposure=None, distance=None):
        if u["pos"] in AIR_NEXT:
            return 0.
        weapon = WEAPONS[u["gun"]]
        exposed = exposure_percent(u["pos"],node) if exposure is None else exposure
        if not exposed:
            return 0.0
        distance = distance2(XY[u["pos"]],XY[node]) if distance is None else distance
        chance = weapon.accuracy[0 if distance <= 65**2 else 1 if distance <= 170**2 else 2]
        stability = u["steadiness"] if steadiness is None else steadiness
        chance *= stability / 100
        chance *= (0.55+0.45*exposed/100)*(1-0.18*speed)
        if u["flash_fade_until"] > self.turn:
            chance *= max(0., (self.turn-u["blind_until"]) / (u["flash_fade_until"]-u["blind_until"]))
        return chance

    def armored_damage(self, unit, amount, he=0, bullet=0, fire=0):
        # Ballistics already handled bullet armor. Flames bypass it entirely.
        absorbed = min(unit["armor"], (amount-he-bullet-fire)//4 + round(he*HE_ARMOR_SHARE))
        unit["armor"] -= absorbed
        alive = unit["hp"] > 0
        super().take_damage(unit,amount-absorbed)
        if alive and not unit["hp"]:
            weapon_loot.on_death(self, unit)

    def take_damage(self, unit, amount):
        sources = self.hits.pop(unit["id"],None)
        if sources:
            self.apply_combat_damage(unit,sources)
        else:
            self.armored_damage(unit,amount)

    def scaled_damage(self, owner, victim, raw, scale):
        if owner != victim["id"] and self.units[owner]["side"] == victim["side"]:
            return round(raw*scale)
        return raw

    def record_kill(self, victim, killer, kind):
        gun = kind in WEAPONS
        name = WEAPONS[kind].names[weapon_side(killer, kind)] if gun else kind.upper()
        # Bullets resolve individually, including all bodies hit by one shot.
        impact = self.impact_records.get((killer["id"],victim["id"])) if gun and killer else None
        group = impact["hitgroup"] if impact else (self.shot_hitgroups[-1] if self.shot_hitgroups else None)
        headshot = gun and group == 1
        self.killfeed.append(dict(killer=None if killer is None else killer["id"],
                                  victim=victim["id"], weapon=kind, name=name, headshot=headshot,
                                  teamkill=killer is not None and killer is not victim
                                  and killer["side"] == victim["side"]))

    def apply_combat_damage(self, victim, sources):
        total = sum(sources.values())
        before = victim["hp"]
        self.armored_damage(victim,total,sum(v for (_,kind),v in sources.items() if kind=="he"),
                            sum(v for (_,kind),v in sources.items() if kind in WEAPONS),
                            sum(v for (_,kind),v in sources.items() if kind=="fire"))
        lost = before-victim["hp"]
        if lost and victim["hp"]:
            for (_,weapon),amount in sources.items():
                if amount>0 and weapon in WEAPONS:
                    self.bullet_hit(victim,weapon,max(self.turn*TICK_MS,self.shot_clock))
        credit = max(sources,key=lambda key:(sources[key],-key[0]))
        if not victim["hp"]:
            uid,kind = credit
            killer = self.units[uid]
            if before > 0:
                self.record_kill(victim, killer, kind)
            if killer["side"] != victim["side"]:
                reward = WEAPONS[kind].reward if kind in WEAPONS else 300
                killer["cash"] = min(MAX_CASH,killer["cash"]+reward)
            elif uid != victim["id"]:
                killer["cash"] = max(0,killer["cash"]-300)
        if not total:
            return
        # Allocate actual HP after shared armor and overkill, preserving the sum.
        shares = {k:lost*v//total for k,v in sources.items()}
        ordered = sorted(sources,key=lambda k:(-(lost*sources[k]%total),k))
        for k in ordered[:lost-sum(shares.values())]:
            shares[k] += 1
        for (uid,kind),hp in shares.items():
            if hp:
                self.damage_taken[victim["id"]]["bullet" if kind in WEAPONS else kind]+=hp
            if kind in WEAPONS and (uid,victim["id"]) in self.impact_records:
                impact=self.impact_records.pop((uid,victim["id"]))
                impact.update(hp=hp,kill=not victim["hp"] and credit==(uid,kind))
            if uid == victim["id"] or self.units[uid]["side"] != victim["side"]:
                continue
            teamkill = not victim["hp"] and credit == (uid,kind)
            if hp or teamkill:
                event=dict(shooter=uid,target=victim["id"],kind=kind,hp=hp,teamkill=teamkill)
                if kind in WEAPONS:
                    event["aimed_at"] = self.shot_intents[uid,victim["id"]]
                self.friendly_fire.append(event)
                label = "误杀" if teamkill else "友伤"
                self.events.append(f"{label} · {uid} 号 → {victim['id']} 号，−{hp} HP")

    def end_tick(self):
        for n in tuple(self.smoke_overlaps):
            if n not in self.smoke or self.smoke_overlaps[n][-1] <= self.turn:
                del self.smoke_overlaps[n]
        self.release_throws()
        if self.site:
            for key in list(self.sound_sprays):
                if key[3] <= self.turn:
                    del self.sound_sprays[key]
            for sounds in self.defuse_sounds:
                for uid in [uid for uid,(_,until) in sounds.items() if until <= self.turn]:
                    del sounds[uid]
            for ct in self.units[5:]:
                if ct["hp"] and ct["progress"] == 1:
                    node = ct["pos"]
                    self.events.append(f'{ct["id"]} 号开始拆包 · {self.site} 点')
                    for attacker in self.units[:5]:
                        if attacker["hp"] and math.dist(self.coordinate(attacker),self.coordinate(ct)) < DEFUSE_RADIUS:
                            self.defuse_sounds[attacker["id"]][ct["id"]] = (node,self.turn+DEFUSE_SOUND_TICKS)
        for u in self.units:
            if u["hp"] and u["reload_at"] == self.turn:
                gun = u["gun"]
                # Reload discards the old magazine. Keep reserve in rounds for
                # script compatibility, including legacy partial reserves.
                count = min(u["reserve"][gun], magazine(gun,weapon_side(u)))
                u["ammo"][gun] = count
                u["reserve"][gun] -= count
                u["reload_at"] = 0
        active = []
        for f in self.flashes:
            age = self.turn-f["start"]
            node = f["path"][age]
            if age < len(f["path"])-1:
                active.append(f)
                continue
            affected = {}
            for u in self.units:
                if not u["hp"]:
                    continue
                # Smoke hides a flying flash but not its burst. Use the
                # actual height of a pop flash, never the nav floor.
                if "points" in f:
                    point = f["points"][-1]
                    eye = cover.eye(self.coordinate(u))
                    distance = math.dist(eye,point)
                    if distance > EFFECT_RADIUS or not cover.clear(eye,point):
                        continue
                    angle = abs(delta_angle(self.point_heading(u,point),u["yaw"]))
                else:
                    distance = math.dist(XYZ[u["pos"]],XYZ[node])
                    if distance > EFFECT_RADIUS or not self.terrain_clear(u,node):
                        continue
                    angle = self.angle_to(u,node)
                effect = flash_seconds(distance,angle)
                if not effect:
                    continue
                full = ticks(max(0., effect - FLASH_FADE_SECONDS))
                fade_until = self.turn + ticks(effect)
                if fade_until > u["flash_fade_until"]:
                    # A stronger flash restarts the fade from its own full-white end.
                    u["blind_until"] = max(u["blind_until"], self.turn+full)
                    u["flash_fade_until"] = fade_until
                affected[u["id"]] = full
            notice = {uid:self.turn-t for uid,t in f["first_seen"].items()}
            burst = dict(owner=f["owner"], node=node, notice=notice, affected=affected,
                         trail=_flash_trail(f))
            if f.get("lineup"):
                burst.update(lineup=f["lineup"], travel_ticks=age)
            self.flash_events.append(burst)
            self.events.append(f'{f["owner"]} 号闪光生效 · {sum(bool(n) for n in affected.values())} 人受影响')
        self.flashes = active
        # Record only cues the next observation will actually deliver, even if
        # another flash blinded this player on the same simulation step.
        for f in active:
            for u in self.units:
                if u["hp"] and self.flash_visible(u,f):
                    f["first_seen"].setdefault(u["id"],self.turn)

        if self.won_at is not None and self.turn >= self.won_at + POST_ROUND_TICKS:
            self.settle_round()

    def post_round(self):
        if self.won_at is None:
            return None
        return dict(winner=self.winner, reason=self.reason, won_at=self.won_at,
                    ticks_left=max(0, self.won_at+POST_ROUND_TICKS-self.turn))

    def finish(self, side, reason):
        if self.winner is not None:
            return
        # The defuser is the CT whose use bar just completed (Game.step resets it after finish).
        self.defuser = next((u for u in self.units if reason == DEFUSED and u["side"] == 1 and u["hp"]
                        and u["progress"] and u["progress"] == u.get("use_ticks")), None)
        # Defuses happen before the tick increment. Other wins happen after it.
        self.won_at = max(self.turn, getattr(self,"step_end",self.turn))
        self.winner, self.reason = side, reason
        self.events.append(reason)
        for sounds in self.defuse_sounds:
            sounds.clear()
        self.timed_out = {u["id"] for u in self.units[:5] if reason==ROUND_TIME_EXPIRED and u["hp"]}

    def settle_round(self):
        if self.done:
            return
        self.done = True
        side, reason = self.winner, self.reason
        # CS2: a win removes two from the loss count (after capping it at five); a loss adds one.
        # Checked against CS2 pro demos: three losses, three wins, then a loss pays 1,400.
        self.losses[side] = max(0, min(self.losses[side], 5)-2)
        self.losses[1-side] += 1
        objective = reason == C4_DETONATED or reason == DEFUSED
        for u in self.units:
            if u["id"] in self.timed_out:
                continue
            u["cash"] = mech.settle(u["cash"], MAX_CASH, u["side"] == side, self.losses[1-side],
                                    objective, bool(self.site and side == 1 and u["side"] == 0),
                                    u is self.defuser)

    def result(self):
        return dict(super().result(), accounts=[
            dict(losses=self.losses[s], players=[wallet(u) for u in self.units if u["side"]==s])
            for s in (0,1)])

    def frame(self):
        nodes=getattr(self,"aim_nodes",[None]*len(self.units))
        radii = {n: round(c.eye_radius(XYZ[n][2]), 4) for n,c in self.cloud_field()}
        knives = [u["id"] for u in self.units if u.get("knife") and u["hp"]]
        return dict(super().frame(), units=[[*self.coords[u["id"]][:2], u["hp"],u["progress"],u["pos"]] for u in self.units],
                    post_round=self.post_round(), ground_weapons=list(self.ground_weapons.values()),
                    weapon_events=self.weapon_events, gun_sides=[weapon_side(u) for u in self.units],
                    **({"knives":knives} if knives else {}),
                    smoke_eye_radii=[radii.get(n, 0.) for n in self.smoke],
                    ground_z=[p[2] for p in self.coords], lateral_moves=[lateral.status(p,self.relative_moves.get(i)) for i,p in enumerate(self.rails)],ground_mid=self.midpoint, ground_steps=self.ground_samples,
                    sampled_motion=self.sampled_motion,
                    **({"smoke_axes":self.smoke_axes} if any(self.smoke_axes) else {}),
                    shot_floor=self.shot_floor, shot_points=self.shot_points, shot_motion=self.shot_motion, moving_preaim=list(self.moving_preaim), aim=[[self.start_yaw[i] if self.turn>BUY_TICKS else u["yaw"],u["yaw"],nodes[i]]
                                          for i,u in enumerate(self.units)], c4=self.c4_frame(), kit=[
            [u["cash"],u["gun"],u["ammo"][u["gun"]],u["armor"],u["flash"],u["blind_until"],
             round(u["yaw"]),u["smoke"],u["he"],u["fire"],u["defuse_kit"]] for u in self.units],
            shot_offsets_ms=self.shot_offsets_ms,
            shot_hitgroups=(self.shot_hitgroups+[None]*len(self.shots))[:len(self.shots)],shot_health=self.shot_health,
            footsteps=list(self.footstep_nodes),walking=sorted(self.walking),friendly_fire=self.friendly_fire,
            blocked=sorted(self.blocked),penetrations=self.penetrations,
            steadiness=[u["steadiness"] for u in self.units],
            cues=[_flash_trail(f)[self.turn-f["start"]] for f in self.flashes],
            flights=[dict(owner=f["owner"],travel_ticks=len(f["path"])-1,
                          trail=_flash_trail(f)[:self.turn-f["start"]+1])
                     for f in self.flashes],
            smoke_edges=[dict(seat=uid,pos=XY[node]) for uid,node in self.edge_markers.items()],
            area_flights=[dict(kind=p["kind"],owner=p["owner"],travel_ticks=p["lands"]-p["start"],
                               trail=p["path"][:self.turn-p["start"]+1])
                          for p in self.airborne],
            fires=[dict(pos=XY[n],node=n,until=until,
                        **(dict(lineup=self.burn_fields[n].name,
                                cells=[_cell_xyz(p) for p in self.burn_fields[n].cells])
                           if n in self.burn_fields else {})) for n,(_,until) in self.fires.items()],
            area_events=self.area_events,area_damage=self.area_damage,throw_events=self.throw_events,
            bursts=self.flash_events, **({"buy_receipts": self.buy_receipts, "shop_trades": self.shop_trades} if 0 < self.turn <= BUY_TICKS else {}))
