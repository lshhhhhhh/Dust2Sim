"""The reconstructed camera must not change the shot, victim, timer or health."""
import copy
import unittest
from record_demo import stage_lateral_misses, stage_round


def tape(n=20):
    frames=[dict(p=[[0,0,0,0,0,100] for _ in range(10)], guns=["weapon_awp"]*10,
                 health=[],fire=[]) for _ in range(n)]
    for frame in frames:
        frame["p"][7][0]=1000
    frames[0].update(scopeCommands=[[40,1,True]],scopeShots=[[100,1,True],[193,1,True]],scopeSource="presentation")
    for j,k in [(7,100),(15,193)]:
        frames[j]["fire"]=[[k,1,5,"weapon_awp",7,False,[1000,0,55]]]
    return frames


class Lateral(unittest.TestCase):
    def test_default_staging_single_awp_miss(self):
        frames=[]
        for t in range(9):
            units=[[0,0,100,0,0] for _ in range(10)]
            units[7][0]=230
            frames.append(dict(t=t,site=None,fuse=None,units=units,shots=[],shot_offsets_ms=[],
                               shot_health=[],aim=[[0,0,None] for _ in units],
                               kit=[[800,"awp" if seat==1 else "rifle",5,0,0,0,0] for seat in range(10)]))
        frames[-1].update(shots=[[1,7,[0,0],[230,0],False]],shot_offsets_ms=[160])
        for frame in frames:
            frame["ground_z"]=[0.0]*10
            frame["ground_steps"]=[[[x,y,0.] for x,y,*_ in frame["units"]] for _ in range(7)]
        header=dict(rules_revision="1.4.0",rules_version=12,tick_ms=200,build=2000950,
                    movement={"replay_sample_ms":25},aim_turn_deg_per_tick=60)
        data=dict(teams=["One","Two"],rounds=[dict(header=header,frames=frames)])
        raw=copy.deepcopy(data)
        clip=stage_round(data,1,0,None,{})[0]
        self.assertEqual(raw,data)
        self.assertEqual(clip[0]["scopeCommands"][0],[89,1,True])
        self.assertEqual(clip[0]["lateralAwp"],[[100,1,-30,"side",11]])

    def test_preserve_records(self):
        f=tape()
        orig=copy.deepcopy(f)
        plans=stage_lateral_misses(f)
        self.assertEqual([row[0] for row in plans],[100,193])
        self.assertGreater(plans[0][2]*plans[1][2],0)
        self.assertLess(abs(plans[1][2]),abs(plans[0][2]))
        self.assertEqual(f[0]["scopeCommands"],[[89,1,True],[181,1,False],[184,1,True]])
        self.assertEqual([p[4] for p in plans],[11,9])
        staged=copy.deepcopy(f)
        self.assertEqual(stage_lateral_misses(f),plans)
        self.assertEqual(f,staged)
        for old,new in zip(orig,f):
            for key in ("health","fire","p","guns"):
                self.assertEqual(old[key],new[key])

    def test_hits_keep_their_normal_acquisition(self):
        f=tape()
        f[7]["fire"][0][5]=True
        plans=stage_lateral_misses(f)
        self.assertEqual(plans[0][4],11)
        self.assertEqual(f[0]["scopeCommands"][0],[40,1,True])
        self.assertEqual(f[0]["scopeCommands"][-2:],[[179,1,False],[182,1,True]])
        f=tape()
        f[15]["fire"][0][5]=True
        stage_lateral_misses(f)
        self.assertEqual(f[0]["scopeCommands"][-2:],[[164,1,False],[167,1,True]])

    def test_respect_intervening_camera_and_weapon_changes(self):
        for changed in ("scope","gun"):
            with self.subTest(changed):
                f=tape()
                if changed=="scope":
                    f[0]["scopeCommands"].extend([[123,1,False],[153,1,True]])
                else:
                    f[11]["guns"][1]="weapon_knife"
                plans=stage_lateral_misses(f)
                if changed=="scope":
                    self.assertEqual(f[0]["scopeCommands"],[[89,1,True],[123,1,False],[182,1,True]])
                    self.assertEqual(plans[1][4],11)
                else:
                    self.assertEqual(f[0]["scopeCommands"],[[89,1,True]])
                    self.assertEqual(len(plans[1]),4)

    def test_rounded_or_delayed_followup_and_first_frame(self):
        for t,lead in [(192,9),(193,9),(235,11)]:
            with self.subTest(t=t):
                f=tape()
                f[0]["scopeShots"][1][0]=t
                shot=f[15]["fire"].pop()
                shot[0]=t
                f[t*5//64]["fire"].append(shot)
                plans=stage_lateral_misses(f)
                self.assertEqual(plans[1][4],lead)
                self.assertLess(f[0]["scopeCommands"][-2][0],192)
                self.assertEqual(f[0]["scopeCommands"][-1],[t-lead,1,True])
        f=tape()
        f[0]["scopeCommands"]=[[-16,1,True]]
        f[0]["scopeShots"]=[[0,1,True]]
        f[0]["fire"]=[[0,1,3,"weapon_awp",7,False,[1000,0,55]]]
        f[7]["fire"]=f[15]["fire"]=[]
        self.assertEqual(stage_lateral_misses(f)[0][:2],[0,1])
        self.assertEqual(f[0]["scopeCommands"],[[-16,1,True]])

    def test_two_hits_then_two_misses_then_hit(self):
        f=tape(38)
        f[0].update(scopeCommands=[[7,1,True]],scopeShots=[])
        for frame in f:
            frame["fire"]=[]
            frame["p"][1][4]=.1
        for t,hit in [(89,True),(182,True),(275,False),(368,False),(461,True)]:
            f[0]["scopeShots"].append([t,1,True])
            f[t*5//64]["fire"].append([t,1,5,"weapon_awp",7,hit,[1000,0,55]])
        stage_lateral_misses(f)
        self.assertEqual([c[0] for c in f[0]["scopeCommands"] if c[2]],
                         [7,156,264,359,435])

    def test_close_duel_keeps_quick_zoom_and_limits_travel(self):
        f=tape()
        f[7]["fire"][0][6][0]=f[7]["p"][7][0]=85
        f[6]["p"][7][0]=85
        self.assertEqual(stage_lateral_misses(f)[0],[100,1,-20,"side",11])

    def test_do_not_retime_explicit_zoom(self):
        f=tape()
        f[0]["scopeSource"]="explicit"
        f[6]["p"][7][1]=-25
        f[14]["p"][7][1]=25
        plans=stage_lateral_misses(f)
        self.assertLess(plans[0][2],0)
        self.assertGreater(plans[1][2],0)
        self.assertEqual(f[0]["scopeCommands"],[[40,1,True]])

    def test_leave_unscoped_friendly_and_collateral_alone(self):
        for change in ("friend","hit","other","unscoped","collateral","blind","coincident"):
            with self.subTest(change):
                f=tape()
                shot=f[7]["fire"][0]
                if change=="friend":shot[4]=3
                if change=="hit":shot[5]=True
                if change=="other":shot[3]="weapon_m4a1"
                if change=="unscoped":f[0]["scopeShots"][0][2]=False
                if change=="collateral":f[8]["health"].append([100,8,1,75])
                if change=="blind":shot[6][1]=112
                if change=="coincident":shot[6][0]=f[7]["p"][7][0]=0
                self.assertEqual([row[0] for row in stage_lateral_misses(f)],[193])


if __name__=="__main__":
    unittest.main()
