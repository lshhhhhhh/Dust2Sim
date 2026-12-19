"""SourceTV flash model cues and flight receipts, independent of the game client."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from record_demo import verify_utility
from utility_tape import utility_track


def fixture():
    xy=[[0,0],[4,1],[8,2],[10,0]]
    frames=[dict(t=t,units=[[0,0,100,0,0]]*10,flights=[],area_flights=[],bursts=[]) for t in range(10,17)]
    for n,f in enumerate(frames[:3]):
        f["flights"]=[dict(owner=i,trail=xy[:n+1]) for i in (0,7)]
        f["area_flights"]=[dict(kind="he",owner=3,trail=xy[:n+1])]
    frames[3]["bursts"]=[dict(owner=i,node=1,trail=xy,affected={"5":6}) for i in (0,7)]
    frames[3]["area_events"]=[dict(kind="he",owner=3,node=1,trail=xy)]
    row=dict(header=dict(utility=dict(travel_by_kind=dict(he=3,flash=3))),frames=frames)
    return row,frames,[[0,0,0],[10,0,0]]


class FlashModels(unittest.TestCase):
    def test_two_teams_same_time_no_extra_utility_or_change_to_flash(self):
        row,frames,nav=fixture()
        he,a,b=utility_track(row,frames,nav)
        self.assertNotIn("flashTrail",he)
        self.assertEqual((a["owner"],b["owner"]),(0,7))
        for q in (a,b):
            self.assertEqual(q["blind"],[[5,6,11]])
            self.assertNotIn("flashTrail",q)
            self.assertEqual((q["path"][0][0],q["path"][-1][0]),(q["start"],q["end"]))
            self.assertEqual(len(q["path"]),4)

    def test_cuts_preserve_flight_and_existing_blind_effect(self):
        row,frames,nav=fixture()
        _,q,_=utility_track(row,frames[1:3],nav)
        self.assertFalse(q["landed"])
        self.assertTrue(q["start"] < 0 < q["end"])
        self.assertNotIn("flashTrail",q)
        for clip in (frames[3:],frames[4:]):
            old=utility_track(row,clip,nav)
            self.assertTrue(old)
            self.assertTrue(all(q["end"]<=0 and q["blind"] for q in old if q["kind"]=="flash"))

    def test_measured_xyz_drives_the_model_only(self):
        row,frames,nav=fixture()
        row["utility_world_tracks"]=[dict(kind="flash",owner=0,release_turn=10,
                                         samples=[[n,n*2,4,123] for n in range(39)])]
        _,a,b=utility_track(row,frames,nav)
        self.assertTrue(a["worldTrack"])
        self.assertEqual(a["path"][-1],[38,76,4,123])
        self.assertNotIn("flashTrail",a)
        self.assertNotIn("worldTrack",b)

    def test_each_flash_requires_a_single_flight(self):
        q=dict(kind="flash",owner=0,start=0,end=8,landed=True)
        clip=[dict(utility=[q])]
        flight="utility_flight 0 0 flash 234\n"
        burst="utility_land 8 0 flash\n"
        with TemporaryDirectory() as d:
            log=Path(d)/"capture.log"
            for data in (burst,flight+flight+burst):
                log.write_text(data,"utf8")
                with self.assertRaisesRegex(RuntimeError,"flight mismatch"):
                    verify_utility(clip,log)
            log.write_text(flight+"utility_model_lost 1 0 flash\n"+burst,"utf8")
            with self.assertRaisesRegex(RuntimeError,"Missing flash model"):
                verify_utility(clip,log)
            log.write_text(flight+burst,"utf8")
            self.assertEqual(verify_utility(clip,log)["flights"],{"flash":1})


if __name__=="__main__":
    unittest.main()
