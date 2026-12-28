"""Exercise registered throws through the public seat interface on both maps."""
from pathlib import Path
import json
import os
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BurnTest(unittest.TestCase):
    def test_fire_profiles(self):
        for name in ("dust2", "inferno"):
            if not (ROOT/name/"c4-health.bin.gz").exists():
                continue
            with self.subTest(map=name):
                proc = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), name],
                                      cwd=ROOT, env=dict(os.environ, CS2SIM_MAP=name, DUST2SIM_MAP=name),
                                      capture_output=True, encoding="utf8", errors="replace", timeout=120)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__" and sys.argv[-1] in ("dust2", "inferno"):
    sys.path.insert(0, str(ROOT))
    from league import (BUY_TICKS, THROW_WINDUP, FIRE_TICKS, CT_FIRE_TICKS,
                        BurnField, XYZ, cell_touches)
    from seats import SeatGame
    from utility_lineups import LINEUPS, burn_pattern

    def observation_test(key, open_view, edge_view, blocked=None):
        # Two fixed views of the same fire. From the corner only a subset
        # of the spread is visible and the landing node is behind a wall.
        g = SeatGame(10, 31)
        node = LINEUPS[key].target
        g.turn = BUY_TICKS
        field = g.burn_fields[node] = BurnField(key, False, g.turn)
        g.fires[node] = (0, g.turn + FIRE_TICKS)

        def place(seat, pos):
            u = g.units[seat]
            u["pos"] = pos
            u["yaw"] = g.point_heading(u, XYZ[node])
            return u

        def zones(seat):
            return [z for z in json.loads(g.encode(seat))["me"]["zones"] if z["kind"] == "fire"]

        observer = place(6, open_view)
        edge = place(7, edge_view)
        for age in (0, 2, 10):
            g.turn = BUY_TICKS + age
            field.advance(g.turn, {})
            live = g.frame()["fires"][0]["cells"]
            assert zones(6)[0]["cells"] == live
            assert len(live) == sum(onset*1000 <= age*200*64 for onset, _ in field.pattern)
        assert not g.perceives(edge, node)
        fringe, = zones(7)
        assert fringe["node_is_estimate"] and fringe["node"] != node
        assert 0 < len(fringe["cells"]) < len(live)
        assert all(p in live for p in fringe["cells"])
        if blocked is not None:
            place(8, blocked)
            assert not zones(8)
        # An in-process script cannot edit the referee or its teammates' view.
        g.observe(6)["me"]["zones"][0]["cells"][0][0] += 50
        assert zones(6)[0]["cells"] == live
        assert next(a for a in g.state(1)["allies"] if a["id"] == 7)["zones"] == [fringe]
        observer["yaw"] = (observer["yaw"]+180) % 360
        assert not zones(6)
        assert zones(7) == [fringe]
        place(6, open_view)
        g.smoke[open_view] = g.turn + 70
        assert not zones(6)
        g.smoke.clear()
        observer["blind_until"] = g.turn + 1
        assert not zones(6)
        g.fire_contacts[node] = {6}
        assert zones(6) == [dict(kind="fire", node=node, until=g.fires[node][1], cells=[])]
        g.turn += 1
        assert zones(6)[0]["cells"] == live
        if blocked is not None:
            # Smoke removes some cells. Even when the smoke clears they stay out.
            field.advance(g.turn, {node: g.turn + 1})
            left = zones(6)[0]["cells"]
            assert 0 < len(left) < len(live) and left == g.frame()["fires"][0]["cells"]
            field.advance(g.turn + 1, {})
            assert zones(6)[0]["cells"] == left
        observer["hp"] = 0
        assert not zones(6)

    def trial(key, who, node):
        spec = LINEUPS[key]
        victim = 1 if who else 6
        g = SeatGame(10, 31)
        g.turn = BUY_TICKS
        for i, n in ((who, min(spec.sources)), (victim, node)):
            g.units[i]["pos"] = n
            g.coordinate(g.units[i])
        g.units[who]["fire"] = 1
        cmd = g.decode(who, json.dumps(dict(action=["fire", spec.target])))
        f = g.step({who: cmd})
        for _ in range(THROW_WINDUP - 1):
            f = g.step({})
        assert f["throw_events"][0]["lineup"] == key
        for _ in range(spec.travel_ticks):
            assert not f["fires"]
            f = g.step({})
        damage, counts = [], []
        life = CT_FIRE_TICKS if who else FIRE_TICKS
        for i in range(life):
            fire, = f["fires"]
            assert fire["lineup"] == key
            counts.append(len(fire["cells"]))
            # The wire observation can only contain live points in the tape.
            # Check both sides, including the thrower before any contact.
            for seat in (who, victim):
                me = json.loads(g.encode(seat))["me"]
                zones = [z for z in me["zones"] if z["kind"] == "fire"]
                assert all(z["until"] == fire["until"] and "lineup" not in z
                           and all(p in fire["cells"] for p in z["cells"]) for z in zones)
                if me["in_fire"]:
                    assert len(zones) == 1 and zones[0]["node"] == fire["node"]
                    assert "node_is_estimate" not in zones[0]
            if f["units"][victim][2] < 100:
                damage.append(i)
            f = g.step({})
        assert not f["fires"] and not g.burn_fields
        assert not any(z["kind"] == "fire" for z in g.observe(who)["me"]["zones"])
        # A recorded cell may appear between the final 5 Hz sample and
        # expiry. Never move it earlier just to display the full pattern.
        pattern = burn_pattern(key, bool(who))
        assert counts == [sum(onset*1000 <= t*200*64 for onset, _ in pattern)
                          for t in range(life)], key
        return counts, damage

    for key, spec in LINEUPS.items():
        if spec.kind == "fire":
            for who in (0, 5):
                counts, hits = trial(key, who, spec.target)
                assert hits, (key, who, "target never burned")
                assert counts[0] == 1 and counts[-1] > 1

    if sys.argv[-1] == "dust2":
        from league import in_patch, FIRE_RADIUS
        observation_test("A_CAR_FIRE", 1115, 1165)

        # Long A car spreads towards the ramp. The old radial check missed
        # this spot. The original T grenade reaches it at DEM tick +59.
        assert not in_patch(LINEUPS["A_CAR_FIRE"].target, 9754, FIRE_RADIUS)
        counts, hits = trial("A_CAR_FIRE", 0, 9754)
        assert hits[0] == 5 and counts[-1] == 16
        # Back platform: nearer does not mean covered. Test both the
        # original CT recording and the alternative T timing.
        for thrower in (0, 5):
            target = LINEUPS["B_BACK_FIRE"].target
            assert in_patch(target, 2197, FIRE_RADIUS)
            assert not trial("B_BACK_FIRE", thrower, 2197)[1]
            assert not in_patch(target, 2214, FIRE_RADIUS)
            assert trial("B_BACK_FIRE", thrower, 2214)[1]
        # This throw only has 11 observed points. Do not fill the gaps.
        assert trial("FIRE_1491_10270", 0, 10270)[0][-1] == 11
    if sys.argv[-1] == "inferno":
        observation_test("B_FIRST_FIRE", 1983, 1935, blocked=1301)
        for node in (7610, 4314, 4318, 4361, 1843):
            counts, hits = trial("B_FIRST_FIRE", 0, node)
            assert counts[:3] == [1, 2, 7] and counts[-1] == 13
            assert hits[0] == 2, node
        assert not trial("B_FIRST_FIRE", 0, 1852)[1]
        assert not trial("B_SECOND_FIRE", 0, 1843)[1]
        # A ground fire must not reach a player through the box.
        assert not cell_touches(tuple(XYZ[1830]), tuple(XYZ[1843]))
        field = BurnField("B_FIRST_FIRE", False, 10)
        field.advance(10, {})
        assert not field.touches(tuple(XYZ[7610]))
        field.advance(17, {})
        assert field.touches(tuple(XYZ[7610]))
        assert field.advance(18, {4361: 40}) is None
        assert 0 < len(field.cells) < 13
        remaining = field.cells
        field.advance(19, {})
        assert field.cells == remaining
        fresh = BurnField("B_FIRST_FIRE", False, 10)
        assert fresh.advance(10, {4361: 40}) == 4361
        assert not fresh.cells
elif __name__ == "__main__":
    unittest.main()
