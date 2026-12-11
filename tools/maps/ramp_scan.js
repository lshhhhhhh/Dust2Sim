import {Instance} from "cs_script/point_script";
const tiles = /*__TILES__*/ [];
const size = /*__SIZE__*/ 8;
const crease = /*__CREASE__*/ false;
const v = (x,y,z) => ({x,y,z});
let cursor = 0, pawn;

function measure(i,j,layer) {
    const half=size/2, x = -2476+size*i+half, y = 3239-size*j-half, z = 16*layer;
    const down = (px,py) => Instance.TracePlayer({player:pawn,isDucked:false,
        start:v(px,py,z+26),end:v(px,py,z-26)});
    const center = down(x,y);
    if (center.startedInSolid || !center.didHit || center.normal.z < .71) return;
    const corners = [], points = [];
    let highest = center.end.z;
    for (const dy of [half,0,-half]) for (const dx of [-half,0,half]) {
        const t = dx || dy ? down(x+dx,y+dy) : center;
        if (t.startedInSolid || !t.didHit || t.normal.z < .71) return;
        highest = Math.max(highest,t.end.z);
        points.push(v(x+dx,y+dy,t.end.z+.25));
        if (dx && dy) corners.push(Math.round(16*t.end.z));
    }
    for (const [a,m,b] of [[0,1,2],[6,7,8],[0,3,6],[2,5,8],[1,4,7],[3,4,5]]) {
        const tolerance=crease ? .5 : size===8 ? .18 : .25;
        if (Math.abs((points[a].z+points[b].z)/2-points[m].z)>tolerance ||
            Math.abs(points[a].z-points[b].z)>size) return;
    }
    // Reject obstacles above the measured support. Some ramps are playerclip
    // and are visible only to TracePlayer, not the generic box collision mask.
    const sweep = Instance.TraceBox({start:v(x,y,highest+.75),end:v(x,y,highest-.5),
        mins:v(-16-half,-16-half,0),maxs:v(16+half,16+half,72),ignorePlayers:true});
    // Rendered stair geometry can sit below the player's clip ramp. Only a
    // protrusion above the measured standing hull obstructs the occupied volume.
    if (sweep.startedInSolid || (sweep.didHit && sweep.end.z>highest+.2)) return;
    const clear=(a,b)=>{
        const t=Instance.TracePlayer({player:pawn,isDucked:false,start:a,end:b});
        return !t.startedInSolid && (!t.didHit || t.fraction>=.9999);
    };
    // Test the player-specific mask along the tile edges and both diagonals.
    const lines = crease ? [[0,1],[1,2],[3,4],[4,5],[6,7],[7,8],[0,3],[3,6],[1,4],[4,7],[2,5],[5,8],
        [0,4],[1,3],[1,5],[2,4],[3,7],[4,6],[4,8],[5,7]]
        : [[0,2],[2,8],[8,6],[6,0],[0,8],[2,6],[1,7],[3,5]];
    for (const [a,b] of lines) {
        if (!clear(points[a],points[b]) || !clear(points[b],points[a])) return;
    }
    return crease ? points.map(p=>Math.round((p.z-.25)*16)) : corners;
}
Instance.OnScriptInput("step",()=>{
    if (!pawn) {
        for (let i=0;i<64;i++) {
            const p=Instance.GetPlayerController(i)?.GetPlayerPawn();
            if (!p || !p.IsValid() || p.GetHealth()<=0) continue;
            p.Teleport({position:v(8000+i*100,8000,2000),velocity:v(0,0,0)});
            pawn=p;
        }
    }
    if (!pawn || cursor===tiles.length) return;
    for (let batch=0;batch<8 && cursor<tiles.length;batch++) {
        const start=cursor, stop=Math.min(start+(crease?10:20),tiles.length), rows=[];
        for (;cursor<stop;cursor++) {
            const corners=measure(...tiles[cursor]);
            if (corners) rows.push((cursor-start)+":"+corners.join("/"));
        }
        Instance.Msg("RAMP_TILE "+start+" "+cursor+" ["+rows.join(",")+"]");
    }
    if (cursor===tiles.length) Instance.Msg("RAMP_DONE");
});
