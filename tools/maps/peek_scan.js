// Probe short off-graph movements with the standing hull in an isolated CS2 server.
import {Instance} from "cs_script/point_script";
const anchors = /*__ANCHORS__*/ [];
const vec=(x,y,z)=>({x,y,z});
const lift=(p,h)=>vec(p.x,p.y,p.z+h);
let pawn, cursor=0;
const trace=(a,b)=>Instance.TracePlayer({start:a,end:b,player:pawn,isDucked:false});
function clear(a,b) {
    const r=trace(a,b);
    return !r.startedInSolid && (!r.didHit || r.fraction>=.9999);
}
function reversible(a,b) {
    if(clear(a,b) && clear(b,a)) return true;
    const z=Math.max(a.z,b.z)+6;
    const up=vec(a.x,a.y,z), across=vec(b.x,b.y,z);
    return clear(a,up) && clear(up,across) && clear(across,b) &&
           clear(b,across) && clear(across,up) && clear(up,a);
}
function offsets(x,y,z,d) {
    const angle=d*Math.PI/8, heights=[];
    let prev=vec(x,y,z);
    for(let step=1;step<=/*__STEPS__*/ 6;step++) {
        // Directions are expressed in radar XY (down the screen is positive Y).
        const p=vec(x+8*step*Math.cos(angle),y-8*step*Math.sin(angle),prev.z);
        const floor=trace(lift(p,6.1),lift(p,-6.1));
        if(floor.startedInSolid || !floor.didHit || floor.normal.z<.70) break;
        p.z=floor.end.z+.125;
        if(Math.abs(p.z-prev.z)>6 || !reversible(prev,p)) break;
        heights.push(Math.round((p.z-z)*16));
        prev=p;
    }
    return heights.join(",");
}
Instance.OnScriptInput("step",()=>{
    if(!pawn) {
        for(let slot=0;slot<64;slot++) {
            const p=Instance.GetPlayerController(slot)?.GetPlayerPawn();
            if(!p || !p.IsValid() || p.GetHealth()<=0) continue;
            p.Teleport({position:vec(8000+slot*100,8000,2000),velocity:vec(0,0,0)});
            pawn=p;
        }
        if(!pawn) return;
    }
    for(let n=0;n<12 && cursor<anchors.length;n++,cursor++) {
        const [id,x,y,z]=anchors[cursor];
        Instance.Msg("PEEK_TRACK "+id+" "+Array.from({length:16},(_,d)=>offsets(x,y,z,d)).join("|")+";");
    }
    if(cursor===anchors.length) { Instance.Msg("PEEK_DONE");cursor++; }
});
