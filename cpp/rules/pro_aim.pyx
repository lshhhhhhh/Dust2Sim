"""Per-shot hit probabilities fitted on professional CS2 matches.

Each active curve and its data provenance are listed in docs/rifle-sources.json.
Features: distance (CS2 units), shooter and target speed, body exposure, the
crosshair yaw error 31.25 ms before the shot, whether the shot continues a burst,
and for some guns the error 203 ms before and whether the angle was held/tracked.

Normal visual fire uses aim_ray. For the remaining cases, movement and flash recovery
can still reduce accuracy.
Hearing-only estimates retain their conservative cap.
"""
from collections import deque
import json
import math
from cs2_map import ASSETS

import cover
import shot_profile
import league
import target_clock
import tracking_state
import item_state
from game import distance2
from loadout import WEAPONS, weapon_side
from cs2_map import XY, exposure_percent

FEATURES = ("intercept", "distance", "shooter_speed", "target_speed", "cover",
            "recent_yaw", "followup", "early_yaw", "held", "tracked")
WIDTH = {"geometry": 5, "recent": 6, "preaim": 8, "history": 10}
# Log-odds shifts estimated on the 52 development maps, seven non-AWP
# weapons. See docs/high-cover.md for the cohorts and held-out checks.
UPPER_HIT = -0.04933142287837278
UPPER_HEAD_GIVEN_HIT = 0.8261471435244684
HEAD_ONLY_HIT = -0.7594614099570778
ARTIFACT = json.loads((ASSETS.parent / "pro_aim_models.json").read_text("utf-8"))
if ARTIFACT["format"] != "dust-pro-angle-2" or tuple(ARTIFACT["features"]) != FEATURES:
    raise ValueError("Unknown shot model")
MODELS = ARTIFACT["models"]
AWP_HOLD = ARTIFACT["awp_hold"]
if (AWP_HOLD["features"] != ["intercept","recent"] or len(AWP_HOLD["coefficients"]) != 2 or
        not all(math.isfinite(x) for x in AWP_HOLD["coefficients"]) or AWP_HOLD["coefficients"][1] > 0):
    raise ValueError("Invalid AWP hold curve")
if set(MODELS) != {name for gun in WEAPONS.values() for name in gun.names}:
    raise ValueError("Every weapon must have a calibrated shot model")
RECOVERY = json.loads((ASSETS.parent / "item_state.json").read_bytes())
item_state.check(RECOVERY,set(MODELS)-{"AWP"})
TRACKER = json.loads((ASSETS.parent / "tracking.json").read_bytes())
TIMING = json.loads((ASSETS.parent / "aim_timing.json").read_bytes())
TIMING["awp_hold"] = AWP_HOLD["trigger"]
CROSSING = TIMING["awp_hold"]["crossing_error_radii"]
if not CROSSING or not all(math.isfinite(x) and x >= 0 for x in CROSSING):
    raise ValueError("Invalid AWP crossing error sample")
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
    p = 1 / (1 + math.exp(-z))
    if context == "awp_hold" and model is MODELS["AWP"] and recent_yaw is not None:
        # Match the DEM feature: horizontal error in apparent player radii.
        width = math.degrees(math.atan2(league.PLAYER_RADIUS * cover.SCALE, distance))
        intercept, slope = AWP_HOLD["coefficients"]
        return shot_profile.adjust(p, intercept + slope * recent_yaw / width)
    return p


def yaw_error(origin, yaw, target):
    heading = math.degrees(math.atan2(target[1] - origin[1], target[0] - origin[0]))
    return abs(league.delta_angle(heading, yaw))


class ItemSequence(shot_profile.Sequence):
    """The camera tracks a contact. The item separately retains elapsed game time."""
    def __init__(self,limit):
        super().__init__(limit)
        self.ledger=item_state.Ledger(RECOVERY)

    def commit(self,key,now,target,name=None):
        if name is None:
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
            self._aim_stream = {}
            self._aim_last = {}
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
                    # A posted sniper who explicitly selected a visible player
                    # tracks that player during acquisition. A static hold still
                    # watches a fixed angle. Never turn on a hidden location.
                    if begin and u["gun"]=="awp" and u["hp"] and u["speed_ups"]<=5:
                        uid=u["id"]
                        focus=self.aim_clock.focus.get(uid)
                        order=self.firing_orders.get(uid)
                        if (focus and focus.gun in ("awp","awp_peek") and focus.last==self.shot_clock-league.STEP_MS
                                and order and order[0]=="shoot" and order[1]==focus.other):
                            target=self.units[focus.other]
                            if target["hp"] and self.sees_player(u,target):
                                prior=self.view_samples[-1][1][uid][1]
                                goal=self.point_heading(u,self.coordinate(target))
                                delta=league.delta_angle(goal,prior)
                                step=league.TURN_SPEED*league.STEP_MS/league.TICK_MS
                                u["yaw"]=(prior+max(-step,min(step,delta)))%360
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
            return WEAPONS[u["gun"]].names[weapon_side(u)]

        def posted_trigger(self, u, v):
            # Preserve an active deadline even if the target subsequently
            # crosses the original angle. Clock.request rechecks sight.
            prev = self.aim_clock.focus.get(u["id"])
            if (prev and prev.other == v["id"] and prev.gun in ("awp","awp_peek") and not prev.fired
                    and self.shot_clock-prev.last <= league.STEP_MS):
                return prev.gun
            kind, recent, early = self.shot_angles(u,v,"recent")
            if kind=="awp_hold":
                return "awp"
            if (u["speed_ups"]>5 and early is not None and
                    yaw_error(self.coordinate(u), self.view_samples[-1][1][u["id"]][1], self.coordinate(v))<=5):
                return "awp_peek"
            return None

        def shot_angles(self, u, v, kind):
            now = max(self.turn * league.TICK_MS, self.shot_clock)

            def frame(lag):
                near = min(self.view_samples, key=lambda f: abs(f[0] - (now - lag)), default=None)
                return near if near and near[0] < now and abs(near[0] - (now - lag)) <= 20 else None

            def gap_at(lag, anticipate, posted=False):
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
                if posted and (s0[3] or s1[3] or
                        math.dist(source,self.coordinate(u)[:2])*cover.SCALE > 5*203.125/1000):
                    return None
                yaw = s0[1] + frac * league.delta_angle(s1[1], s0[1])
                target = self.coordinate(v) if anticipate else blend(v0[0], v1[0])
                return yaw_error(source, yaw, target)
            recent = gap_at(31.25, False)
            if now - self.last_fire.get((u["id"], u["gun"]), -10000) <= PROFILE["reset_ms"]:
                return "followup", recent, None
            early = gap_at(203.125, True)
            if u["gun"] == "awp" and recent is not None and early is not None and early <= 5:
                # No scope action in the seat API. Require a settled, deployed
                # weapon and three pre-shot samples aimed down the same lane.
                since = now - 203.125
                last = self.last_fire.get((u["id"],"awp"), -10000)
                if (u["speed_ups"] <= 5 and not u.get("knife") and not u.get("throwing")
                        and not self.airborne_thrower(u)
                        and max(league.gun_ready_at(u), u.get("weapon_action_turn",0),
                                u["flash_fade_until"])*league.TICK_MS <= since
                        and last + WEAPONS["awp"].cycle_ms[weapon_side(u)] <= since
                        and all(g is not None and g <= 5 for g in
                                (gap_at(lag,True,True) for lag in (203.125,109.375,31.25)))):
                    return "awp_hold",recent,early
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
            # Ordinal and same-target depth also select the tracking phase.
            now = max(self.turn * league.TICK_MS, self.shot_clock)
            return self.sequence.read((u["id"], u["gun"]), now, v["id"])

        def shot_locations(self, u, first, *, ignore_smoke=False):
            old = super().shot_locations(u, first, ignore_smoke=ignore_smoke)
            if not TIMING["apply_profile"] or ignore_smoke or u["side"] == first["side"]:
                return old
            d = math.sqrt(distance2(self.coordinate(u), self.coordinate(first))) * cover.SCALE
            return shot_profile.weights(old, self.item_offsets(u,d)[1])

        def high_cover(self, u, v):
            if u["side"] == v["side"] or u["gun"] not in ("pistol","deagle","rifle","smg"):
                return None
            start, feet = tuple(self.coordinate(u)), tuple(self.coordinate(v))
            result = league.high_cover_target(start, feet)
            if result is not None and self.smoke:
                clouds = self.optical_smoke()
                origin = cover.eye(start)
                if (cover.obscured(origin, cover.eye(feet), clouds) or
                        cover.obscured(origin, result[1], clouds)):
                    return None
            return result

        def visual_profile(self, u, v):
            points, weights, share = super().visual_profile(u, v)
            if len(points) == 1 and 1 in points:
                extra = self.high_cover(u,v)
                if extra is not None:
                    # Hit probability already includes cover. Only select a
                    # location here, without reapplying the open head fraction.
                    group, point = extra
                    if group == 1:
                        return points, {1: 1.}, 1.
                    q = shot_profile.adjust(share, UPPER_HEAD_GIVEN_HIT)
                    points[group] = point
                    return points, {1: q, group: 1.-q}, 1.
            return points, weights, share

        def uses_visual_ray(self,u,v,steadiness):
            # The directional fits exclude flash recovery and impaired fire.
            return (u["side"]!=v["side"] and u["flash_fade_until"]<=self.turn and
                    (steadiness is None or steadiness>=u["steadiness"]))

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
                self.sequence.commit(key, self.shot_clock, self.shots[-1][1], self.model_name(u))
                self.aim_clock.mark(u["id"],v["id"],self.shot_clock,
                    u["side"]!=v["side"] and u["gun"]!="awp" and self.sees_player(u,v))
            return fired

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
            if (visible is not None and angles[0]=="awp_hold" and angles[1] is not None
                    and ups>5 and model is MODELS["AWP"]):
                # Integrate the observed tracking errors without drawing from
                # the match RNG or cancelling a larger error by the player.
                radius=math.degrees(math.atan2(league.PLAYER_RADIUS*cover.SCALE,distance))
                p=math.fsum(probability(model,distance,u["speed_ups"],ups,exposure/25,
                    "awp_hold",max(angles[1],radius*r),angles[2]) for r in CROSSING)/len(CROSSING)
                p=shot_profile.adjust(p,offset)
            elif TIMING["apply_profile"] and visible is not None and name!="AWP" and gap is not None:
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
            # Fallback curve for shots outside the fitted ray sample.
            # Keep the original four samples for perception and model inputs.
            if visible is not None and exposure == 25:
                extra = self.high_cover(u,visible)
                if extra is not None:
                    p = shot_profile.adjust(p, HEAD_ONLY_HIT if extra[0] == 1 else UPPER_HIT)
            # Professional samples exclude flash.
            if steadiness is not None:
                p *= min(1., steadiness / max(1, u["steadiness"]))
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
