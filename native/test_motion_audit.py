import unittest

from motion_audit import check_motion, unsafe_corrections


class MovementTests(unittest.TestCase):
    def test_one_blocked_hull_or_repeated_adjustments_are_reported(self):
        text = "\n".join([
            "DUST_HULL_CORRECTION 4 50 0 10 20 30 25 22 34",
            "DUST_HULL_CORRECTION 2 52 0 0 0 0 17 0 0",
            "DUST_HULL_CORRECTION 4 59 0 8 8 8 28 29 41",
            "DUST_HULL_CORRECTION 4 80 1 310 10 10 320 12 9",
        ])
        runs=unsafe_corrections(text)
        self.assertEqual([(r["seat"],r["start_tick"],r["end_tick"]) for r in runs],[(4,50,60),(4,80,81)])
        self.assertEqual((runs[0]["lo"],runs[0]["hi"]),([8,8,8],[28,29,41]))

    def test_check_uses_recorded_time_and_the_entire_body_in_each_view(self):
        info=dict(round_origin_tick=100.4,first_frame_time=.4,tick_rate=64,
                  unsafe_corrections=[dict(seat=4,start_tick=64,end_tick=72,lo=[100,-5,0],hi=[140,5,80])])
        # First native audit sample (.4 s on the referee clock) is DEM tick 126.
        check_motion(info,126,190)
        check_motion(info,198,200)
        check_motion(info,191,192,[0,0,40,0,180])
        with self.assertRaisesRegex(ValueError,"1.40"):
            check_motion(info,191,192,[0,0,40,0,0])
        with self.assertRaises(ValueError):
            check_motion(info,191,192)
