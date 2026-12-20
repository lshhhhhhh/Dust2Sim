"""Per-shot hit probability fitted on CS2 professional Dust II shots (eight weapons).

pro_aim_models.json holds one logistic model per weapon, fitted on 27 pro demos,
checked on 16 held-out and 9 independent demos.
Features: distance (CS2 units), shooter and target speed, body exposure, the
crosshair yaw error 31.25 ms before the shot, whether the shot continues a burst,
and for some guns the error 203 ms before and whether the angle was held/tracked.

The model replaces the hit chance of a shot at a visible enemy. Steadiness,
radio distraction and flash recovery still scale it. A fully exposed target
crossing a settled AWP sightline has a separate near-centre correction.
Hearing-only estimates retain their conservative cap.
"""
from collections import deque
import json
import math
from map_dust2 import ASSETS

import cover
import shot_profile
import league
import target_clock
import tracking_state
import item_state
from game import distance2
from loadout import WEAPONS
from map_dust2 import XY, exposure_percent

FEATURES = ("intercept", "distance", "shooter_speed", "target_speed", "cover",
            "recent_yaw", "followup", "early_yaw", "held", "tracked")
WIDTH = {"geometry": 5, "recent": 6, "preaim": 8, "history": 10}
# Gameplay target for a perfectly held AWP, not an estimate from the DEMs.
AWP_CENTRE_HIT = .99
ARTIFACT = json.loads((ASSETS.parent / "pro_aim_models.json").read_text("utf-8"))
if ARTIFACT["format"] != "dust-pro-angle-2" or tuple(ARTIFACT["features"]) != FEATURES:
    raise ValueError("Unknown shot model")
MODELS = ARTIFACT["models"]
if set(MODELS) != {name for gun in WEAPONS.values() for name in gun.names}:
    raise ValueError("Every weapon must have a calibrated shot model")
RECOVERY = json.loads((ASSETS.parent / "item_state.json").read_bytes())
item_state.check(RECOVERY,set(MODELS)-{"AWP"})
TRACKER = json.loads((ASSETS.parent / "tracking.json").read_bytes())
TIMING = json.loads((ASSETS.parent / "aim_timing.json").read_bytes())
PROFILE = json.loads((ASSETS.parent / "accuracy_profiles.json").read_bytes())
if (PROFILE["format"] != 1 or set(PROFILE["profiles"]) != set(MODELS) - {"AWP"}
        or any(len(curve) != PROFILE["last_index"] or any(len(row) != 4 or
            not all(map(math.isfinite, row)) for row in curve) for curve in PROFILE["profiles"].values())):
    raise ValueError("Invalid per-shot profile")
for _m in MODELS.values():
    if len(_m["coefficients"]) != WIDTH[_m["kind"]] or not all(map(math.isfinite, _m["coefficients"])):
        raise ValueError("Invalid shot model coefficients")


def features(distance, shooter_speed, target_speed, exposure, context, recent_yaw=None, early_yaw=None):
    # Unknown snapshots use neutral references; follow-up shots have no burst-opening angle.
    recent = 0. if recent_yaw is None else math.log1p(min(45., recent_yaw)) - math.log(3.)
    early = 0. if early_yaw is None or context == "followup" else math.log1p(min(90., early_yaw)) - math.log(6.)
    return (1., math.log2(max(80., min(3000., distance)) / 748.),
            max(0., min(250., shooter_speed)) / 200., max(0., min(250., target_speed)) / 200.,
            1 - max(0., min(4., exposure)) / 4., recent, float(context == "followup"), early,
            float(context.startswith("held_")), float(context.endswith("_tracked")))


def probability(model, distance, shooter_speed, target_speed, exposure, context, recent_yaw=None, early_yaw=None):
    values = features(distance, shooter_speed, target_speed, exposure, context, recent_yaw, early_yaw)
    z = sum(w * x for w, x in zip(model["coefficients"], values[:WIDTH[model["kind"]]], strict=True))
    return 1 / (1 + math.exp(-z))


def yaw_error(origin, yaw, target):
    heading = math.degrees(math.atan2(target[1] - origin[1], target[0] - origin[0]))
    return abs(league.delta_angle(heading, yaw))


class ItemSequence(shot_profile.Sequence):
    """The camera tracks a contact. The item separately retains elapsed game time."""
    def __init__(self,limit):
        super().__init__(limit)
        self.ledger=item_state.Ledger(RECOVERY)

    def commit(self,key,now,target):
        # Canonical Dust2Sim slots 0..4 and 5..9 are assigned by side each round.
        name=WEAPONS[key[1]].names[key[0]//5]
        self.ledger.commit(key,name,now)
        super().commit(key,now,target)


def with_pro_aim(base):
    class ProAim(base):
        def __init__(self, *args, **kwargs):
            self.view_samples = deque(maxlen=45)
            seed=args[1] if len(args)>1 else kwargs["seed"]
            self.tracker=tracking_state.Tracker(TRACKER,seed)
            self.aim_clock = target_clock.Clock(TIMING)
            self.last_fire = {}
            self.sequence = ItemSequence(PROFILE["reset_ms"])
            self.shot_clock = 0
            super().__init__(*args, **kwargs)

        def sample_motion(self, offset):
            self.shot_clock = self.turn * league.TICK_MS + offset
            return super().sample_motion(offset)

        def fire_window(self, targets, begin, end):
            self.shot_clock = self.turn * league.TICK_MS + begin
            if begin <= league.TICK_MS:
                # Turn commands store the end yaw early. Reconstruct the bounded rotation.
                units = []
                for u, start in zip(self.units, self.start_yaw, strict=True):
                    diff = league.delta_angle(u["yaw"], start)
                    max_turn = league.TURN_SPEED * min(1., begin / league.TICK_MS)
                    yaw = (start + max(-max_turn, min(max_turn, diff))) % 360
                    blind = max(u["blind_until"], u["flash_fade_until"]) > self.turn
                    units.append((tuple(self.coordinate(u)), yaw, u["hp"] > 0, blind))
                frame = (self.shot_clock, units, self.optical_smoke())
                if self.view_samples and self.view_samples[-1][0] == self.shot_clock:
                    self.view_samples.pop()
                self.view_samples.append(frame)
            return super().fire_window(targets, begin, end)

        def model_name(self, u):
            return WEAPONS[u["gun"]].names[u["side"]]

        def shot_angles(self, u, v, kind):
            now = max(self.turn * league.TICK_MS, self.shot_clock)

            def frame(lag):
                near = min(self.view_samples, key=lambda f: abs(f[0] - (now - lag)), default=None)
                return near if near and near[0] < now and abs(near[0] - (now - lag)) <= 20 else None

            def gap_at(lag, anticipate):
                at = now - lag
                left = next((s for s in reversed(self.view_samples) if s[0] <= at), None)
                right = next((s for s in self.view_samples if at <= s[0] <= now), None)
                if left is None or right is None or right[0] - left[0] > 25:
                    return None
                frac = (at - left[0]) / max(1, right[0] - left[0])
                s0, s1 = (f[1][u["id"]] for f in (left, right))
                v0, v1 = (f[1][v["id"]] for f in (left, right))
                if not all(p[2] for p in (s0, s1, v0, v1)):
                    return None

                def blend(p, q):
                    return tuple(a + frac * (b - a) for a, b in zip(p[:2], q[:2]))
                source = blend(s0[0], s1[0])
                yaw = s0[1] + frac * league.delta_angle(s1[1], s0[1])
                target = self.coordinate(v) if anticipate else blend(v0[0], v1[0])
                return yaw_error(source, yaw, target)
            recent = gap_at(31.25, False)
            if now - self.last_fire.get((u["id"], u["gun"]), -10000) <= PROFILE["reset_ms"]:
                return "followup", recent, None
            early = gap_at(203.125, True)
            if kind != "history":
                return "unknown", recent, early
            aligned, tracked = [], []
            for lag in (203, 109):
                prior = frame(lag)
                if prior is None:
                    return "unknown", recent, early
                _, people, clouds = prior
                pos, yaw, alive, blind = people[u["id"]]
                prev, _, up, _ = people[v["id"]]
                if not alive or not up:
                    return "unknown", recent, early
                aligned.append(yaw_error(pos, yaw, self.coordinate(v)) <= 5)
                tracked.append(not blind and league.in_view(pos, yaw, prev) and
                               bool(cover.exposed(pos, prev, clouds)))
            context = ("held" if all(aligned) else "unheld") + ("_tracked" if any(tracked) else "_new")
            return context, recent, early

        def recovery_state(self, u):
            now=max(self.turn*league.TICK_MS,self.shot_clock)
            key=u["id"],u["gun"]
            return self.sequence.ledger.read(key,self.model_name(u),now)

        def item_offsets(self,u,distance):
            return item_state.modifier(RECOVERY["model"],self.model_name(u),
                                       self.recovery_state(u),distance)

        def shot_state(self, u, v):
            # The original integer label remains for the camera fit only.
            now = max(self.turn * league.TICK_MS, self.shot_clock)
            return self.sequence.read((u["id"], u["gun"]), now, v["id"])

        def shot_locations(self, u, first, *, ignore_smoke=False):
            old = super().shot_locations(u, first, ignore_smoke=ignore_smoke)
            if not TIMING["apply_profile"] or ignore_smoke or u["side"] == first["side"]:
                return old
            d = math.sqrt(distance2(self.coordinate(u), self.coordinate(first))) * cover.SCALE
            return shot_profile.weights(old, self.item_offsets(u,d)[1])

        def fire_bullet(self, u, v, damage, *, steadiness=None):
            self.tracker.start()
            fired=False
            try:
                fired=super().fire_bullet(u,v,damage,steadiness=steadiness)
            finally:
                self.tracker.finish(u["id"],fired)
            if fired:
                key = u["id"], u["gun"]
                self.last_fire[key] = self.shot_clock
                self.sequence.commit(key, self.shot_clock, self.shots[-1][1])
                self.aim_clock.mark(u["id"],v["id"],self.shot_clock,
                    u["side"]!=v["side"] and u["gun"]!="awp" and self.sees_player(u,v))
            return fired

        def held_awp_chance(self, p, u, v, recent):
            # The shoot command itself turns the actor. Check the preceding
            # sightline against the crossing point, not the post-command yaw.
            now = max(self.turn * league.TICK_MS, self.shot_clock)
            since = now - league.TICK_MS
            if (recent is None or u["speed_ups"] or u.get("knife") or u["reload_at"]
                    or league.gun_ready_at(u) * league.TICK_MS > since):
                return p
            origin, target = self.coordinate(u), self.coordinate(v)
            width = math.degrees(math.atan2(league.PLAYER_RADIUS, math.dist(origin[:2], target[:2])))
            # Stay within one body radius for the hold. At 31 ms the actual
            # target (which may be moving) must also be in the central half.
            error = max(2 * recent, yaw_error(origin, u["yaw"], target))
            previous = now
            for stamp, people, _ in reversed(self.view_samples):
                pos, yaw, alive, blind = people[u["id"]]
                if (previous - stamp > league.STEP_MS or not alive or blind
                        or math.dist(pos, origin) > 1e-6):
                    return p
                error = max(error, yaw_error(pos, yaw, target))
                if error >= width:
                    return p
                if stamp <= since:
                    # Smoothly return to the pro fit at the edge. No extra roll.
                    weight = (1 - (error / width) ** 2) ** 2
                    return p + max(0., AWP_CENTRE_HIT - p) * weight
                previous = stamp
            return p

        def adjusted(self, model, u, steadiness, d2, ups, exposure, angles, *, visible=None):
            distance = math.sqrt(d2) * cover.SCALE
            offset = 0.
            if TIMING["apply_profile"] and visible is not None:
                name = self.model_name(u)
                number, depth = self.shot_state(u, visible)
                context, gap, prior = angles
                gap = shot_profile.tracking_gap(PROFILE, name, depth, distance, gap)
                angles = context, gap, prior
                offset = self.item_offsets(u,distance)[0]
            p = probability(model, distance, u["speed_ups"], ups, exposure / 25, *angles)
            if TIMING["apply_profile"] and visible is not None and name!="AWP" and gap is not None:
                bins=TIMING["residual"][2*(min(number,3)-1)+int(distance>748)]
                bins=self.tracker.values(self.view_samples,self.shot_clock,u["id"],visible["id"],
                                         u["gun"],number,distance,bins)
                def expected(v):
                    error=max(gap,math.degrees(math.atan2(v,distance)))
                    raw=probability(model,distance,u["speed_ups"],ups,exposure/25,context,error,prior)
                    return shot_profile.adjust(raw,offset)
                p=math.fsum(expected(v) for v in bins)/len(bins)
            else:
                p=shot_profile.adjust(p,offset)
            if visible is not None and u["gun"] == "awp" and exposure == 100:
                p = self.held_awp_chance(p, u, visible, angles[1])
            # Professional samples exclude flash; radio and other explicit relative penalties belong to the game.
            if steadiness is not None:
                p *= min(1., steadiness / max(1, u["steadiness"]))
            if u.get("distracted_until", 0) > self.turn:
                p *= .8
            if u["flash_fade_until"] > self.turn:
                p *= max(0., (self.turn - u["blind_until"]) / (u["flash_fade_until"] - u["blind_until"]))
            return p

        def _body_chance(self, u, v, steadiness, *, ignore_smoke=False):
            exposure = 25 * len(self.player_points(u, v, ignore_smoke=ignore_smoke))
            d2 = distance2(self.coordinate(u), self.coordinate(v))
            old = super().chance_at_node(u, v["pos"], v["speed"], steadiness, exposure=exposure, distance=d2)
            model = MODELS.get(self.model_name(u))
            if old <= 0 or model is None or u["side"] == v["side"]:
                return old
            angles = ("unknown", None, None) if ignore_smoke else self.shot_angles(u, v, model["kind"])
            p = self.adjusted(model, u, steadiness, d2, v["speed_ups"], exposure, angles, visible=None if ignore_smoke else v)
            return min(old, p) if ignore_smoke else p

        def chance_at_node(self, u, node, speed, steadiness=None, *, exposure=None, distance=None):
            # Probabilities advertised for heard locations cannot gain from the visual calibration.
            old = super().chance_at_node(u, node, speed, steadiness, exposure=exposure, distance=distance)
            model = MODELS.get(self.model_name(u))
            if old <= 0 or model is None:
                return old
            d2 = distance2(XY[u["pos"]], XY[node]) if distance is None else distance
            exp = exposure_percent(u["pos"], node) if exposure is None else exposure
            return min(old, self.adjusted(model, u, steadiness, d2, speed * 230, exp, ("unknown", None, None)))
    return ProAim
