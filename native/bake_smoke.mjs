// Offline only. Run with Node 22+ and cs2parser 3.1.1. No parser in match workers.
import {readFileSync,writeFileSync,renameSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {deflateSync} from 'node:zlib';
import {resolve,dirname,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createRequire} from 'node:module';

const from = createRequire(resolve('package.json'));
const modulePath=from.resolve('cs2parser');
if(JSON.parse(readFileSync(join(dirname(modulePath),'../package.json'),'utf8')).version !== '3.1.1')
  throw Error('Install cs2parser@3.1.1 in working directory');
const {DemoReader,EntityMode,SmokeDensitySimulation,decodeSmokeVoxelJournal,decodeSmokeVoxelFrame,mortonEncode3}=await import(pathToFileURL(modulePath).href);
const ages = [3,5,15,50,95,101,104];
// A single cloud in a quiet build 2000952 demo advances one journal entry
// every 7 ticks. Seeding stops at record 174. CS2 reduces the update rate
// when many clouds coexist. Replay the geometry inputs at the quiet rate.
const offsets=ages.map(a=>Math.floor(a*64/5/7)+1);
const morton=Uint16Array.from({length:32768},(_,i)=>mortonEncode3(i&31,i>>5&31,i>>10));
function volumes(s,r){
  const journal=decodeSmokeVoxelJournal(s.prop('CSmokeGrenadeProjectile.m_VoxelFrameData'),
                                      s.prop('CSmokeGrenadeProjectile.m_nVoxelFrameDataSize'));
  const stop=journal.findIndex(f=>!f.isHeartbeat && decodeSmokeVoxelFrame(f.payload).stopSeeding);
  if(stop<1||stop>174)throw Error('Check seeding cadence for '+r.node+' at '+stop);
  const sim=new SmokeDensitySimulation(r.xyz);
  const grids=[];
  for(let seq=0;seq<offsets.at(-1);seq++){
    const end=seq>=174;
    const frame=end ? journal[stop+seq-174] : seq<stop ? journal[seq] : null;
    sim.step(frame ? {...frame,seq} :
      {seq,isHeartbeat:!end,payload:end?journal[stop].payload:new Uint8Array(3)});
    if(offsets.includes(seq+1)){
      const {density}=sim.snapshot(),grid=Buffer.alloc(32768);
      for(let i=0;i<grid.length;i++)grid[i]=Math.min(255,Math.round(4*density[morton[i]]));
      if(!grid.some(v=>v>0))throw Error('Empty volume at '+r.node);
      grids.push(grid);
    }
  }
  return grids;
}
const [dest,...inputs]=process.argv.slice(2);
if(!inputs.length)throw Error('Expected output file and list of .dem recordings');
const pack=new Map();
let map,build;
for (const file of inputs) {
  const base=file.replace(/\.dem$/,'');
  const meta=JSON.parse(readFileSync(base+'.recording.json','utf8'));
  const schedule=JSON.parse(readFileSync(base+'.plan.json','utf8'));
  if(!map){map=meta.map;build=String(meta.server_build)}
  if(build!=="2000952"||meta.map!==map||String(meta.server_build)!==build||meta.tick_rate!==64||
     meta.demo_sha256!==createHash('sha256').update(readFileSync(file)).digest('hex'))
    throw Error(file+' stale or incompatible recording');
  const reader=new DemoReader({entities:EntityMode.GAMEPLAY});
  const pending=new Set(schedule), active=new Map();
  reader.gameEvents.on('smokegrenade_detonate',ev=>{
    const dt=reader.currentTick-meta.round_origin_tick;
    const r=[...pending].find(j=>Math.abs(dt-j.tick)<=4 &&
      Math.hypot(ev.x-j.xyz[0],ev.y-j.xyz[1],ev.z-j.xyz[2])<0.15);
    if(!r)throw Error(file+' unplanned or delayed detonation at '+JSON.stringify([dt,ev.x,ev.y,ev.z]));
    r.delay=dt-r.tick;
    r.tick=reader.currentTick;
    r.volumes=[];
    pending.delete(r);
    active.set(ev.entityid,r);
  });
  reader.on('tickend',()=>{
    for(const s of reader.smokes){
      const r=active.get(s.entityId);
      if(!r || reader.currentTick-r.tick!==1376)continue;
      if(!s.hasVoxelData)throw Error('Missing smoke data at '+r.node);
      r.volumes=volumes(s,r);
      active.delete(s.entityId);
    }
  });
  await reader.parseDemo(file);
  const missing=schedule.filter(r=>r.volumes?.length!==ages.length);
  if(missing.length)throw Error('Missing samples '+missing.map(r=>r.node+'='+r.volumes?.length).join(','));
  for(const r of schedule){
    const block=deflateSync(Buffer.concat(r.volumes),{level:6});
    if(pack.has(r.node)&&!pack.get(r.node).block.equals(block))throw Error('Conflicting volumes '+r.node);
    pack.set(r.node,{xyz:r.xyz,block});
  }
  console.log(file,schedule.length,'verified, tick differences:',JSON.stringify(
    schedule.reduce((acc,r)=>{acc[r.delay]=(acc[r.delay]||0)+1;return acc},{})));
}
const blocks=[],rows=[];
for(const node of [...pack.keys()].sort((a,b)=>a-b)){
  const {xyz,block}=pack.get(node);
  rows.push([node,...xyz,block.length]);
  blocks.push(block);
}
const header=JSON.stringify({format:1,map,build,ages,rows});
const bytes=Buffer.concat([Buffer.from(header+'\n'),...blocks]);
writeFileSync(dest+'.tmp',bytes);
renameSync(dest+'.tmp',dest);
console.log(dest,rows.length,bytes.length,createHash('sha256').update(bytes).digest('hex'));
