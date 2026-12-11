// Run with node --test. Exercise the movement sent to the actual VScript pawn API.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const script = readFileSync(new URL('./replay.js', import.meta.url), 'utf8')
    .replace(/^import [^\n]+\n/, '');

test('candidate stairs require a clear standing hull and supporting tread', () => {
    const run = (rise,blocked,verticalSpeed=0) => {
        let call=0;
        const pawn={};
        const traces=[];
        const Instance={OnScriptInput(){},TracePlayer(config){
            traces.push(config);
            call++;
            return {didHit:call===1 || call===4 || (blocked && call===3),
                startedInSolid:false,normal:{z:call===4?1:0},end:{z:rise-.125}};
        }};
        const result=vm.runInNewContext(script.replace('/*__FRAMES__*/[]','[{}]')+
            '\nstepOnSupport(pawn,vec(0,0,0),vec(160,0,verticalSpeed))',{Instance,pawn,verticalSpeed});
        for(const trace of traces) {
            assert.equal(trace.player,pawn);
            assert.equal(trace.isDucked,false);
        }
        return result;
    };
    assert.equal(run(12,false).z,12);
    assert.equal(run(19,false),null);
    assert.equal(run(12,true),null);
    assert.equal(run(12,false,-100),null);
});

for (const lateralError of [0, 40]) {
    test(`descending pawn retains physics with lateral error ${lateralError}`, () => {
        const moves = [];
        const pawn = {
            IsValid: () => true, GetHealth: () => 100,
            GetAbsOrigin: () => ({x: lateralError, y: 0, z: 125}),
            GetAbsVelocity: () => ({x: 0, y: 0, z: -200}),
            Teleport: options => moves.push(options), SetEyeAngles() {},
        };
        const samples = [60, 20].map(z => ({p: Array.from({length: 10}, () => [0, 0, z, 0, 0, 100])}));
        vm.runInNewContext(script.replace('/*__FRAMES__*/[]', JSON.stringify(samples)) +
            '\nplayers.push(...Array(10).fill(pawn)); place(0, .5);',
            {Instance: {OnScriptInput() {}}, pawn});
        assert.equal(moves.length, 10);
        for (const move of moves) {
            assert.equal(move.velocity.z, -200);
            assert.equal(move.position, undefined);
            if (lateralError) assert.ok(move.velocity.x<0 && move.velocity.x>=-80);
        }
    });
}

test('a higher route sample cannot pull the grounded pawn through a platform', () => {
    const moves=[];
    const pawn={
        IsValid:()=>true, GetHealth:()=>100, GetAbsOrigin:()=>({x:0,y:0,z:24}),
        GetAbsVelocity:()=>({x:0,y:0,z:0}), Teleport:options=>moves.push(options), SetEyeAngles() {},
    };
    const samples=[24,96].map(z=>({p:Array.from({length:10},()=>[0,0,z,0,0,100])}));
    vm.runInNewContext(script.replace('/*__FRAMES__*/[]',JSON.stringify(samples))+
        '\nplayers.push(...Array(10).fill(pawn)); place(0, .75);', {Instance:{OnScriptInput() {}},pawn});
    assert.equal(moves.length,10);
    for (const move of moves) {
        assert.equal(move.position,undefined);
        assert.equal(move.velocity.z,0);
    }
});

test('an archive jump rounds a corner without snapping the pawn onto the wall', () => {
    const moves=[];
    const pawn={
        IsValid:()=>true, GetHealth:()=>100, GetAbsOrigin:()=>({x:-22,y:0,z:105}),
        GetAbsVelocity:()=>({x:0,y:0,z:115}), Teleport:move=>moves.push(move), SetEyeAngles() {},
    };
    const frames=[100,140].map(z=>({p:Array.from({length:10},()=>[0,0,z,0,0,100])}));
    frames[0].archivalAlignment=true;
    frames[0].jumpCommands=[[0,0,0,0,48,100,140,"follow_route"]];
    frames[1].p[0][1]=40;
    // Only seat zero is alive on this step.
    for (let i=1;i<10;i++) frames[0].p[i][5]=0;
    vm.runInNewContext(script.replace('/*__FRAMES__*/[]',JSON.stringify(frames))+
        '\nplayers.push(...Array(10).fill(pawn)); sightTick=1; place(0,0); sightTick=13; place(0,.75);',
        {Instance:{OnScriptInput(){}},pawn});
    assert.equal(moves.length,1);
    assert.equal(moves[0].position,undefined);
    assert.equal(moves[0].velocity.z,115);
    assert.ok(moves[0].velocity.y>=200);
});

test('archive drift after a physical landing is corrected by walking', () => {
    const moves=[];
    const pawn={
        IsValid:()=>true, GetHealth:()=>100, GetAbsOrigin:()=>({x:-20,y:0,z:60}),
        GetAbsVelocity:()=>({x:0,y:0,z:-8}), Teleport:move=>moves.push(move), SetEyeAngles() {},
    };
    const frames=[0,40].map(y=>({p:[[0,y,60,0,0,100],...Array(9).fill([0,0,0,0,0,0])],
                                  physicalRoute:[0]}));
    frames[0].archivalAlignment=true;
    vm.runInNewContext(script.replace('/*__FRAMES__*/[]',JSON.stringify(frames))+
        '\nplayers.push(...Array(10).fill(pawn));place(0,.5);',{Instance:{OnScriptInput(){}},pawn});
    assert.equal(moves.length,1);
    assert.equal(moves[0].position,undefined);
    assert.equal(moves[0].velocity.z,-8);
    assert.ok(moves[0].velocity.y>200);
});

test('steering leaves the buffered jump in charge until the runner leaves the slope', () => {
    const moves=[];
    const pawn={IsValid:()=>true,GetHealth:()=>100,GetAbsOrigin:()=>({x:0,y:0,z:100}),
        vz:-40,GetAbsVelocity(){return {x:0,y:0,z:this.vz};},Teleport:p=>moves.push(p),SetEyeAngles(){}};
    const frames=[100,130].map(z=>({p:[[0,0,z,0,0,100],...Array(9).fill([0,0,0,0,0,0])]}));
    frames[0].jumpCommands=[[0,0,0,0,60,100,50,"follow_route","duck","ground_buffer"]];
    vm.runInNewContext(script.replace('/*__FRAMES__*/[]',JSON.stringify(frames))+
        '\nplayers.push(...Array(10).fill(pawn));sightTick=6;place(0,.2);pawn.vz=220;sightTick=7;place(0,.3);',
        {Instance:{OnScriptInput(){}},pawn});
    assert.equal(moves.length,1);
    assert.equal(moves[0].velocity.z,220);
});
