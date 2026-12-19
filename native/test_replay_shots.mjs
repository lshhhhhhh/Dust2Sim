import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('./replay.js', import.meta.url),'utf8').replace(/^import [^\n]+\n/,'');
// The production stager always supplies at least one frame, also in a stationary shot.
const code = source.replace('/*__FRAMES__*/[]','/*__FRAMES__*/[{}]');
const weapon = {GetData:()=>({GetRange:()=>8192,GetRangeModifier:()=>1,GetDamage:()=>1,GetPenetration:()=>1})};

test('USP-S shares a base entity with the P2000 but retains its own model',()=>{
    const matches=vm.runInNewContext(code+'\nmatchesGun',{Instance:{OnScriptInput(){}}});
    const gun=(id,model)=>({GetClassName:()=>id,GetModelName:()=>model});
    const usp='weapon_usp_silencer';
    assert.equal(matches(gun('weapon_hkp2000','models/weapons/w_pist_usp_silencer.vmdl'),usp),true);
    assert.equal(matches(gun('weapon_hkp2000','models/weapons/w_pist_hkp2000.vmdl'),usp),false);
    assert.equal(matches(gun('weapon_deagle',''),'weapon_deagle'),true);
    assert.equal(matches(gun('weapon_glock',''),'weapon_deagle'),false);
    assert.equal(matches(undefined,usp),false);
});

test('a staged turn follows its signed arc only on the marked seat and interval',()=>{
    const p=Array.from({length:10},(_,i)=>[0,0,0,0,0,i<2 ? 100 : 0]);
    const frames=[
        {p,fire:[],camera:[[179,10,36,1,-1],[-179,-10,36,1,-1]],
         turnProfile:{duration:109.375,curve:[0,.2,.5,.8,1]},proTurns:[1]},
        {p,fire:[]},
    ];
    const seen=[];
    const pawn={IsValid:()=>true,GetHealth:()=>100,Teleport(){},SetEyeAngles:v=>seen.push([v.yaw,v.pitch])};
    const run=vm.runInNewContext(source.replace('/*__FRAMES__*/[]',JSON.stringify(frames))+
        '\nplayers.push(...Array(10).fill(pawn)); (ms,index=0)=>place(index,ms/200,true);',
        {Instance:{OnScriptInput(){}},pawn});
    run(0);
    run(109.375/2);
    run(109.375);
    run(200);
    run(0,1);
    assert.deepEqual(seen,[[179,1],[-179,1],[189,-1],[-184,0],
                           [189,-1],[-189,-1],[189,-1],[-189,-1],[189,-1],[-189,-1]]);
});

test('walking pre-aim crosses the yaw wrap smoothly and meets adjacent actions at their recorded angles',()=>{
    const look=vm.runInNewContext(code+'\nwalkingLook;', {Instance:{OnScriptInput(){}}});
    const a=[166,18,0,2,6,true], b=[-176,-24,0,6,-3,true], c=[160,15,0,-3,-6,true];
    const left=u=>look(undefined,a,b,u), right=u=>look(a,b,c,u);
    const step=.0001;
    assert.equal(left(0).yaw,166);
    assert.equal(left(0).pitch,2);
    assert.ok(Math.abs(left(1).yaw-right(0).yaw-360)<1e-7);
    assert.ok(Math.abs(left(1).pitch-right(0).pitch)<1e-7);
    for (const axis of ['yaw','pitch']) {
        const speedLeft=(left(1)[axis]-left(1-step)[axis])/step;
        const speedRight=(right(step)[axis]-right(0)[axis])/step;
        assert.ok(Math.abs(speedLeft-speedRight)<.01);
    }
    assert.ok(Math.abs(look(b,c,undefined,1).yaw-175)<1e-7);
    assert.equal(look(b,c,undefined,1).pitch,-6);
});

test('a studio pistol sample only updates the matching Deagle view and tick',()=>{
    const callbacks={};
    const Instance={OnScriptInput:(name,cb)=>{callbacks[name]=cb;}};
    const shot=(seat,gun)=>[30,seat,6,gun,7,true,[100,0,52],[1,.2]];
    const frames=[{fire:[shot(0,'weapon_deagle'),shot(1,'weapon_glock')]}];
    const actors=[{},{}];
    const track=vm.runInNewContext(source.replace('/*__FRAMES__*/[]',JSON.stringify(frames))+
        '\nplayers.push(...actors); shotTracks;', {Instance,actors});
    const report=(activator,tick)=>callbacks.pistol_view({activator,
        caller:{GetAbsOrigin:()=>({x:1.75,y:-.3,z:tick})}});
    for(const [actor,tick] of [[actors[0],31],[actors[1],30],[{},30]])report(actor,tick);
    assert.deepEqual(Array.from(track[0][0][7]),[1,.2]);
    assert.deepEqual(Array.from(track[1][0][7]),[1,.2]);
    report(actors[0],30);
    assert.deepEqual(Array.from(track[0][0][7]),[1.75,-.3]);
    assert.equal(track[0][0][0],30);
    assert.equal(track[0][0][5],true);
});

test('mouse input follows a burst, meets the next recoil offset and releases after it',()=>{
    const hand = vm.runInNewContext(code+'\nrecoilHand;',
        {Instance:{OnScriptInput(){}}});
    const shot=(t,p,y)=>[t,0,22,'weapon_m4a1',1,true,[100,0,52],[p,y]];
    const a=shot(30,0,0), b=shot(36,3.2,-.45);
    assert.equal(hand(a,b,1,5)[0],0);
    assert.ok(hand(a,b,3,3)[0]>0 && hand(a,b,3,3)[0]<3.2);
    assert.deepEqual(Array.from(hand(a,b,6,0)),[3.2,-.45]);
    assert.ok(hand(b,undefined,7,Infinity)[0]<3.2);
    assert.equal(hand(b,undefined,16,Infinity)[0],0);
});

test('the view settles on the live model on the firing tick and a recorded miss keeps its own cell',()=>{
    const events={}, angles=[];
    const shooter={GetHealth:()=>100, GetEyeAngles:()=>({pitch:0,yaw:0}), GetEyePosition:()=>({x:0,y:0,z:64}),
        GetActiveWeapon:()=>weapon, SetEyeAngles:a=>angles.push(a)};
    let y=140;
    const victim={IsValid:()=>true, GetHealth:()=>100, GetEyePosition:()=>({x:100,y,z:100})};
    const Instance={OnScriptInput:(name,cb)=>events[name]=cb, TraceLine:()=>({hitEntity:victim}),
        TraceBullet:()=>[]};
    const clip=[{fire:[[5,0,10,'weapon_m4a1',1,true,[100,90,52]], [11,0,9,'weapon_m4a1',1,false,[150,0,52]]]}];
    // Keep the pose fixture independent of pawn physics. The target emerges
    // at tick 5, so taking aim before placing that tick gives a different yaw.
    const placeForShot=(index,fraction)=>{ if (index===0 && fraction===5*5/64) y=100; };
    vm.runInNewContext(source.replace('/*__FRAMES__*/[]',JSON.stringify(clip))+
        '\nplayers.push(shooter,victim); place=placeForShot;',
        {Instance,shooter,victim,placeForShot});
    for (let tick=0;tick<=11;tick++) {
        events.sightline();
        if (tick===5) {
            assert.ok(Math.abs(angles.at(-1).yaw-45)<1e-8);
            assert.ok(Math.abs(angles.at(-1).pitch+Math.atan2(24,Math.hypot(100,100))*180/Math.PI)<1e-8);
        }
    }
    assert.equal(angles.at(-1).yaw,0);
});

test('a recorded miss clears the model vertically before moving the view sideways',()=>{
    const shooter={GetActiveWeapon:()=>weapon};
    const victim={};
    const eye={x:0,y:0,z:64};
    const Instance={OnScriptInput(){},TraceBullet:({end})=>{
        const z=eye.z+(end.z-eye.z)*100/end.x;
        const y=end.y*100/end.x;
        return Math.abs(y)<=12 && z<=77 ? [{hitEntity:victim}] : [];
    }};
    const chosen=vm.runInNewContext(code+
        '\nplayers.push(shooter,victim); shotPoint([0,0,9,"weapon_m4a1",1,false,[100,0,64]],shooter,eye);',
        {Instance,shooter,victim,eye});
    assert.equal(chosen.y,0);
    assert.ok(chosen.z-5>77);
});

test('a hit over cover uses the interior of the exposed silhouette',()=>{
    const eye={x:0,y:0,z:64}, shooter={};
    const victim={IsValid:()=>true,GetHealth:()=>100,GetEyePosition:()=>({x:100,y:0,z:64})};
    const Instance={OnScriptInput(){},TraceLine:({end})=>({hitEntity:end.z>=52 ? victim : undefined})};
    const chosen=vm.runInNewContext(code+
        '\nplayers.push(shooter,victim); shotPoint([0,0,9,"weapon_mp9",1,true,[100,0,52]],shooter,eye);',
        {Instance,shooter,victim,eye});
    assert.ok(chosen.z-4>=52);
});

test('a recorded miss at a distant cell clears the teammate crossing immediately in front',()=>{
    const eye={x:0,y:0,z:64}, shooter={GetActiveWeapon:()=>weapon};
    const victim={IsValid:()=>true,GetEyePosition:()=>({x:60,y:0,z:64})};
    const Instance={OnScriptInput(){},TraceBullet:()=>[]};
    const point=vm.runInNewContext(code+
        '\nplayers.push(shooter,victim); shotPoint([1360,0,23,"weapon_ak47",1,false,[1400,0,90]],shooter,eye);',
        {Instance,shooter,victim,eye});
    const fraction=60/point.x;
    assert.ok(Math.abs(point.y*fraction)>=24 || (point.z-eye.z)*fraction>=14);
});

test('a hidden recorded group falls back to the visible pose without changing the verdict',()=>{
    const eye={x:0,y:0,z:64}, shooter={GetActiveWeapon:()=>weapon};
    const victim={IsValid:()=>true,GetHealth:()=>100,GetEyePosition:()=>({x:100,y:0,z:64})};
    const Instance={OnScriptInput(){},TraceBullet:()=>[],
        TraceLine:({end})=>({hitEntity:end.z>=56 ? victim : undefined})};
    const result=vm.runInNewContext(code+
        '\nplayers.push(shooter,victim); hitGroups[0].set(12,5);'+
        '[shotPoint([12,0,9,"weapon_mp9",1,true,[100,0,52]],shooter,eye),hitGroups[0].get(12)];',
        {Instance,shooter,victim,eye});
    assert.ok(result[0].z>=56);
    assert.equal(result[1],5);
});
