"""Create a quiet 5 Hz tape with exact landings for offline smoke sampling."""
import sys,json,argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'native')]
import cs2_map as m
import cover
from game import SMOKE_TICKS
from utility_lineups import LINEUPS
import record_demo

def make(events):
    units=[[*m.XY[n],100,0,n] for team in m.SPAWNS for n in team]
    kit=[[0,'pistol',0,0,0,0,0] for _ in units]
    header=dict(map=m.MAP_NAME,build=m.PACK.build,
                tick_ms=200,navigation=m.navigation_path())
    frames=[]
    for t in range(max(a for a,_ in events)+SMOKE_TICKS+4):
        frames.append(dict(t=t,units=units,kit=kit,shots=[],events=[],site=None,fuse=None,
            smoke=[m.XY[n] for at,n in events if 0<=t-at<SMOKE_TICKS],
            area_events=[dict(node=n,owner=0,pos=m.XY[n],kind='smoke') for at,n in events if at==t]))
    return dict(teams=['SampleA','SampleB'],rounds=[dict(header=header,frames=frames)])

def bake(output, events, server, port):
    tape=make(events)
    output.parent.mkdir(parents=True,exist_ok=True)
    src=output.with_suffix('.data')
    src.write_text(json.dumps(tape,separators=(',',':')),'utf8')
    expected=[dict(tick=at*64//5,node=n,xyz=[round(x,2),round(y,2),round(z+7,2)])
              for at,n in events for x,y,z in [m.world(m.XYZ[n])]]
    output.with_suffix('.plan.json').write_text(json.dumps(expected),'utf8')
    args=argparse.Namespace(replay=src,output=output,round=1,start=0,seconds=None,model=[],port=port,
                       server=server.resolve(),fire_audit=output.with_suffix('.fire.log'))
    record_demo.record(args)
    src.unlink()
def targets():
    # Include recommended aims, every accepted alternate, and the ground
    # substitution actually selected when a throw is directed to a ledge.
    named=set().union(*(r.targets | {r.target} for r in LINEUPS.values() if r.kind=='smoke'))
    if m.MAP == 'inferno':
        return named | set(cover.baked_nodes())
    sites=set(m.ENTRANCES.values())|set(m.SITES.values())|set(m.SMOKE_SPOTS.values())
    # Historic B tunnel, platform, mid and post-plant throws outside the table.
    extra={4854,9743,9031,1627,9540,9545,889,1420,8468,5202,9943,9276,
           10088,9532,7935,9898,9634,4769,5076,9479,9654}
    # Retain measured volumes for previous replays and short direct throws.
    archived=set(json.loads((ROOT/'tools/maps/dust2_smoke_anchors.json').read_bytes()))
    return archived|named|{m.smoke_landing(n) for n in named}|sites|extra|set(m.NAV.get("short_smoke_landings",{}).values())

def spread(nodes):
    # Interleave sites so neighbouring grenades don't bloom together.
    pool=set(nodes)
    ordered=[]
    while pool:
        recent=ordered[-9:]
        nxt=max(sorted(pool),key=lambda n:min((sum((x-y)**2 for x,y in zip(m.XYZ[n],m.XYZ[b]))
                                                   for b in recent),default=0))
        pool.remove(nxt)
        ordered.append(nxt)
    return ordered

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path,help='Directory for DEMs, expected points and recording reports')
    parser.add_argument('--server',type=Path,default=record_demo.DEFAULT_SERVER)
    parser.add_argument('--port',type=int,default=27481)
    parser.add_argument('--nodes',nargs='+',type=int)
    parser.add_argument('--batch',type=int,default=180)
    parser.add_argument('--part',type=int)
    args=parser.parse_args()
    points=spread(args.nodes or targets())
    print(m.MAP,len(points),'landings',flush=True)
    for part,start in enumerate(range(0,len(points),args.batch)):
        if args.part is not None and part!=args.part:continue
        events=[(10+3*i,n) for i,n in enumerate(points[start:start+args.batch])]
        bake(args.output/f'{m.MAP}-{part:02}.dem',events,args.server,args.port)
