// Executed once by the isolated Dust II server to bake standing movement.
import {Instance} from "cs_script/point_script";
const {nodes, links, jumps, rays} = /*__INPUT__*/ {};
const pos=(x,y,z)=>({x,y,z});
const lift=(p,z)=>pos(p.x,p.y,p.z+z);
let standingPawn;
const trace=(a,b)=>Instance.TracePlayer({start:a,end:b,player:standingPawn,isDucked:false});
const offsets=[[0,0]];
for(const radius of [4,8,12]) for(const [x,y] of [[1,0],[-1,0],[0,1],[0,-1],[.707,.707],[-.707,.707],[.707,-.707],[-.707,-.707]])
    offsets.push([x*radius,y*radius]);
const feet=[];
const takeoff=new Set(jumps.flatMap(route=>route.slice(1).map((b,i)=>route[i]+"/"+b)));
const air=new Set(jumps.flatMap(route=>route.slice(1,-1)));
function ground(p) {
    const r=trace(lift(p,18.1),lift(p,-20));
    if(r.startedInSolid || !r.didHit || r.normal.z<.70) return null;
    return pos(p.x,p.y,r.end.z+.125);
}
function clear(a,b) {
    const r=trace(a,b);
    return !r.startedInSolid && (!r.didHit || r.fraction>=.9999);
}
function stance(i) {
    const [x,y,z]=nodes[i];
    if(air.has(i)) return pos(x,y,z);
    for(const [dx,dy] of offsets) {
        const p=ground(pos(x+dx,y+dy,z));
        if(p && Math.abs(p.z-z)<=18.3) return p;
    }
    return null;
}
function walk(i,j) {
    const a=feet[i], b=feet[j];
    if(!a || !b) return false;
    // These four traversals have measured native takeoffs and landings. Their
    // sampled points bound a curved airborne segment, not a linear walk sweep.
    if(takeoff.has(i+"/"+j)) return true;
    const n=Math.max(1,Math.ceil(Math.hypot(b.x-a.x,b.y-a.y)/12));
    let prev=a;
    for(let k=1;k<=n;k++) {
        const t=k/n;
        const x=a.x+(b.x-a.x)*t, y=a.y+(b.y-a.y)*t;
        const up=lift(prev,18);
        const across=pos(x,y,up.z);
        // Trace from the previous support layer. On steps and ledges the true
        // floor need not lie near linear interpolation between the endpoints.
        const support=trace(across,pos(x,y,prev.z-100));
        if(support.startedInSolid || !support.didHit || support.normal.z<.70) return false;
        const next=pos(x,y,support.end.z+.125);
        if(k===n && Math.abs(next.z-b.z)>1) return false;
        if(!clear(prev,next) && (!clear(prev,up) || !clear(up,across) || !clear(across,next))) return false;
        // A long drop may only travel downwards, never grant the reverse climb.
        if(prev.z-next.z>18.25 && b.z>=a.z-18) return false;
        prev=next;
    }
    return true;
}
let index=0;
Instance.OnScriptInput("step",()=>{
    if (!standingPawn) {
        for(let slot=0;slot<64;slot++) {
            const pawn=Instance.GetPlayerController(slot)?.GetPlayerPawn();
            if(!pawn || !pawn.IsValid() || pawn.GetHealth()<=0) continue;
            pawn.Teleport({position:pos(8000+slot*100,8000,2000),velocity:pos(0,0,0)});
            standingPawn=pawn;
        }
        if (!standingPawn) return;
    }
    const total=nodes.length;
    for(let count=0;count<64 && index<2*total;count++,index++) {
        if(index<total) { feet.push(stance(index)); continue; }
        const i=index-total, p=feet[i];
        const legal=links[i].filter(j=>walk(i,j));
        Instance.Msg("DL_NODE "+i+" "+[p?.x??0,p?.y??0,p?.z??0].map(x=>x.toFixed(3)).join(" ")+" "+(p?1:0)+" "+legal.join(","));
    }
    if(index===2*total) {
        for(let i=0;i<rays.length;i++) {
            const [a,b]=rays[i];
            const tr=Instance.TraceLine({start:pos(...a),end:pos(...b),ignorePlayers:true});
            Instance.Msg("DL_RAY "+i+" "+Number(!tr.didHit && !tr.startedInSolid));
        }
        Instance.Msg("DL_SCAN_COMPLETE");
        index++;
    }
});
