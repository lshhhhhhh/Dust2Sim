import { Instance, CSGrenadeType } from "cs_script/point_script";

const frames = /*__FRAMES__*/[];
const models = /*__MODELS__*/[];
const finishes = /*__FINISHES__*/[];
const players = [];
const pathGaps = new Map();
function finishPathGap(seat,end) {
    const gap=pathGaps.get(seat);
    if (!gap) return;
    if (end-gap.start>=6)
        Instance.Msg("DUST_PATH_GAP "+[seat,gap.start,end,Math.round(gap.xy),Math.round(gap.z)].join(" "));
    pathGaps.delete(seat);
}
const jumpTracks=Array.from({length:10},()=>[]);
for (const [tick,seat,,,end,,,steering,,groundBuffer] of [...(frames[0].jumpCommands || []),...(frames[0].jumpResumes || [])])
    jumpTracks[seat].push([tick,end,steering,groundBuffer]);
const sprayPull = new Map();
Instance.OnScriptInput("spray",({activator,caller})=>{
    if (activator && caller) sprayPull.set(activator,caller.GetAbsOrigin());
});
const timedHealth = new Map();
for (const frame of frames) {
    for (const [tick,victim,shooter,hp] of frame.health || []) {
        if (!timedHealth.has(tick)) timedHealth.set(tick,[]);
        timedHealth.get(tick).push([victim,shooter,hp]);
    }
}
let elapsed = 0, last = -1, active = false;
let cameraPawn;
Instance.OnScriptInput("rig",({activator})=>{
    cameraPawn=activator;
    cameraPawn.DestroyWeapons();
    Instance.Msg("DUST_CAMERA_READY");
});
const vec = (x,y,z) => ({x,y,z});
const mix = (a,b,t) => a+(b-a)*t;
const angle = (a,b,t) => a+(((b-a+540)%360)-180)*t;

// A staged turn only changes the time along the existing signed camera arc.
function turnProgress(profile, ms) {
    const {curve,duration}=profile;
    if (ms<=0) return 0;
    if (ms>=duration) return 1;
    const t=ms/duration*(curve.length-1);
    const k=Math.floor(t);
    return mix(curve[k],curve[k+1],t-k);
}

// Smooth the recorded 5 Hz walking gaze on the 64 Hz demo clock. The judge's
// end bearings already include the movement of the player relative to the mark.
// Re-aiming at the NAV cell each engine tick can diverge from those bearings
// and snap back at the next referee sample. Keep shot acquisition separate.
function walkingLook(prev, current, next, u) {
    const [yaw,delta,,pitch,endPitch] = current;
    const b0=(1-u)**3/6, b3=u**3/6;
    const b2=(-3*u**3+3*u*u+3*u+1)/6;
    // Cubic B-spline on unwrapped local angles. Extend the first/last tangent
    // to meet the exact recorded direction at boundaries with other actions.
    const prevDelta=prev?.[5] ? prev[1] : delta;
    const nextDelta=next?.[5] ? next[1] : delta;
    const rise=endPitch-pitch;
    const prevRise=prev?.[5] ? prev[4]-prev[3] : rise;
    const nextRise=next?.[5] ? next[4]-next[3] : rise;
    return {yaw:yaw-b0*prevDelta+b2*delta+b3*(delta+nextDelta),
            pitch:pitch-b0*prevRise+b2*rise+b3*(rise+nextRise),roll:0};
}

// SourceTV fires from the command view. Only reconcile that view around archived
// shots; between engagements the judge's pre-aim and the native movement still run.
const shotTracks = Array.from({length:10},()=>[]);
const hitGroups = Array.from({length:10},()=>new Map());
for (const f of frames) for (const [tick,seat,,group] of f.hitgroups || []) hitGroups[seat].set(tick,group);
for (const f of frames) for (const shot of f.fire || []) shotTracks[shot[1]].push(shot);
const cursors = Array(10).fill(0);
const lastShotPoint = Array(10).fill(null);
let sightTick = 0;
let resumeAir = true;
const settle = 5;
// Pooled median lateral errors (HU) from 14 same-side misses, t-16 through t-1.
// Use only the closing phase. Dips followed by a wider miss in the pooled
// samples must not make a single player drag the reticle off the target.
const awpProfile=[27.9,28.1,24.8,21.5,19.1,16.8,16.9,15.7,15.6,17.3,17.0,16.4,16.2,17.4,18.2,18.5];
const awpClose=awpProfile.map((_,i)=>Math.min(...awpProfile.slice(0,i+1)));
const lateralAwp=Array.from({length:10},()=>new Map());
for (const [tick,id,offset,kind,quick] of frames[0]?.lateralAwp || [])
    lateralAwp[id].set(tick,{offset,kind,quick});
const unscopedAwp=Array.from({length:10},()=>new Set());
for (const [tick,id,on] of frames[0]?.scopeShots || []) if (!on) unscopedAwp[id].add(tick);
const bodySamples=[[0,-12],[0,-25],[0,-7],[0,-3],[0,0],[-6,-9],[6,-9],[0,-38],
                   [-8,-20],[8,-20],[0,4],[-5,1],[5,1],[-7,-44],[7,-44],[0,-54]];
const neutralHand=[0,0];
const smooth=u=>u*u*(3-2*u);

// Last moving part of a same-side pro miss (HU, t-9 to fire). The trigger
// cuts the pull short; avoid the hold at the end of the pooled profile.
const awpRush=[20.7,20.4,19.9,18.9,17.5,16.1,14.9,13.5,11.5,10.2];
function awpRemaining(lead,quick) {
    if (quick) {
        if (lead>=quick) return 1;
        if (lead<=0) return 0;
        const last=awpRush.length-1, t=last*(1-lead/quick), i=Math.floor(t);
        const gap=mix(awpRush[i],awpRush[i+1],t-i);
        return (gap-awpRush[last])/(awpRush[0]-awpRush[last]);
    }
    // Spread the sampled pull over the whole zoom, leaving the final
    // few ticks to the native bullet check. Zero is the shot, not centre.
    const t=Math.max(0,Math.min(8,(24-lead)*8/20));
    const i=Math.floor(t);
    const gap=mix(awpClose[i],awpClose[i+1],t-i);
    return (gap-awpClose[8])/(awpClose[0]-awpClose[8]);
}

function awpApproach(base,eye,shot,miss,carry,lead,age) {
    const [x,y]=shot[6], dx=x-eye.x, dy=y-eye.y;
    const d=Math.max(1,Math.hypot(dx,dy)), centre=Math.atan2(dy,dx)*180/Math.PI;
    const offset=miss?.offset || 0;
    const remaining=awpRemaining(lead,miss?.quick);
    if (carry) {
        // Preserve the actual previous ray throughout the bolt animation.
        // Recover once, toward the next shot, even when that shot will hit.
        const from=Math.atan2(carry.y-eye.y,carry.x-eye.x)*180/Math.PI;
        const to=centre+Math.atan2(offset,d)*180/Math.PI;
        // After several misses the planned bearings can converge. Leave
        // room for another pull during the bolt cycle, before the next zoom.
        const separation=Math.abs((from-to+540)%360-180);
        const extra=miss?.quick ? Math.max(0,Math.atan2(9,d)*180/Math.PI-separation) : 0;
        const start=from+Math.sign(offset)*extra*smooth(Math.min(1,age/32));
        return angle(start,to,1-remaining);
    }
    const profile=miss.quick ? awpRush : awpProfile;
    // At short range keep the opening sweep within about five degrees.
    const travel=Math.min(.09*d,Math.abs(offset)*(profile[0]/profile[profile.length-1]-1));
    const width=offset+Math.sign(offset)*remaining*travel;
    const error=Math.atan2(width,d)*180/Math.PI;
    // The 5 Hz gaze can re-centre exactly on a target midway through zoom.
    // For a held target use the shot plane instead of adding to that snap.
    // Keep the judge's live tracking for moving or still-unacquired targets.
    const gap=Math.abs((centre-base.yaw+540)%360-180);
    const lock=miss.kind==='side' ? smooth(Math.max(0,Math.min(1,(5-gap)/2))) : 0;
    const yaw=angle(base.yaw,centre,lock)+error;
    const ready=smooth(Math.min(1,(60-lead)/24,(age-settle)/16));
    return angle(base.yaw,yaw,ready);
}

// Mouse input trails the native impulse, meets the next shot, then releases.
// Both components are measured in the rehearsal of this exact weapon sequence.
Instance.OnScriptInput("pistol_view",({activator,caller})=>{
    if (!activator || !caller) return;
    const seat=players.indexOf(activator);
    if (seat<0) return;
    const change=caller.GetAbsOrigin();
    const next=shotTracks[seat][cursors[seat]];
    // Reuse the same easing and release as the measured two-pass camera.
    if (next && next[3]==="weapon_deagle" && next[0]===Math.round(change.z))
        next[7]=[change.x,change.y];
});

function recoilHand(prev,next,age,lead) {
    const from=prev?.[7] || neutralHand, to=next?.[7] || neutralHand;
    if (lead===0) return to;
    if (prev && next && prev[3]===next[3] && age+lead<=16) {
        const u=smooth(Math.max(0,age-1)/Math.max(1,age+lead-1));
        return [mix(from[0],to[0],u),mix(from[1],to[1],u)];
    }
    const release=1-smooth(Math.min(1,Math.max(0,age-2)/14));
    const acquire=smooth(Math.max(0,1-lead/5));
    return [from[0]*release+to[0]*acquire,from[1]*release+to[1]*acquire];
}

function traceShot(pawn, eye, point) {
    const data=pawn.GetActiveWeapon()?.GetData();
    if (!data) return [];
    const dx=point.x-eye.x, dy=point.y-eye.y, dz=point.z-eye.z;
    const scale=data.GetRange()/(Math.hypot(dx,dy,dz)||1);
    return Instance.TraceBullet({start:eye,end:vec(eye.x+dx*scale,eye.y+dy*scale,eye.z+dz*scale),
        shooter:pawn,damage:data.GetDamage(),rangeModifier:data.GetRangeModifier(),penetration:data.GetPenetration()});
}

function shotPoint(shot, pawn, eye) {
    const [,seat,,,targetId,hit,cell]=shot;
    const target=players[targetId];
    const body=hit && target?.IsValid() && target.GetHealth()>0;
    const at=body ? target.GetEyePosition() : vec(...cell);
    const dx=at.x-eye.x, dy=at.y-eye.y, len=Math.hypot(dx,dy) || 1;
    const teammate = !hit && Math.floor(seat/5) === Math.floor(targetId/5) && target?.IsValid?.()
        ? target.GetEyePosition() : null;
    // The recorded aim point can be the distant enemy behind a near teammate.
    // Search miss offsets in the blocker's plane, then project them onto that point.
    const scale = teammate ? Math.max(1,len/Math.max(1,Math.hypot(teammate.x-eye.x,teammate.y-eye.y))) : 1;
    const point=(side,z)=>vec(at.x-dy/len*side*scale,at.y+dx/len*side*scale,at.z+z*scale);
    if (body) {
        const group=hitGroups[seat].get(shot[0]);
        if (group !== undefined) {
            // Sample from the current pose and ask the engine which hitbox the ray enters.
            // The production pass independently checks the actual bullet damage callback.
            const heights=group===1 ? [1,3,0,5,-2,-4,7] : [-12,-22,-32,-40,-50,-6,-18,-28,-36,-44,-55,1];
            const sides=group===1 ? [0,-2,2,-4,4] : [0,-5,5,-10,10,-15,15];
            for (const z of heights) for (const side of sides) {
                const end=point(side,z);
                const first=traceShot(pawn,eye,end).find(r=>players.includes(r.hitEntity));
                if (first?.hitEntity===target && first.hitGroup===group) return end;
            }
            // If the requested body part is hidden in the animated pose,
            // fall through to visible body samples. Still audit the original group.
        }
        // A floor sample can be inside a stair, or the body may be partly behind a box.
        // Check the live model against the live map before choosing a visible point.
        const visible=end=>Instance.TraceLine({start:eye,end,ignoreEntity:pawn,traceHitboxes:true}).hitEntity===target;
        let exposed;
        for (const [side,z] of bodySamples) {
            const end=point(side,z);
            if (!visible(end)) continue;
            exposed ??= end;
            // A ray tangent to a ledge can change sides between the trace and
            // the engine shot. Prefer a point inside the exposed silhouette.
            if ([[-3,0],[3,0],[0,-4],[0,4]].every(([ds,dz])=>visible(point(side+ds,z+dz)))) return end;
        }
        if (exposed) return exposed;
        for (const [side,z] of bodySamples) {
            const end=point(side,z);
            if (traceShot(pawn,eye,end).some(r=>r.hitEntity===target)) return end;
        }
        return point(0,-12);
    }
    if (hit) return at;
    // A recorded miss has an aim cell but no impact pixel. Keep that bearing
    // if the native ray is already clear. An under-compensated shot can pass
    // just above a silhouette without the observer snapping to the next player.
    // A ray tangent to a moving hitbox can be clear at camera evaluation and hit
    // one simulation step later. Leave clearance around the candidate in its plane.
    const clear=(side,z)=>[[0,0],[0,-5],[0,5],[-5,0],[5,0]].every(([ds,dz])=>{
        const end=point(side+ds,z+dz);
        // TraceBullet can omit a friendly blocker at point-blank range. Leave
        // space around that pawn on the recorded miss between friendly hits.
        if (teammate) {
            const dx=end.x-eye.x, dy=end.y-eye.y;
            const t=((teammate.x-eye.x)*dx+(teammate.y-eye.y)*dy)/(dx*dx+dy*dy || 1);
            const height=eye.z+(end.z-eye.z)*t-teammate.z;
            if (t>0 && height>-76 && height<14 &&
                Math.hypot(eye.x+dx*t-teammate.x,eye.y+dy*t-teammate.y)<24) return false;
        }
        return !traceShot(pawn,eye,end).some(r=>players.includes(r.hitEntity));
    });
    const offset=lateralAwp[seat].get(shot[0])?.offset;
    if (offset && !teammate) {
        for (const sign of [Math.sign(offset),-Math.sign(offset)]) {
            for (const width of [Math.abs(offset),28,34,42,54,70]) {
                if (clear(sign*width,0)) return point(sign*width,0);
            }
        }
        // In a crowd both sides may be obstructed. Keep searching with
        // the standard clearance checks rather than abort the entire DEM.
    }
    for (const z of [0,4,8,12,16,20,24]) {
        if (clear(0,z)) return point(0,z);
    }
    const sign=(seat+targetId)%2 ? 1 : -1;
    for (const radius of [4,8,12,16,24,32,48,70]) {
        for (const [s,z] of [[sign*radius,0],[-sign*radius,0],[0,-radius],[0,radius]]) {
            if (clear(s,z)) return point(s,z);
        }
    }
    return point(sign*70,0);
}

Instance.OnScriptInput("sightline",()=>{
    const tick=sightTick++;
    // Aim and move on the bullet's tick. Referee damage is committed one tick
    // later so CS2 can register contact with a still-living target.
    const index=Math.min(frames.length-1,Math.floor((tick+.5)*5/64));
    place(index,Math.max(0,Math.min(1,tick*5/64-index)));
    for (let i=0;i<players.length;i++) {
        const pawn=players[i], track=shotTracks[i];
        if (!track.length || pawn.GetHealth()<=0) continue;
        while (cursors[i]<track.length && track[cursors[i]][0]<tick) cursors[i]++;
        const prev=track[cursors[i]-1], next=track[cursors[i]];
        const age=prev ? tick-prev[0] : Infinity, lead=next ? next[0]-tick : Infinity;
        const hand=recoilHand(prev,next,age,lead);
        const gun=frames[index]?.guns?.[i];
        const holdingAwp=!gun || gun==="weapon_awp";
        const plan=holdingAwp && next && lateralAwp[i].get(next[0]);
        const miss=lead<=60 && age>settle && plan;
        const carry=age+lead<=100 && holdingAwp && lateralAwp[i].get(prev[0])?.kind==="side"
            && !unscopedAwp[i].has(next[0])
            && next[3]==="weapon_awp" && (next[5] || lateralAwp[i].get(next[0])?.kind==="side")
            && prev[4]===next[4] && Math.hypot(prev[6][0]-next[6][0],prev[6][1]-next[6][1])<8
            && lastShotPoint[i];
        const aiming=Math.min(age,lead)<settle || age+lead<=2*settle;
        if (!miss && !carry && !aiming && !hand[0] && !hand[1]) continue;
        const eye=pawn.GetEyePosition(), base=pawn.GetEyeAngles();
        const direction=shot=>{
            const p=shot===prev && lastShotPoint[i] ? lastShotPoint[i] : shotPoint(shot,pawn,eye);
            if (shot[0]===tick) lastShotPoint[i]=p;
            return {pitch:-Math.atan2(p.z-eye.z,Math.hypot(p.x-eye.x,p.y-eye.y))*180/Math.PI,
                    yaw:Math.atan2(p.y-eye.y,p.x-eye.x)*180/Math.PI};
        };
        const blend=(a,b,u)=>({pitch:mix(a.pitch,b.pitch,u),yaw:angle(a.yaw,b.yaw,u),roll:0});
        let look;
        if ((miss || carry) && lead>0) {
            const aimed={pitch:base.pitch,yaw:awpApproach(base,eye,next,plan,carry,lead,age),roll:0};
            look=aimed;
            if (lead<settle) {
                const actual=direction(next), u=smooth(1-lead/settle);
                look=blend(aimed,actual,u);
                if (miss?.quick) {
                    // Only blend in the trace's correction to the planned
                    // endpoint. Blending the entire view brakes before fire.
                    const end=awpApproach(base,eye,next,miss,carry,0,age);
                    look.yaw=aimed.yaw+(angle(end,actual.yaw,u)-end);
                }
            }
        } else if (!aiming) {
            look={pitch:base.pitch,yaw:base.yaw,roll:0};
        } else if (lead===0) {
            look={...direction(next),roll:0};
        } else if (prev && next && age+lead<=2*settle) {
            look=blend(direction(prev),direction(next),age/(age+lead));
        } else {
            const distance=Math.min(age,lead), weight=1-distance/settle;
            look=blend(base,direction(lead<=age ? next : prev),weight*weight*(3-2*weight));
        }
        pawn.SetEyeAngles({pitch:Math.max(-89,Math.min(89,look.pitch+hand[0])),yaw:look.yaw+hand[1],roll:0});
    }
});

// Source 2 registers the USP-S under its base pistol entity. Check the model
// as well, so we never put the suppressed finish on a legacy P2000.
function matchesGun(gun, name) {
    const id = gun?.GetClassName();
    return id === name || (name === "weapon_usp_silencer" && id === "weapon_hkp2000"
        && gun.GetModelName().includes("usp"));
}

function recordedLoadout(tape, index, seat) {
    // Switch commands start at the previous decision. Pickups only happen
    // on arrival at the weapon, one movement interval later.
    const current = tape[index], next = tape[index+1];
    if (!current.fire || !next || next.pickups?.includes(seat)) return current;
    return next;
}

function equipRecordedGun(pawn, name) {
    if (matchesGun(pawn.GetActiveWeapon(), name)) return;
    const carried = pawn.FindWeapon(name);
    if (carried) {
        pawn.SwitchToWeapon(carried);
    } else {
        pawn.DestroyWeapons();
        pawn.GiveNamedItem(name, true);
    }
}

const utilityHands = new Set();
for (const [index,cue] of (frames[0]?.utility || []).entries()) {
    if (cue.kind !== "fire" || !cue.landed || cue.until <= Math.max(0,cue.end)) continue;
    Instance.OnScriptInput("ignite_"+index,({activator})=>{
        const [,x,y,z] = cue.path[cue.path.length-1];
        const grenade = Instance.SpawnGrenadeProjectile({
            type: cue.owner < 5 ? CSGrenadeType.MOLOTOV : CSGrenadeType.INCENDIARY,
            thrower:activator, position:vec(x,y,z), velocity:vec(0,0,0)
        });
        grenade.Detonate();
    });
}
for (const [kind,weapon] of Object.entries({he:"hegrenade",flash:"flashbang",smoke:"smokegrenade",fire:"molotov",inc:"incgrenade"})) {
    Instance.OnScriptInput("draw_"+kind,({activator:p})=>{
        const seat=players.indexOf(p);
        if (seat<0 || p.GetHealth()<=0) return;
        utilityHands.add(seat);
        const name="weapon_"+weapon;
        if (!p.FindWeapon(name)) p.GiveNamedItem(name,true);
        const held=p.FindWeapon(name);
        if (held) p.SwitchToWeapon(held);
    });
}
Instance.OnScriptInput("holster_utility",({activator:p})=>{
    const seat=players.indexOf(p);
    if (seat<0) return;
    utilityHands.delete(seat);
    if (p.GetHealth()<=0) return;
    const name=frames[Math.max(0,last)].guns[seat];
    equipRecordedGun(p,name);
    applyFinish(p,seat,name);
});

function applyRecordedHit(pawn,src,hp,gun,damageTypes) {
    const before=pawn.GetHealth();
    if (hp>=before) return;
    // The referee already applied armor and hitgroup modifiers. Keep engine reactions and preserve the verdict.
    const damageFlags=32|64|(hp>0 ? 8 : 16);
    pawn.TakeDamage({damage:before-hp,damageFlags,attacker:src,inflictor:src,weapon:gun,damageTypes});
    if (hp>0 && pawn.GetHealth()>0 && pawn.GetHealth()!==hp) pawn.SetHealth(hp);
}

function applyFinish(pawn, seat, name) {
    const model = finishes[finishes.length === 10 ? seat : Math.floor(seat/5)]?.[name];
    if (!model) return;
    const gun = pawn.GetActiveWeapon();
    if (matchesGun(gun, name) && gun.GetModelName() !== model) {
        gun.SetModel(model);
        Instance.Msg("DUST_FINISH "+seat+" "+gun.GetModelName());
    }
}

// Velocity-driven replay pawns can stick against a legal stair riser. Use the
// same up/across/down standing-hull sweep as the referee, one native tick at a
// time, and require actual walkable support before moving onto the next tread.
function stepOnSupport(pawn,pos,velocity) {
    if (Math.abs(velocity.z)>12) return null;
    const dx=velocity.x/64, dy=velocity.y/64;
    if (Math.hypot(dx,dy)<.1 || Math.hypot(dx,dy)>8) return null;
    const sweep=(start,end)=>Instance.TracePlayer({start,end,player:pawn,isDucked:false});
    const direct=sweep(pos,vec(pos.x+dx,pos.y+dy,pos.z));
    if (direct.startedInSolid || !direct.didHit || direct.normal.z>=.7) return null;
    const up=vec(pos.x,pos.y,pos.z+18);
    const across=vec(up.x+dx,up.y+dy,up.z);
    for (const tr of [sweep(pos,up),sweep(up,across)]) {
        if (tr.startedInSolid || tr.didHit) return null;
    }
    const down=sweep(across,vec(across.x,across.y,pos.z-2));
    if (!down.didHit || down.startedInSolid || down.normal.z<.7 || players.includes(down.hitEntity)) return null;
    const rise=down.end.z+.125-pos.z;
    return rise>.25 && rise<=18.01 ? vec(across.x,across.y,pos.z+rise) : null;
}

function place(index,fraction,initial=false) {
    if(cameraPawn && frames[index].rig){
        const next=frames[Math.min(index+1,frames.length-1)];
        const a=frames[index].rig,b=next.rigCut ? a : next.rig;
        const p=a.map((value,i)=>i===4 ? angle(value,b[i],fraction) : mix(value,b[i],fraction));
        cameraPawn.Teleport({position:vec(p[0],p[1],p[2]-64),velocity:vec(0,0,0)});
        cameraPawn.SetEyeAngles({pitch:p[3],yaw:p[4],roll:0});
    }
    const now=frames[index].p, next=frames[Math.min(index+1,frames.length-1)].p;
    for (let i=0;i<10;i++) {
        const a=now[i],b=next[i],p=players[i];
        const tick=frames[0].fire ? sightTick-1 : elapsed;
        if (!a[5] || !p.IsValid() || p.GetHealth()<=0) {
            finishPathGap(i,tick);
            continue;
        }
        const mid=frames[index].groundMid?.[i];
        const path=frames[index].sampledPaths?.[i], steps=frames[index].groundSteps;
        const segments=path ? path.length+1 : steps ? steps.length+1 : mid ? 2 : 1;
        const section=Math.min(segments-1,Math.floor(fraction*segments));
        const origin=section===0 ? a : path ? path[section-1] : steps ? steps[section-1][i] : mid;
        const dest=section===segments-1 ? b : path ? path[section] : steps ? steps[section][i] : mid;
        const progress=fraction*segments-section;
        const location=vec(mix(origin[0],dest[0],progress),mix(origin[1],dest[1],progress),mix(origin[2],dest[2],progress));
        let look={pitch:mix(a[3],b[3],fraction),yaw:angle(a[4],b[4],fraction),roll:0};
        if (frames[0].camera) {
            const segment=frames[index].camera || frames[Math.max(0,index-1)].camera;
            const [startYaw,delta,turnMs,fromPitch,toPitch,focus]=segment[i];
            const progress = frames[index].proTurns?.includes(i)
                ? turnProgress(frames[0].turnProfile,fraction*200)
                : frames[index].camera && turnMs>0 ? Math.min(1,fraction*200/turnMs) : 1;
            look={pitch:mix(fromPitch,toPitch,progress),yaw:startYaw+delta*progress,roll:0};
            if (focus && frames[index].camera) {
                look=walkingLook(frames[index-1]?.camera?.[i],segment[i],frames[index+1]?.camera?.[i],fraction);
            }
        }
        if (initial) {
            p.Teleport({position:location,angles:{pitch:0,yaw:look.yaw,roll:0},velocity:vec(0,0,0)});
        } else {
            // Let player physics cover the distance between the 5 Hz samples.
            // Preserving ground contact lets the stock animation graph stride on slopes.
            const pos=p.GetAbsOrigin();
            const dx=location.x-pos.x, dy=location.y-pos.y;
            // Drop links contain intermediate nav heights inside the side of a crate.
            // Stay on the actual ledge until the hull clears it, then let Source
            // gravity and ground collision resolve the entire fall.
            const jumping=frames[index].jumping?.includes(i);
            const distance=Math.hypot(dx,dy);
            const below=location.z-pos.z;
            if (!jumping && (distance>32 || below>24)) {
                const gap=pathGaps.get(i) || {start:tick,xy:0,z:0};
                gap.xy=Math.max(gap.xy,distance);
                gap.z=Math.max(gap.z,below);
                pathGaps.set(i,gap);
            } else finishPathGap(i,tick);
            const samplesPerSecond=5*segments;
            const vx=(dest[0]-origin[0])*samplesPerSecond, vy=(dest[1]-origin[1])*samplesPerSecond;
            const moving=vx !== 0 || vy !== 0;
            const plant=!moving && frames[index].footPlant?.includes(i);
            if (plant && tick%16===0 && index>=2 && frames[index-2].footPlant?.includes(i)
                && !jumping && !frames[index-1].jumping?.includes(i)) {
                Instance.Msg("DUST_FOOT_PLANT "+[i,tick,distance.toFixed(2),below.toFixed(2)].join(" "));
            }
            // A blocked hull must stay on its side of the brush. Correct drift by
            // walking, never by placing the pawn across a wall or above a ledge.
            const gain=moving || distance>16 || plant ? Math.min(8,80/Math.max(distance,1)) : 0;
            const velocity=vec(vx+gain*dx,vy+gain*dy,p.GetAbsVelocity().z);
            const jumpTrack=jumpTracks[i].find(([t,end])=>sightTick-1>=t-3 && sightTick-1<end);
            if (resumeAir && frames[0].airStart?.[i] !== undefined) {
                velocity.z=frames[0].airStart[i];
                p.Teleport({position:location,velocity});
            } else if (jumpTrack?.[2]==="follow_route") {
                // Turn along the recorded corner in mid-air. Source owns the
                // vertical impulse, wall collision and landing for this hop.
                // Let the native usercmd acquire ground contact and issue the
                // jump before steering. A velocity write clears that contact.
                const age = sightTick-1-jumpTrack[0];
                const waiting = jumpTrack[3]==="ground_buffer" && age<=9 && velocity.z<=0;
                if (age>2 && !waiting) p.Teleport({velocity});
            } else if (!jumpTrack) {
                if (frames[0].archivalAlignment && !frames[index].physicalRoute?.includes(i)) {
                    // A full archive tape can contain a route the referee let a pawn
                    // traverse but CS2 cannot. Mark forced relocations for editorial QC.
                    const lift=!jumping && b[2]>a[2] && below>32;
                    const relocate=distance>16 || lift;
                    const track=(moving || plant) && !relocate;
                    const v=vec(vx+(track ? 8*dx : 0),vy+(track ? 8*dy : 0),lift ? 0 : velocity.z);
                    if (relocate) {
                        const destination=vec(location.x,location.y,lift ? location.z : pos.z);
                        // Audit the entire swept body, not just the feet or the
                        // destination. Keep this archive aligned for downstream
                        // combat; the affected shots require repair before filming.
                        const sweep=Instance.TraceBox({start:pos,end:destination,
                            mins:vec(-16,-16,.03125),maxs:vec(16,16,72),
                            ignoreEntity:p,ignorePlayers:true});
                        const unsafe=lift || distance>32 || sweep.startedInSolid || sweep.didHit;
                        const endpoints=[pos.x,pos.y,pos.z,destination.x,destination.y,destination.z];
                        Instance.Msg("DUST_HULL_CORRECTION "+[i,tick,+unsafe,...endpoints.map(Math.round)].join(" "));
                        Instance.Msg("DUST_RELOCATE "+[i,tick,Math.round(distance),Math.max(0,Math.round(below))].join(" "));
                        p.Teleport({position:destination,velocity:v});
                    } else p.Teleport({velocity:v});
                } else {
                    const step=(frames[0].hullWalk || path) && !jumping && stepOnSupport(p,pos,velocity);
                    if (step) p.Teleport({position:step,velocity:vec(0,0,0)});
                    else p.Teleport({velocity});
                }
            }
        }
        const pull=sprayPull.get(p);
        if (pull) {
            look.pitch=Math.max(-89,Math.min(89,look.pitch+pull.x));
            look.yaw+=pull.y;
        }
        p.SetEyeAngles(look);
    }
    sprayPull.clear();
    if (!initial) resumeAir=false;
}

Instance.OnScriptInput("start",()=>{
    const teams=[[],[]];
    for(let slot=0;slot<64;slot++){
        const c=Instance.GetPlayerController(slot);
        if(!c || !c.IsBot())continue;
        const p=c.GetPlayerPawn(),t=c.GetTeamNumber();
        if (p && (t===2 || t===3)) teams[t-2].push(p);
    }
    if(teams[0].length!==5 || teams[1].length!==5){Instance.Msg("DUST_BAD_TEAMS "+teams.map(t=>t.length));return}
    players.push(...teams[0],...teams[1]);
    for(let i=0;i<10;i++){
        const p=players[i];p.SetArmor(0);p.SetHealth(100);p.DestroyWeapons();
        const model=models[models.length === 10 ? i : Math.floor(i/5)];
        if(model){
            p.SetModel(model);
            Instance.Msg("DUST_CAST "+i+" "+p.GetModelName());
        }
        p.GiveNamedItem(frames[0].guns?.[i] || (i<5?"weapon_ak47":"weapon_m4a1"),true);
        applyFinish(p,i,frames[0].guns?.[i]);
        if(frames[0].guns){
            const hp=frames[0].p[i][5];
            if(hp>0)p.SetHealth(hp);
            else p.TakeDamage({damage:1000,damageTypes:2});
        }
    }
    place(0,0,true);
    active=true;
    Instance.Msg("DUST_REPLAY_START "+players.map(p=>p.GetPlayerController().GetPlayerName()).join(","));
});
Instance.OnScriptInput("step",()=>{
    if(!active)return;
    const index=Math.min(frames.length-1,Math.floor((elapsed+(frames[0].fire ? .5 : 0))*5/64));
    const fraction=elapsed*5/64-index;
    if (!frames[0].fire) place(index,Math.max(0,Math.min(1,fraction)));
    for (const [victim,shooter,hp] of timedHealth.get(elapsed) || []) {
        const pawn=players[victim], src=shooter==null ? undefined : players[shooter];
        if (pawn.GetHealth()<=0) continue;
        applyRecordedHit(pawn,src,hp,src?.GetActiveWeapon(),src ? 2 : 0);
    }
    if(index!==last){
        if(frames[index].guns){
            for(let i=0;i<players.length;i++){
                const p=players[i], f=frames[index], hp=f.p[i][5];
                if(!p.IsValid() || p.GetHealth()<=0)continue;
                if(hp>0 && !utilityHands.has(i)){
                    const loadout=recordedLoadout(frames,index,i);
                    equipRecordedGun(p,loadout.guns[i]);
                    applyFinish(p,i,loadout.guns[i]);
                }
                const area=f.areaHits?.[i];
                if(area && hp<p.GetHealth() && !(timedHealth.get(elapsed)||[]).some(h=>h[0]===i)) {
                    applyRecordedHit(p,area[1]==null?undefined:players[area[1]],hp,undefined,area[0]);
                }else if(hp===0){
                    const hit=f.shots.find(s=>s[1]===i && s[2]);
                    const src=hit ? players[hit[0]] : undefined;
                    p.TakeDamage({damage:1000,attacker:src,inflictor:src,weapon:src?.GetActiveWeapon(),damageTypes:2});
                }else if(p.GetHealth()!==hp && !(timedHealth.get(elapsed)||[]).some(h=>h[0]===i)){
                    const hit=f.shots.find(s=>s[1]===i && s[2]), src=hit ? players[hit[0]] : undefined;
                    if(p.GetHealth()>hp) applyRecordedHit(p,src,hp,src?.GetActiveWeapon(),src ? 2 : 0);
                    else p.SetHealth(hp);
                }
            }
        }else for(const [id,victim,hit] of frames[index].shots){
            if(!hit)continue;
            const src=players[id],dst=players[victim],gun=src.GetActiveWeapon();
            dst.TakeDamage({damage:50,attacker:src,inflictor:src,weapon:gun,damageTypes:2});
            Instance.Msg("DUST_HIT "+index+" "+id+">"+victim+" hp="+dst.GetHealth());
        }
        last=index;
    }
    if(index===frames.length-1){
        for (const seat of pathGaps.keys()) finishPathGap(seat,elapsed);
        active=false;Instance.Msg("DUST_REPLAY_END")
    }
    elapsed++;
});
