"""Regression checks for the local timing candidates."""
from collections import deque
import math
import unittest
from unittest.mock import patch
import cover
from pro_aim import TIMING
from target_clock import Clock, delay
from test_ordinal import encounter


def sample(t, angle=0., distance=750., hide=False, blocked=False):
    v=(1.,0.,0.)
    u=(0.,0.,0.)
    d=distance/cover.SCALE
    dst=(d*math.cos(math.radians(angle)),d*math.sin(math.radians(angle)),0.)
    return t,[(u,0.,True,False),(dst,0.,not hide,False),(v,0.,True,False)],(1,) if blocked else ()


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.state=Clock(TIMING)
        mock=patch("cover.exposed",side_effect=lambda a,b,smoke:() if smoke else (b,))
        mock.start()
        self.addCleanup(mock.stop)

    def test_median_and_supported_domain(self):
        table=[[delay(TIMING,a,d) for a in range(0,54)] for d in (0,300,750,1500,2400,4000)]
        for row in table:
            self.assertEqual(row,sorted(row))
            self.assertLessEqual(max(row),1000)
        for col in zip(*table):
            self.assertEqual(list(col),sorted(col))
        if TIMING["model"]=="fixed":
            self.assertEqual({t for row in table for t in row},{320})
        else:
            self.assertLess(table[2][0],table[2][20])
            self.assertLess(table[2][20],table[3][20])
        with self.assertRaises(ValueError):
            Clock(dict(TIMING,model="unknown"))

    def test_deagle_only_scales_new_visual_acquisitions(self):
        legacy={k:v for k,v in TIMING.items() if k!="weapon_time_scale"}
        for gun in (None,"pistol","rifle","smg"):
            self.assertEqual(delay(TIMING,0,750,gun),272)
            self.assertEqual(delay(TIMING,15,750,gun),422)
        self.assertEqual(delay(legacy,0,750,"deagle"),272)
        self.assertEqual(delay(TIMING,0,750,"deagle"),306)
        self.assertEqual(delay(TIMING,15,750,"deagle"),475)
        self.assertEqual(delay(TIMING,45,2200,"deagle"),1000)
        for bad in [None,[],{"deagle":0},{"deagle":-1},{"deagle":float("nan")},
                    {"deagle":float("inf")},{"deagle":"1.1"}]:
            with self.assertRaises(ValueError):
                Clock(dict(TIMING,weapon_time_scale=bad))

    def test_draw_changes_pending_deadline_but_keeps_sight_history(self):
        frames=[sample(0),sample(25)]
        self.assertEqual(self.state.request(frames,0,1,0,"rifle").deadline,272)
        frames.append(sample(50))
        q=self.state.request(frames,0,1,0,"deagle")
        self.assertEqual((q.start,q.deadline),(0,306))
        frames.append(sample(75))
        self.assertEqual(self.state.request(frames,0,1,0,"rifle").deadline,272)
        # Long sight cannot reduce the shared turn floor at the 1s cap.
        frames=[sample(t,45,2200) for t in range(0,1001,25)]
        q=Clock(TIMING).request(frames,0,1,0,"deagle")
        self.assertEqual(q.deadline,1000+delay(TIMING,45,2200)-delay(TIMING,0,2200))

    def test_deagle_transfer_and_reacquisition_do_not_shorten_the_wait(self):
        frames=[sample(0)]
        self.state.request(frames,0,2,0,"deagle")
        self.state.mark(0,2,300,True)
        frames.extend(sample(t) for t in range(325,401,25))
        q=self.state.request(frames,0,1,0,"deagle")
        self.assertEqual((q.cause,q.start,q.deadline),("switch",325,631))
        frames.extend([sample(425,blocked=True),sample(450),sample(475)])
        q=self.state.request(frames,0,1,0,"deagle")
        self.assertEqual((q.cause,q.start,q.deadline),("reappear",450,756))
        self.assertIsNone(self.state.request(frames,0,1,500,"deagle"))
        frames.append(sample(500))
        self.assertEqual(self.state.request(frames,0,1,500,"deagle").deadline,806)

    def test_first_contact_counts_prior_sight_no_double_wait(self):
        frames=[sample(t) for t in range(0,201,25)]
        focus=self.state.request(frames,0,1,0)
        self.assertEqual(focus.start,0)
        self.assertEqual(focus.deadline,delay(TIMING,0.,750.))
        self.assertEqual(self.state.request(frames,0,1,0),focus)
        frames.extend(sample(t) for t in range(225,501,25))
        self.assertLess(self.state.request(frames,0,1,0).deadline,500)
        self.state.mark(0,1,503,True)
        frames.append(sample(525))
        q=self.state.request(frames,0,1,0)
        self.assertTrue(q.fired)
        self.assertEqual(focus.deadline,q.deadline)
        self.assertEqual(focus.start,q.start)

    def test_no_passive_parallel_charge_while_attending_to_other_player(self):
        frames=[sample(t) for t in range(0,501,25)]
        self.state.request(frames,0,2,0)
        self.state.mark(0,2,510,True)
        frames.extend(sample(t) for t in range(525,601,25))
        retarget=self.state.request(frames,0,1,0)
        self.assertEqual(retarget.cause,"switch")
        self.assertEqual(retarget.start,525)
        self.assertGreater(retarget.deadline,600)
        self.assertFalse(retarget.fired)
        frames.append(sample(625))
        self.assertEqual(self.state.request(frames,0,2,0).start,625)
        self.assertEqual(len(self.state.focus),1)

    def test_visibility_interruptions_and_full_flash(self):
        frames=[sample(t) for t in range(0,126,25)]
        self.state.request(frames,0,1,0)
        frames.extend([sample(150,blocked=True),sample(175),sample(200)])
        q=self.state.request(frames,0,1,0)
        self.assertEqual((q.cause,q.start),("reappear",175))
        frames.extend([sample(225,angle=70.),sample(250)])
        self.assertEqual(self.state.request(frames,0,1,0).start,250)
        self.assertIsNone(self.state.request(frames,0,1,300))
        frames.extend([sample(275),sample(300)])
        self.assertEqual(self.state.request(frames,0,1,300).start,300)
        self.assertIsNone(self.state.request([sample(325,hide=True)],0,1,300))

    def test_one_focus_persists_across_many_decisions(self):
        frames=deque(maxlen=45)
        for t in range(0,2500,25):
            frames.append(sample(t,angle=15.))
            focus=self.state.request(frames,0,1,0)
            self.assertEqual(focus.start,0)
            self.assertEqual(focus.deadline,delay(TIMING,15.,750.))


class RoundTimingTests(unittest.TestCase):
    def test_wait_does_not_rewrite_player_accuracy_or_random_state(self):
        g,u,v=encounter()
        with patch.object(g.rng,"random",return_value=.999999):
            g.step({0:dict(action=["shoot",5])})
        self.assertFalse(g.shots)
        before=(g.rng.getstate(),g.aim_clock.focus[0].deadline,u["steadiness"])
        calls=[]
        def sample_probability(model,d,s,t,e,ctx,error,prior):
            calls.append(error)
            return .33
        with patch("pro_aim.probability",side_effect=sample_probability):
            p=g.adjusted({},u,None,1200**2/cover.SCALE**2,0,100,("unknown",.2,None),visible=v)
        self.assertTrue(0<=p<=1)
        if "residual" in TIMING:
            expected=[max(.2,math.degrees(math.atan2(v,1200))) for v in TIMING["residual"][1]]
            for a,b in zip(calls[-10:],expected,strict=True):
                self.assertAlmostEqual(a,b)
        else:
            self.assertEqual(calls,[.2])
        self.assertEqual(before,(g.rng.getstate(),g.aim_clock.focus[0].deadline,u["steadiness"]))

    def test_hold_until_deadline_and_then_ordinary_cycle(self):
        g,u,v=encounter()
        with patch.object(g.rng,"random",return_value=.999999):
            stamps=[]
            for _ in range(7):
                turn=g.turn
                frame=g.step({0:dict(action=["shoot",5])})
                stamps.extend(turn*200+dt for dt in frame["shot_offsets_ms"])
            focus=g.aim_clock.focus[0]
            self.assertGreaterEqual(len(stamps),4)
            self.assertEqual(stamps[0],focus.deadline)
            self.assertTrue(all(b-a==150 for a,b in zip(stamps,stamps[1:])))

    def test_delay_does_not_queue_an_action(self):
        g,u,v=encounter()
        self.assertFalse(g.step({0:dict(action=["shoot",5])})["shots"])
        for _ in range(6):
            self.assertFalse(g.step({})["shots"])
        old=g.aim_clock.focus[0].last
        for _ in range(4):
            g.observe(0)
        self.assertEqual(old,g.aim_clock.focus[0].last)
        self.assertTrue(g.step({0:dict(action=["shoot",5])})["shots"])


if __name__=="__main__":
    unittest.main()
