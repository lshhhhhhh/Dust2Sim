"""Per-shot hit probability fitted on CS2 professional Dust II shots (seven weapons).

pro_aim_models.json holds one logistic model per weapon, fitted on 27 pro demos,
checked on 16 held-out and 9 independent demos.
Features: distance (CS2 units), shooter and target speed, body exposure, the
crosshair yaw error 31.25 ms before the shot, whether the shot continues a burst,
and for some guns the error 203 ms before and whether the angle was held/tracked.

The model replaces the hit chance of a shot at a visible enemy. Steadiness,
radio distraction and flash recovery still scale it. Shots at heard positions
and an unscoped AWP keep the previous rule.
"""
from collections import deque
import json
import math
from pathlib import Path

import cover
import league
from game import distance2
from loadout import WEAPONS
from map_dust2 import XY, XYZ, exposure_percent

FEATURES = ("intercept", "distance", "shooter_speed", "target_speed", "cover",
            "recent_yaw", "followup", "early_yaw", "held", "tracked")
WIDTH = {"geometry": 5, "recent": 6, "preaim": 8, "history": 10}
ARTIFACT = json.loads((Path(__file__).with_name("pro_aim_models.json")).read_text("utf-8"))
if ARTIFACT["format"] != "dust-pro-seven-angle-1" or tuple(ARTIFACT["features"]) != FEATURES:
    raise ValueError("Unknown shot model")
MODELS = ARTIFACT["models"]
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


def with_pro_aim(base):
    class ProAim(base):
        def __init__(self, *args, **kwargs):
            self.view_samples = deque(maxlen=20)
            self.last_fire = {}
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
                frame = (self.shot_clock, units, tuple(XYZ[n] for n in self.smoke))
                if self.view_samples and self.view_samples[-1][0] == self.shot_clock:
                    self.view_samples.pop()
                self.view_samples.append(frame)
            return super().fire_window(targets, begin, end)

        def model_name(self, u):
            if u["gun"] == "awp" and not u.get("scoped", False):
                return "AWP unscoped"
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
            if now - self.last_fire.get((u["id"], u["gun"]), -10000) <= 250:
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
                tracked.append(not blind and yaw_error(pos, yaw, prev) <= 80 and
                               bool(cover.exposed(pos, prev, clouds, league.SMOKE_RADIUS)))
            context = ("held" if all(aligned) else "unheld") + ("_tracked" if any(tracked) else "_new")
            return context, recent, early

        def fire_bullet(self, u, v, damage, *, steadiness=None):
            fired = super().fire_bullet(u, v, damage, steadiness=steadiness)
            if fired:
                self.last_fire[u["id"], u["gun"]] = self.shot_clock
            return fired

        def adjusted(self, model, u, steadiness, d2, ups, exposure, angles):
            p = probability(model, math.sqrt(d2) * cover.SCALE, u["speed_ups"], ups, exposure / 25, *angles)
            # Professional samples exclude flash; radio and other explicit relative penalties belong to the game.
            if steadiness is not None:
                p *= min(1., steadiness / max(1, u["steadiness"]))
            if u.get("distracted_until", 0) > self.turn:
                p *= .8
            if u["flash_fade_until"] > self.turn:
                p *= max(0., (self.turn - u["blind_until"]) / (u["flash_fade_until"] - u["blind_until"]))
            return p

        def body_chance(self, u, v, steadiness, *, ignore_smoke=False):
            exposure = 25 * len(self.player_points(u, v, ignore_smoke=ignore_smoke))
            d2 = distance2(self.coordinate(u), self.coordinate(v))
            old = super().chance_at_node(u, v["pos"], v["speed"], steadiness, exposure=exposure, distance=d2)
            model = MODELS.get(self.model_name(u))
            if old <= 0 or model is None or u["side"] == v["side"]:
                return old
            angles = ("unknown", None, None) if ignore_smoke else self.shot_angles(u, v, model["kind"])
            p = self.adjusted(model, u, steadiness, d2, v["speed_ups"], exposure, angles)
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
