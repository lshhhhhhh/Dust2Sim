"""Visibility checks against build 2000952 and the SourceTV cue clock."""
import json
import unittest

import cover
from game import SMOKE_TICKS
from league import smoke_field, smoke_radius
from map_dust2 import SMOKE_RADIUS, XYZ, smoke_landing
from native.smoke_cues import verify_smoke_timing
from seats import SeatGame
from utility_lineups import LINEUPS, RECOMMENDED


def verify_table():
    from native.bake_smoke import targets
    baked = cover.baked_nodes()
    assert baked == targets(), (targets()-baked, baked-targets())
    for row in LINEUPS.values():
        if row.kind == "smoke":
            assert row.target in baked
            assert all(n in baked and smoke_landing(n) in baked for n in row.targets)
    for node in sorted(baked):
        cloud = cover.landed_smoke(node,15,SMOKE_RADIUS)
        assert isinstance(cloud,cover.BakedSmoke)
        assert cloud.origin == tuple(XYZ[node])
        assert all(len(block)==32768 and any(block) for block in cover._volume_samples(node))
    assert cover._volume_samples.cache_info().currsize <= 16


class SmokeVolumeTests(unittest.TestCase):
    def test_all_landing_blocks(self):
        verify_table()

    def test_sightline_from_clear_and_oblique_cameras(self):
        # Two captures of the same nine stationary bodies in Long A. From
        # the second camera the five furthest east remain in clear view.
        nodes = (7646,7651,7656,7803,7808,7956,7957,8091,8093)
        for age in (15,50,75,95):
            cloud = cover.landed_smoke(7935,age,smoke_radius(age))
            for camera,blocked in ((8441,9),(8423,4)):
                start = cover.eye(XYZ[camera])
                for i,n in enumerate(nodes):
                    end = cover.eye(XYZ[n])
                    self.assertEqual(cloud.blocks(start,end),i<blocked)
                    self.assertAlmostEqual(cloud.opacity(start,end),cloud.opacity(end,start),places=8)
                self.assertFalse(cloud.blocks(start,start))

    def test_car_smoke_respects_the_wall_and_reaches_down_the_lane(self):
        actual = cover.landed_smoke(4854,15,SMOKE_RADIUS)
        old = cover.Smoke(XYZ[4854],SMOKE_RADIUS)
        x,y,z = actual.origin
        for dx,dy,expected in ((110,0,False),(-20,160,True)):
            foot = (x+dx/4.4,y-dy/4.4,z)
            self.assertEqual(actual.contains(foot),expected)
            self.assertNotEqual(actual.contains(foot),old.contains(foot))

    def test_refresh_and_expiry(self):
        def fields(*ages):
            return smoke_field(0,((4854,tuple(SMOKE_TICKS-age for age in ages)),))
        self.assertFalse(fields(2))
        self.assertFalse(fields(105))
        self.assertEqual(fields(3,35)[0][1].age,35)
        self.assertEqual(fields(12,103)[0][1].age,12)
        self.assertTrue(fields(15)[0][1].contains(XYZ[4854]))

    def test_unlisted_landing_uses_the_exact_position(self):
        n = next(i for i in range(len(XYZ)) if i not in cover.baked_nodes())
        self.assertEqual(cover.landed_smoke(n,15,34),cover.Smoke(tuple(XYZ[n]),34))

    def test_volumes_stay_out_of_seat_messages(self):
        game=SeatGame(10,24)
        obs=json.loads(game.encode(0))
        self.assertEqual(set(obs["board"]["utility"]["lineups"]),set(RECOMMENDED))
        game.step({})
        game.smoke[4854]=game.turn+90
        message=game.encode(0)
        self.assertNotIn("board",json.loads(message))
        self.assertNotIn("voxels",message)
        self.assertNotIn("volume_samples",message)

    def test_r07_cue_timestamps_and_any_order_on_same_tick(self):
        cues=[[1049,1,2,3],[1062,4,5,6],[1062,7,8,9]]
        actual=["smoke_detonate tick=1049 pos=(1.0,2.0,9.0)",
                "smoke_detonate tick=1062 pos=(7.0,8.0,15.0)",
                "smoke_detonate tick=1062 pos=(4.0,5.0,12.0)"]
        self.assertEqual([r["offset"] for r in verify_smoke_timing(cues,actual)],[0,0,0])
        for wrong in (actual[:2],actual+actual[:1],actual[:2]+[actual[2].replace("1062","1077")]):
            with self.assertRaises(RuntimeError):
                verify_smoke_timing(cues,wrong)
