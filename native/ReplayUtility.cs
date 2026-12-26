using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using CounterStrikeSharp.API;
using CounterStrikeSharp.API.Core;
using CounterStrikeSharp.API.Modules.Utils;

public partial class DustReplay
{
    // The engine renders the stock weapon, throw gesture and world effects. The judge owns the trajectory and hits.
    private sealed class UtilityCue
    {
        public string kind {get;set;}
        public int owner {get;set;}
        public int start {get;set;}
        public int end {get;set;}
        public bool landed {get;set;}
        public int until {get;set;}
        public bool extinguished {get;set;}
        public float[][] path {get;set;}
        public int[][] blind {get;set;}
        public bool captureEngineThrow {get;set;}
        public bool worldTrack {get;set;}
        public bool refereeTrack {get;set;}
        public CBaseCSGrenadeProjectile engineEntity;
        public Vector lastTrail;
        public int index, draw, restore;
        public CBaseModelEntity prop;
        public CInferno flames;
        public Vector fromHand;
        public string Item => kind=="fire" ? (owner<5?"molotov":"incgrenade") :
                              kind=="he"?"hegrenade":kind=="flash"?"flashbang":"smokegrenade";
        public string Model {
            get {
                string dir=Item=="incgrenade"?"incendiary":Item;
                string name=Item=="incgrenade"?"incendiarygrenade":Item;
                return $"weapons/models/grenade/{dir}/weapon_{name}.vmdl";
            }
        }
    }
    private UtilityCue[] utilities=Array.Empty<UtilityCue>();
    private const string FxRoot="particles/inferno_fx/";
    private const string HE="particles/explosions_fx/explosion_hegrenade.vpcf";
    private const string Flash="particles/explosions_fx/explosion_flashbang.vpcf";
    private UtilityCue ignitingFire;
    private const string PutOut=FxRoot+"extinguish_fire.vpcf";
    private const string HitEffect="particles/blood_impact/blood_impact_basic.vpcf";

    private static bool IsUtilityWeapon(string name) =>
        name.Replace("weapon_","") is "molotov" or "incgrenade" or "hegrenade" or "flashbang" or "smokegrenade";

    private void LoadUtility() {
        if (!clip[0].TryGetProperty("utility",out var list)) return;
        utilities=list.Deserialize<UtilityCue[]>();
        for (int i=0;i<utilities.Length;i++) utilities[i].index=i;
        var shots = clip.EnumerateArray().Where(f=>f.TryGetProperty("fire",out _))
            .SelectMany(f=>f.GetProperty("fire").EnumerateArray()).ToLookup(s=>s[1].GetInt32(),s=>s[0].GetInt32());
        foreach (var group in utilities.GroupBy(q=>q.owner)) {
            int free=-32;
            foreach (var q in group.OrderBy(q=>q.start)) {
                q.draw=Math.Max(free,Math.Max(q.start-19,shots[q.owner].Where(t=>t<=q.start).DefaultIfEmpty(-1000).Max()+2));
                q.restore=Math.Min(q.start+15,shots[q.owner].Where(t=>t>q.start).DefaultIfEmpty(int.MaxValue).Min()-2);
                free=q.restore+1;
            }
        }
    }
    private IEnumerable<string> UtilityResources() => utilities.Select(q=>q.Model)
        .Concat(utilities.Length==0 ? new[]{HitEffect} : new[]{HE,Flash,PutOut,HitEffect}).Distinct();

    private void SuppressPresentationThrow(CEntityInstance ent) {
        if (utilities.Length==0 || !(ent.DesignerName is "hegrenade_projectile" or "flashbang_projectile"
                or "smokegrenade_projectile" or "molotov_projectile")) return;
        // A native throw supplies the actor's hand animation. Only the referee's path should travel across the map.
        // Hide the hand-off projectile immediately, before its owner is known on the next tick.
        if(ent.DesignerName=="flashbang_projectile" && !utilities.Any(q=>q.captureEngineThrow && q.kind=="flash")) {
            var visual=ent.As<CBaseCSGrenadeProjectile>();
            visual.Effects|=0x20u; // EF_NODRAW
            Utilities.SetStateChanged(visual,"CBaseEntity","m_fEffects");
        }
        Server.NextFrame(()=>{
            if (!ent.IsValid || actors==null) return;
            var projectile=ent.As<CBaseCSGrenadeProjectile>();
            var owner=projectile.Thrower.Value;
            if (owner!=null && actors.Any(p=>p.PlayerPawn.Value?.Index==owner.Index)) {
                int seat=Array.FindIndex(actors,p=>p.PlayerPawn.Value?.Index==owner.Index);
                Log($"utility_release {ticks-FirstTick} {seat} {ent.DesignerName}");
                var practice=utilities.FirstOrDefault(q=>q.captureEngineThrow && q.owner==seat &&
                    q.engineEntity==null && ent.DesignerName==q.Item+"_projectile" &&
                    Math.Abs(ticks-FirstTick-q.start)<24);
                if (practice!=null) {
                    practice.engineEntity=projectile;
                    return;
                }
                projectile.Remove();
            }
        });
    }
    private CParticleSystem WorldEffect(string path,Vector pos,int removeAfter=0) {
        var particle=Utilities.CreateEntityByName<CParticleSystem>("info_particle_system");
        using var kv=new CEntityKeyValues();
        kv.SetString("effect_name",path);
        particle.Teleport(pos);
        particle.DispatchSpawn(kv);
        particle.AcceptInput("Start");
        if (removeAfter>0) AddTimer(removeAfter/64f,()=>{if(particle.IsValid) particle.Remove();});
        return particle;
    }
    private Vector FlightPosition(UtilityCue q,int tick) {
        var path=q.path;
        int i=0;
        while(i+1<path.Length && path[i+1][0]<=tick) i++;
        var a=path[i]; var b=path[Math.Min(i+1,path.Length-1)];
        float u=Math.Clamp((tick-a[0])/Math.Max(1f,b[0]-a[0]),0f,1f);
        var from=i==0 && q.fromHand!=null ? q.fromHand : new Vector(a[1],a[2],a[3]);
        return from*(1-u)+new Vector(b[1],b[2],b[3])*u;
    }
    private void Ignite(UtilityCue q, CCSPlayerPawn pawn) {
        ignitingFire=q;
        try { script.AcceptInput("RunScriptInput",activator:pawn,value:"ignite_"+q.index); }
        finally { ignitingFire=null; }
    }
    private void PlayUtility(int t) {
        foreach (var q in utilities) {
            var actor=actors[q.owner];
            var pawn=actor.PlayerPawn.Value;
            if (q.start>=0 && q.draw<q.restore && pawn!=null && pawn.Health>0) {
                if (t==q.draw) {
                    string kind=q.kind=="fire" && q.owner>=5?"inc":q.kind;
                    script.AcceptInput("RunScriptInput",activator:pawn,value:"draw_"+kind);
                }
                // The pinned client takes 13 ticks to play the flash release gesture.
                // Align the hand with the recorded release without moving the flight or burst.
                int gestureLead=q.kind=="flash" ? 13 : 9;
                if (t==Math.Max(q.draw+1,q.start-gestureLead) && t<q.restore) {
                    var inv=pawn.WeaponServices;
                    var gun=inv?.ActiveWeapon.Value;
                    if (gun?.DesignerName=="weapon_"+q.Item) {
                        gun.NextPrimaryAttackTick=0;
                        gun.NextPrimaryAttackTickRatio=0;
                        inv.As<CCSPlayer_WeaponServices>().NextAttack=0;
                        controls.InjectUsercmd(actor.Slot,1,70);
                        Log($"utility_hand {t} {q.owner} {q.kind}");
                    }
                }
            }
            if (t==q.restore && q.start>=0 && q.draw<q.restore && pawn!=null)
                script.AcceptInput("RunScriptInput",activator:pawn,value:"holster_utility");
            if (q.captureEngineThrow) {
                if (q.engineEntity?.IsValid==true && q.engineEntity.AbsOrigin is Vector p) {
                    Log(FormattableString.Invariant($"practice_xyz {t} {q.owner} {p.X:F3} {p.Y:F3} {p.Z:F3}"));
                    if (q.kind!="flash" && t%4==0 && (q.lastTrail==null || (p-q.lastTrail).Length()>3)) {
                        if(q.lastTrail!=null) DrawPracticeSegment(q.lastTrail,p);
                        q.lastTrail=new Vector(p.X,p.Y,p.Z);
                    }
                }
                continue;
            }
            if (t==Math.Max(0,q.start) && t<q.end) {
                if (t==q.start && !q.worldTrack && pawn?.AbsOrigin is Vector at) {
                    double yaw=pawn.EyeAngles.Y*Math.PI/180;
                    q.fromHand=new Vector(at.X+(float)(16*Math.Cos(yaw)+6*Math.Sin(yaw)),
                                          at.Y+(float)(16*Math.Sin(yaw)-6*Math.Cos(yaw)),at.Z+56);
                }
                // CS2 discards a prop_dynamic using the stock flash model on the next tick.
                // Use its supported prop type, with motion and collision disabled for playback.
                bool flash=q.kind=="flash";
                q.prop=Utilities.CreateEntityByName<CBaseModelEntity>(flash ? "prop_physics" : "prop_dynamic_override");
                using var kv=new CEntityKeyValues();
                kv.SetString("model",q.Model); kv.SetString("solid","0");
                if(flash) kv.SetString("spawnflags","8"); // start with motion disabled
                q.prop.Teleport(FlightPosition(q,t));
                q.prop.DispatchSpawn(kv);
                if(flash) {
                    q.prop.AcceptInput("DisableCollision");
                    q.prop.MoveType=MoveType_t.MOVETYPE_NONE;
                    q.prop.ActualMoveType=MoveType_t.MOVETYPE_NONE;
                }
                Log($"utility_flight {t} {q.owner} {q.kind} {q.prop.Index}");
            }
            if(q.kind=="flash" && q.prop!=null && !q.prop.IsValid && t<q.end) {
                Log($"utility_model_lost {t} {q.owner} {q.kind}");
                q.prop=null;
            }
            if (q.prop?.IsValid==true) {
                if (t>=q.end) q.prop.Remove();
                else {
                    var p=FlightPosition(q,t);
                    // Every Teleport increments this serial. Resetting the client's interpolation
                    // history every tick leaves the model invisible for the entire flight.
                    var serial=q.prop.InterpolationFrame;
                    q.prop.Teleport(p,new QAngle(5*(t-q.start),3*(t-q.start),0));
                    if(q.kind=="flash") q.prop.InterpolationFrame=serial;
                    if(q.worldTrack && !q.refereeTrack && q.kind!="flash" && (t-q.start)%4==0) {
                        if(q.lastTrail!=null && (p-q.lastTrail).Length()>2) DrawPracticeSegment(q.lastTrail,p);
                        q.lastTrail=p;
                    }
                }
            }
            if (t>=0 && q.landed && (t==q.end || t==0 && q.end<0 && (q.kind=="fire" && q.until>0 || q.kind=="flash"))) {
                var pos=FlightPosition(q,q.end);
                if (q.kind=="he") {
                    var fx=WorldEffect(HE,pos,170); fx.EmitSound("BaseGrenade.Explode");
                    new EventHegrenadeDetonate(true){Userid=actor,Entityid=(int)fx.Index,X=pos.X,Y=pos.Y,Z=pos.Z}.FireEvent(false);
                } else if (q.kind=="flash") {
                    if(t==q.end) {
                        var fx=WorldEffect(Flash,pos,100); fx.EmitSound("Flashbang.Explode");
                        new EventFlashbangDetonate(true){Userid=actor,Entityid=(int)fx.Index,X=pos.X,Y=pos.Y,Z=pos.Z}.FireEvent(false);
                    }
                    foreach (var b in q.blind) {
                        var target=actors[b[0]].PlayerPawn.Value;
                        float age=(t-q.end)/64f, full=b[1]*.2f, fade=b[2]*.2f;
                        if(target==null || fade<=age || target.BlindUntilTime>Server.CurrentTime+full-age) continue;
                        target.BlindStartTime=Server.CurrentTime-age;
                        target.BlindUntilTime=Server.CurrentTime+full-age;
                        target.FlashMaxAlpha=255*Math.Clamp((fade-age)/Math.Max(.01f,fade-full),0f,1f);
                        target.FlashDuration=fade-age;
                        Utilities.SetStateChanged(target,"CCSPlayerPawnBase","m_flFlashDuration");
                        Utilities.SetStateChanged(target,"CCSPlayerPawnBase","m_flFlashMaxAlpha");
                        new EventPlayerBlind(true){Userid=actors[b[0]],Attacker=actor,BlindDuration=fade-age}.FireEvent(false);
                    }
                } else if (q.kind=="fire") {
                    if (q.until>t) {
                        Ignite(q,pawn);
                    } else if(t==q.end) WorldEffect(PutOut,pos,75);
                }
                Log($"utility_land {t} {q.owner} {q.kind}");
            }
            int onset=Math.Max(0,q.end);
            // Removing the last smoke takes an engine frame to clear its volume.
            // Retry only if that volume suppressed the referee's recorded ignition.
            if (q.kind=="fire" && q.landed && q.until>t && t==onset+2 && q.flames?.IsValid!=true)
                Ignite(q,pawn);
            if (q.flames?.IsValid==true && (t==onset+1 || t==onset+3 || t==onset+32)) {
                int count=0;
                foreach (bool burning in q.flames.FireIsBurning)
                    if (burning) count++;
                Log($"utility_fire_cells {t} {q.index} {q.flames.Index} {count}");
            }
            if (q.flames?.IsValid==true && t==q.until) {
                q.flames.Remove();
                if(q.extinguished) WorldEffect(PutOut,FlightPosition(q,q.end),75);
                Log($"utility_fire_end {t} {q.owner}");
            }
        }
    }

    private void DrawPracticeSegment(Vector a, Vector b) {
        var beam=Utilities.CreateEntityByName<CBeam>("beam");
        if (beam==null) return;
        beam.Render=System.Drawing.Color.FromArgb(245,255,185,47);
        beam.Width=2.3f;
        beam.Teleport(a);
        beam.EndPos.X=b.X; beam.EndPos.Y=b.Y; beam.EndPos.Z=b.Z;
        beam.DispatchSpawn();
        AddTimer(1.8f,()=>{if(beam.IsValid) beam.Remove();});
    }
}
