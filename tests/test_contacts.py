"""Regression checks for simultaneous contact and actual seat movement on Dust II."""
import itertools
import math
import unittest

import contacts
import lateral
from bodies import SCALE,WIDTH
from locomotion import Rail, passing_space
from seats import SeatGame
import slide_ground
from team_buy import BUY_TICKS


def interval(points,displacements,flat=True,order=None):
    starts = [tuple(v/SCALE for v in p) for p in points]
    ends = [tuple(a+v/SCALE for a,v in zip(p,delta)) for p,delta in zip(starts,displacements)]
    paths = contacts.solve(starts,ends,range(len(points)) if order is None else order,lambda *args:flat)
    positions = [contacts.sample(paths[i],1.)[0] if i in paths else p for i,p in enumerate(ends)]
    return [tuple(c*SCALE for c in p) for p in positions],paths


class ContactTests(unittest.TestCase):
    def test_exact_contact_and_midstep_shot_sample(self):
        p,paths=interval([(-36,25,0),(0,0,0)],[(10,5,0),(0,0,0)])
        self.assertAlmostEqual(p[0][0],-32)
        self.assertAlmostEqual(p[0][1],30)
        self.assertEqual(set(paths),{0})
        for fraction,x in ((.2,-34),(.4,-32),(.8,-32)):
            sample,_=contacts.sample(paths[0],fraction)
            self.assertAlmostEqual(sample[0]*SCALE,x)
            self.assertAlmostEqual(sample[1]*SCALE,25+5*fraction)

    def test_native_velocity_drill_and_step_partition(self):
        # The native velocity probe supplies 150 forward and 24 sideways for 1.125 s.
        for dt,steps in ((.025,45),(.0125,90)):
            pts=[(-75,17,0),(0,0,0)]
            for _ in range(steps):
                pts,_=interval(pts,[(150*dt,24*dt,0),(0,0,0)])
            self.assertLess(abs(pts[0][0]-42.95),4.0)
            self.assertAlmostEqual(pts[0][1],44)

    def test_unsupported_slide_stops_at_contact_and_resumes(self):
        p,_=interval([(-36,25,0),(0,0,0)],[(10,5,0),(0,0,0)],False)
        self.assertAlmostEqual(p[0][0],-32)
        self.assertAlmostEqual(p[0][1],27)
        p,_=interval([p[0],(0,-200,0)],[(10,5,0),(0,0,0)])
        self.assertAlmostEqual(p[0][0],-22)

    def test_moving_opponents_and_follower(self):
        p,_=interval([(-36,0,0),(0,0,0)],[(10,2,0),(-10,-3,0)])
        self.assertAlmostEqual(p[1][0]-p[0][0],32)
        self.assertAlmostEqual(p[0][1],2)
        self.assertAlmostEqual(p[1][1],-3)
        p,_=interval([(-36,0,0),(0,0,0)],[(10,0,0),(3,0,0)])
        self.assertAlmostEqual(p[0][0],-29)
        self.assertAlmostEqual(p[1][0],3)

    def test_five_queue_permutations_and_release(self):
        p=[(-36*(4-i),0,0) for i in range(5)]
        for order in ((0,1,2,3,4),(4,3,2,1,0),(3,2,0,4,1)):
            settled,_=interval(p,[(20,0,0)]*4+[(0,0,0)],order=order)
            for i in range(5):
                self.assertAlmostEqual(settled[i][0],-32*(4-i))
            moved,_=interval(settled,[(4,0,0)]*5,order=order)
            for a,b in zip(settled,moved):
                self.assertAlmostEqual(b[0]-a[0],4)

    def test_tied_corner_starting_overlap_different_floors(self):
        p,_=interval([(-36,-36,0),(0,0,0)],[(10,10,0),(0,0,0)])
        self.assertAlmostEqual(p[0][0],-32)
        self.assertAlmostEqual(p[0][1],-32)
        for height,step in ((72,10),(0,-10)):
            p,_=interval([(-28,0,height),(0,0,0)],[(step,0,0),(0,0,0)])
            self.assertAlmostEqual(p[0][0],-28+step)

    def test_ten_players_crossing(self):
        offsets=[(-90,0),(-55,0),(-20,0),(15,0),(50,0),(0,-100),(0,-65),(0,40),(0,75),(0,110)]
        pts=[(x,y,0) for x,y in offsets]
        delta=[(4,1,0)]*3+[(-4,-1,0)]*2+[(1,4,0)]*2+[(-1,-4,0)]*3
        for _ in range(50):
            pts,_=interval(pts,delta)
            for a,b in itertools.combinations(pts,2):
                self.assertGreaterEqual(max(abs(a[k]-b[k]) for k in (0,1)),32-1e-6)

    def test_seat_slide_rejoins_on_real_floor(self):
        g=SeatGame(10,6403)
        for _ in range(BUY_TICKS):
            g.step({})
        node=212
        g.rails[1:3]=[Rail(node,node,0.,0.),lateral.Offset(node,0,48.,0.)]
        g.coords[1:3]=[s.point() for s in g.rails[1:3]]
        g.units[1]['pos']=g.units[2]['pos']=node
        g.units[1]['yaw']=315.
        start=g.coords[1]
        blocker=g.coords[2]
        target=lateral.Offset(node,2,90.,0.).point()
        positions=[]
        for t in range(14):
            frame=g.step({1:{'action':['move','right',90] if t==0 else ['wait']}})
            positions.extend(row[1] for row in frame['ground_steps'])
            positions.append(g.coords[1])
        self.assertEqual(g.coords[2],blocker)
        self.assertAlmostEqual(math.dist(g.coords[1],target),0.,places=6)
        self.assertTrue(any(p[1]-start[1]-(p[0]-start[0])>2 for p in positions))
        for p in positions:
            self.assertGreaterEqual(max(abs(p[k]-blocker[k]) for k in (0,1)),WIDTH-1e-5)
        self.assertFalse(slide_ground.supported(start,(start[0],start[1],start[2]+20)))

    def test_short_navigation_edges_can_yield_beyond_one_neighbor(self):
        state=Rail(7934,950,0.,0.)
        blocker=(188.18272727272725,580.45,7.29935)
        goal,route=passing_space(state,state.point(),blocker,[blocker])
        self.assertNotEqual(goal,route[state.node])
        self.assertEqual(goal,route[route[state.node]])

    def test_five_seats_at_b_tunnel_hold_and_release(self):
        g=SeatGame(10,6403)
        for _ in range(BUY_TICKS):
            g.step({})
        node=8468
        for i in range(5):
            g.units[i].update(pos=node,yaw=270.)
            g.rails[i]=lateral.Offset(node,0,(i-4)*36.,0.)
            g.coords[i]=g.rails[i].point()
        initial=g.coords[:5]
        g.step({i:{'action':['move','right',180]} for i in range(4)})
        for i in range(4):
            self.assertAlmostEqual((g.coords[i+1][0]-g.coords[i][0])*SCALE,32,places=5)
        self.assertEqual(g.coords[4],initial[4])
        g.step({4:{'action':['move','right',100]}})
        for _ in range(2):
            g.step({})
        self.assertTrue(all((p[0]-q[0])*SCALE>25 for p,q in zip(g.coords[:5],initial)))


if __name__=="__main__":
    unittest.main()
