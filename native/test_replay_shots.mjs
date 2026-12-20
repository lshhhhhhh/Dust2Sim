import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('./replay.js', import.meta.url),'utf8').replace(/^import [^\n]+\n/,'');
// The production stager always supplies at least one frame, also in a stationary shot.
const code = source.replace('/*__FRAMES__*/[]','/*__FRAMES__*/[{}]');
test('Swap on arrival, without delaying a different seat switching in the same tick',()=>{
    const script = source.slice(source.indexOf('function recordedLoadout('),source.indexOf('function equipRecordedGun('));
    const load = vm.runInNewContext(script+'; recordedLoadout');
    const tape = [{fire:[],guns:['m4a1','knife']},{fire:[],guns:['ak47','mp9'],pickups:[0]}];
    assert.equal(load(tape,0,0).guns[0],'m4a1');
    assert.equal(load(tape,0,1).guns[1],'mp9');
    assert.equal(load(tape,1,0).guns[0],'ak47');
});
const weapon = {GetData:()=>({GetRange:()=>8192,GetRangeModifier:()=>1,GetDamage:()=>1,GetPenetration:()=>1})};

for (const quick of [false,true]) test('AWP: two pulls continue from the last bearing, third reaches target (quick='+quick+')',()=>{
    for (const sign of [-1,1]) {
        const events={}, angles=[];
        const eye={x:0,y:0,z:64};
        const shooter={GetActiveWeapon:()=>weapon, GetHealth:()=>100, GetEyePosition:()=>eye,
            GetEyeAngles:()=>({pitch:0,yaw:angles.length%13<8 ? 0.34 : 0}),
            SetEyeAngles:v=>angles[angles.length-1]=v.yaw};
        const victim={IsValid:()=>true,GetHealth:()=>100,GetEyePosition:()=>({x:1000,y:0,z:64})};
        const Instance={OnScriptInput:(name,cb)=>events[name]=cb,TraceLine:()=>({hitEntity:victim}),
            TraceBullet:({end})=>Math.abs(end.y*1000/end.x)<14 ? [{hitEntity:victim}] : []};
        const first=quick ? 30 : 26;
        const frames=[{fire:[100,193,286].map(t=>[t,0,4,"weapon_awp",7,t===286,[1000,0,52]]),
            lateralAwp:[[100,0,sign*first,"side",quick ? 11 : null],[193,0,sign*20,"side",quick ? 9 : null]]}];
        vm.runInNewContext(source.replace('/*__FRAMES__*/[]',JSON.stringify(frames))+
            '\nplayers.push(shooter,...Array(6).fill(victim),victim); place=()=>{};', {Instance,shooter,victim});
        for(let t=0;t<=286;t++){angles.push(0);events.sightline();}
        const delta=angles.map(a=>sign*Math.tan(a*Math.PI/180)*1000);
        assert.ok(delta[74]>35);
        for(let t=75;t<=286;t++)assert.ok(delta[t]<=delta[t-1]+1e-6,'outward correction on tick '+t);
        assert.ok(Math.abs(delta[100]-first)<1e-6);
        assert.ok(Math.abs(delta[167]-first)<1e-6);
        assert.ok(Math.abs(delta[193]-20)<1e-6);
        assert.ok(Math.abs(delta[286])<1e-6);
        if (quick) {
            for (const [shot,lead] of [[100,11],[193,9]]) {
                const start=shot-lead, pull=delta[start]-delta[shot];
                assert.ok(pull>9);
                assert.ok(Math.abs(delta[start]-delta[start-2])<1e-6);
                for(let t=start+1;t<=shot;t++)
                    assert.ok(delta[t-1]-delta[t]>0.01*pull,'held early on tick '+t);
                assert.ok(delta[shot-1]-delta[shot]>0.08*pull,'slowed to a stop before firing');
            }
        }
    }
});

test('close AWP: a rush starts within five degrees of the miss and moves through the last tick',()=>{
    const yaw=vm.runInNewContext(code+'\nawpApproach;', {Instance:{OnScriptInput(){}}});
    const eye={x:0,y:0,z:64}, shot=[100,0,5,'weapon_awp',7,false,[80,0,52]];
    for (const sign of [-1,1]) {
        const miss={offset:sign*20,kind:'side',quick:10};
        const at=t=>sign*yaw({yaw:0},eye,shot,miss,null,t,80);
        assert.ok(at(10)>at(1) && at(1)>at(0));
        assert.ok(at(10)-at(0)<5);
        assert.ok(Math.abs(at(0)-Math.atan2(20,80)*180/Math.PI)<1e-6);
    }
});

test('a later retry still pulls when the previous miss already used the closest clear ray',()=>{
    const yaw=vm.runInNewContext(code+'\nawpApproach;', {Instance:{OnScriptInput(){}}});
    const eye={x:0,y:0,z:64}, shot=[193,0,3,'weapon_awp',7,false,[1000,0,52]];
    const miss={offset:20,kind:'side',quick:9}, previous={x:1000,y:20,z:52};
    const at=t=>yaw({yaw:0},eye,shot,miss,previous,t,93-t);
    assert.ok(Math.abs(at(93)-at(0))<1e-6);
    for (let t=9;t>0;t--) assert.ok(at(t)>at(t-1));
});

test('a scoped lateral miss clears the silhouette without taking the vertical shortcut',()=>{
    const shooter={GetActiveWeapon:()=>weapon},victim={};
    for (const sign of [-1,1]){
        const scene=source.replace('/*__FRAMES__*/[]',JSON.stringify([{lateralAwp:[[80,0,sign*22,'side']]}]));
        const Instance={OnScriptInput(){},TraceBullet:({end})=>
            Math.abs(end.y*1000/end.x)<22 ? [{hitEntity:victim}] : []};
        const point=vm.runInNewContext(scene+
            '\nplayers.push(shooter,victim); shotPoint([80,0,4,"weapon_awp",7,false,[1000,0,56]],shooter,{x:0,y:0,z:64});',
            {Instance,shooter,victim});
        assert.equal(point.z,56);
        assert.ok(sign*point.y>=27);
    }
});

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
