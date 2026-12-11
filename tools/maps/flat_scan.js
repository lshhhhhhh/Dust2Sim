// Certify flat areas in which a player can slide off a navigation line.
import {Instance} from "cs_script/point_script";
const tiles = /*__TILES__*/ [];
const vec=(x,y,z)=>({x,y,z});
let cursor=0, pawn;
function floorAt(x,y,z) {
    const t=Instance.TracePlayer({start:vec(x,y,z+12),end:vec(x,y,z-12),player:pawn,isDucked:false});
    if(t.startedInSolid || !t.didHit || t.normal.z<.99) return null;
    return t.end.z;
}
function measure(i,j,layer) {
    const x=-2476+16*i+8, y=3239-16*j-8, z=16*layer;
    const floor=floorAt(x,y,z);
    if(floor===null) return null;
    const corners=[];
    for(const dy of [8,-8]) for(const dx of [-8,8]) {
        const h=floorAt(x+dx,y+dy,z);
        if(h===null) return null;
        corners.push(h);
    }
    const highest=Math.max(floor,...corners), lowest=Math.min(floor,...corners);
    if(highest-lowest>1 || Math.abs(corners.reduce((a,b)=>a+b,0)/4-floor)>.35) return null;
    // The volume covers the 32-wide body at every XY position in the tile.
    const t=Instance.TraceBox({start:vec(x,y,highest+.25),end:vec(x,y,highest+.375),
        mins:vec(-24,-24,0),maxs:vec(24,24,72),ignorePlayers:true});
    return t.startedInSolid || t.didHit ? null : corners.map(h=>Math.round(h*16)).join("/");
}
Instance.OnScriptInput("step",()=>{
    if(!pawn) {
        for(let s=0;s<64;s++){
            const p=Instance.GetPlayerController(s)?.GetPlayerPawn();
            if(!p || !p.IsValid() || p.GetHealth()<=0) continue;
            p.Teleport({position:vec(8000+s*100,8000,2000),velocity:vec(0,0,0)});
            pawn=p;
        }
        if(!pawn) return;
    }
    if(cursor>=tiles.length) return;
    let begin=cursor, out=[];
    for(let n=0;n<160 && cursor<tiles.length;n++,cursor++) {
        const h=measure(...tiles[cursor]);
        if(h!==null) out.push((cursor-begin)+":"+h);
        if(cursor-begin===19) {
            Instance.Msg("SLIDE_TILE "+begin+" "+(cursor+1)+" ["+out.join(",")+"]");
            begin=cursor+1;
            out=[];
        }
    }
    if(begin<cursor) Instance.Msg("SLIDE_TILE "+begin+" "+cursor+" ["+out.join(",")+"]");
    if(cursor===tiles.length) Instance.Msg("SLIDE_DONE");
});
