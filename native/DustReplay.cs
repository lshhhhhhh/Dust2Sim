using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Text.Json;
using BotControllerApi;
using CounterStrikeSharp.API;
using CounterStrikeSharp.API.Core;
using CounterStrikeSharp.API.Core.Capabilities;
using CounterStrikeSharp.API.Modules.Utils;
using CounterStrikeSharp.API.Modules.Entities.Constants;

public partial class DustReplay : BasePlugin
{
    public override string ModuleName => "Dust2Sim SourceTV";
    public override string ModuleVersion => "1.0.0";
    private CBaseEntity script;
    private int ticks;
    private int lastFrame = -1;
    private JsonElement clip;
    private string[] models = Array.Empty<string>();
    private string[] finishModels = Array.Empty<string>();
    private string[] names;
    private CCSPlayerController[] actors;
    private CCSPlayerController rig;
    private readonly List<CCSPlayerController> smokeBots = new();
    private int smokeLanes;
    private bool hasRig;
    private bool hasSmokes;
    private IBotControllerApi controls;
    private bool scriptedDamage;
    private readonly Dictionary<(uint source,uint victim),(int tick, HitGroup_t group)> contactGroups=new();
    private ILookup<int, JsonElement> timedFire;
    private ILookup<int,int> defuseTaps;
    private ILookup<int,JsonElement> jumpCommands;
    private ILookup<int,int> jumpSamples;
    private ILookup<int,int> jumpDucks;
    private readonly Dictionary<int,int> pendingJumps = new();
    private readonly Dictionary<int,(long token,int end,float x,float y)> jumpMoves = new();
    private RoundEndReason? roundEnd;
    private JsonElement? bombCue;
    private CPlantedC4 planted;
    private int bombTarget;
    private bool bombExploded, roundFinished;
    private int recordTail = 96;
    private int? decisionTick;
    private ILookup<int, JsonElement> scopeCommands;
    private ILookup<int, int> resumeZoomBy;
    private readonly bool[] manageScope = new bool[10];
    private readonly bool[] wantScope = new bool[10];
    private readonly bool[] lastScope = new bool[10];
    private readonly int[] scopeRetry = new int[10];
    private readonly List<(int lane, int prepTick, int throwTick, float x, float y, float z, int until)> smokeJobs = new();
    private readonly Dictionary<uint,Queue<(Vector position,int until)>> pendingSmokePos = new();
    private readonly Dictionary<int,List<CSmokeGrenadeProjectile>> smokeEnds = new();
    private readonly float[] pullPitch = new float[10], pullYaw = new float[10];
    private readonly int[] lastBurstShot = Enumerable.Repeat(-1000,10).ToArray();
    private bool auditCamera;
    private bool measureRecoil;
    private Vector recoilSample;
    private const int FirstTick = 768;
    private static readonly PluginCapability<IBotControllerApi> Bots = new("botcontroller:api");

    private void Log(string message) =>
        File.AppendAllText(Path.Combine(ModuleDirectory, "capture.log"), message + Environment.NewLine);

    private void LogMotion(int tick)
    {
        var lines = new System.Text.StringBuilder();
        foreach (var actor in actors)
        {
            var pawn = actor.PlayerPawn.Value;
            var pos = pawn?.AbsOrigin;
            if (pos == null || pawn.Health <= 0) continue;
            lines.AppendLine(FormattableString.Invariant(
                $"motion {tick} {actor.PlayerName} {pos.X:F2} {pos.Y:F2} {pos.Z:F2} {pawn.AbsVelocity.Z:F2}"));
        }
        File.AppendAllText(Path.Combine(ModuleDirectory, "capture.log"), lines.ToString());
    }

    // Use native secondary input so the engine updates the viewmodel, FOV,
    // zoom events and post-shot recovery together. Never guess from future shots.
    private void ReplayScopes(int tick)
    {
        if (scopeCommands == null) return;
        foreach (var command in scopeCommands[tick])
        {
            int seat = command[1].GetInt32();
            manageScope[seat] = true;
            wantScope[seat] = command[2].GetBoolean();
            scopeRetry[seat] = tick;
        }
        for (int seat=0; seat<actors.Length; seat++)
        {
            if (!manageScope[seat]) continue;
            var actor = actors[seat];
            var pawn = actor.PlayerPawn.Value;
            if (pawn == null || pawn.Health <= 0) continue;
            var inventory = pawn.WeaponServices;
            var active = inventory?.ActiveWeapon.Value;
            if (active == null || active.DesignerName != "weapon_awp") continue;
            var gun = active.As<CCSWeaponBaseGun>();
            if (pawn.IsScoped != lastScope[seat])
            {
                lastScope[seat] = pawn.IsScoped;
                Log($"awp_view {tick} {seat} {(pawn.IsScoped ? 1 : 0)} {gun.ZoomLevel}");
            }
            if (!wantScope[seat])
            {
                pawn.ResumeZoom = false;
                // Cancelling a pending auto-resume must clear the saved level
                // too, or the next secondary press enters double zoom.
                if (!pawn.IsScoped && gun.ZoomLevel != 0)
                {
                    gun.ZoomLevel = 0;
                    Utilities.SetStateChanged(gun, "CCSWeaponBaseGun", "m_zoomLevel");
                }
            }
            if (pawn.IsScoped == wantScope[seat] || tick < scopeRetry[seat]) continue;
            // Native shots temporarily leave the scope. Let CS2 handle that
            // interval when the referee still requests zoom.
            if (wantScope[seat] && pawn.ResumeZoom)
            {
                // A rounded referee interval can end just before the engine
                // resumes zoom. Give that pending native transition two ticks.
                if (resumeZoomBy[tick].Contains(seat))
                {
                    gun.NextPrimaryAttackTick = 0;
                    gun.NextPrimaryAttackTickRatio = 0;
                }
                continue;
            }
            // The referee has one zoom level. A native secondary press at the
            // final level exits zoom without showing a second zoomed view.
            if (!wantScope[seat]) gun.ZoomLevel = 2;
            gun.NextSecondaryAttackTick = 0;
            gun.NextSecondaryAttackTickRatio = 0;
            inventory.As<CCSPlayer_WeaponServices>().NextAttack = 0;
            controls.InjectUsercmd(actor.Slot, 2048, 30);
            scopeRetry[seat] = tick + 8;
        }
    }

    public override void Load(bool hotReload)
    {
        Log("loaded");
        clip = JsonSerializer.Deserialize<JsonElement>(File.ReadAllText(Path.Combine(ModuleDirectory, "clip.json")));
        LoadUtility();
        if (clip[0].TryGetProperty("bomb", out var bomb)) bombCue=bomb;
        if (clip[0].TryGetProperty("defuseTaps",out var taps))
            defuseTaps = taps.EnumerateArray().ToLookup(e=>e[0].GetInt32(),e=>e[1].GetInt32());
        if (clip[0].TryGetProperty("jumpCommands",out var jumps)) {
            jumpCommands = jumps.EnumerateArray().Concat(clip[0].GetProperty("jumpResumes").EnumerateArray()).ToLookup(e=>e[0].GetInt32());
            jumpDucks = jumps.EnumerateArray().Where(e=>e.GetArrayLength()>8 && e[8].GetString()=="duck")
                .ToLookup(e=>e[0].GetInt32()+9,e=>e[1].GetInt32());
            jumpSamples=jumps.EnumerateArray().SelectMany(e=>new[]{
                (e[0].GetInt32(),e[1].GetInt32()),(e[0].GetInt32()+24,e[1].GetInt32()),
                (e[4].GetInt32()+3,e[1].GetInt32())}).Distinct().ToLookup(p=>p.Item1,p=>p.Item2);
        }
        var last = clip[clip.GetArrayLength()-1];
        if (last.TryGetProperty("roundEnd",out var ending)) {
            roundEnd = Enum.Parse<RoundEndReason>(ending.GetString());
            recordTail = last.GetProperty("outroTicks").GetInt32();
            if (last.TryGetProperty("decisionTick",out var tick))
                decisionTick = FirstTick + tick.GetInt32();
        }
        if (clip[0].TryGetProperty("fire",out _))
        {
            timedFire = clip.EnumerateArray().SelectMany(f => f.GetProperty("fire").EnumerateArray()).ToLookup(s => s[0].GetInt32());
            if (clip[0].TryGetProperty("scopeCommands", out var commands))
            {
                scopeCommands = commands.EnumerateArray().ToLookup(c => c[0].GetInt32());
                resumeZoomBy = clip[0].GetProperty("scopeShots").EnumerateArray()
                    .Where(s => s[2].GetBoolean()).ToLookup(s => s[0].GetInt32()-2, s => s[1].GetInt32());
            }
        }
        if (clip[0].TryGetProperty("smokes", out var smokesProp))
        {
            // A helper needs 8 ticks to arm and 20 more to be reusable.
            // Only overlapping throws need another helper. Never slide the cue.
            var ready = new List<int>();
            foreach (var sm in smokesProp.EnumerateArray().OrderBy(sm => sm[0].GetInt32()))
            {
                int prepTick = sm[0].GetInt32() - 101;
                int lane = ready.FindIndex(t => t <= prepTick);
                if (lane < 0) { lane=ready.Count; ready.Add(0); }
                int throwTick = prepTick + 8;
                ready[lane] = throwTick + 20;
                smokeJobs.Add((lane, prepTick, throwTick, sm[1].GetSingle(), sm[2].GetSingle(), sm[3].GetSingle(),
                              sm.GetArrayLength()>4 ? sm[4].GetInt32() : int.MaxValue));
            }
            smokeLanes = ready.Count;
            hasSmokes = smokeJobs.Count > 0;
        }
        var settings = Path.Combine(ModuleDirectory, "film.json");
        if (File.Exists(settings))
        {
            var config = JsonSerializer.Deserialize<JsonElement>(File.ReadAllText(settings));
            auditCamera = config.TryGetProperty("auditCamera",out var audit) && audit.GetBoolean();
            measureRecoil = config.TryGetProperty("measureRecoil",out var measure) && measure.GetBoolean();
            models = config.GetProperty("models").Deserialize<string[]>();
            if (config.TryGetProperty("finishModels", out var weapons)) finishModels = weapons.Deserialize<string[]>();
            names = config.GetProperty("names").Deserialize<string[]>();
            hasRig = clip[0].TryGetProperty("rig",out _);
        }
        RegisterListener<Listeners.OnServerPrecacheResources>(r => {
            foreach (var path in UtilityResources()) r.AddResource(path);
            r.AddResource("maps/scripts/dust_native.vjs");
            foreach (var model in models.Concat(finishModels).Where(m => !string.IsNullOrEmpty(m)).Distinct())
                r.AddResource(model);
        });
        RegisterEventHandler<EventBombExploded>((e,_) => {
            bombExploded=true;
            if (bombTarget!=0) e.Site=bombTarget;
            Log($"bomb_exploded {ticks-FirstTick} site={e.Site}");
            return HookResult.Continue;
        }, HookMode.Pre);
        RegisterEventHandler<EventBombPlanted>((e,_) => {
            Log($"bomb_planted {ticks-FirstTick} site={e.Site}");
            return HookResult.Continue;
        });
        RegisterEventHandler<EventBombDefused>((e,_) => {
            Log($"bomb_defused {ticks-FirstTick} site={e.Site}");
            return HookResult.Continue;
        });
        RegisterEventHandler<EventRoundEnd>((e,_) => {
            if (ticks>=FirstTick) roundFinished=true;
            Log($"round_end {ticks-FirstTick} winner={e.Winner} reason={e.Reason}");
            return HookResult.Continue;
        });
        RegisterListener<Listeners.OnPlayerTakeDamagePre>((pawn, info) => {
            if (actors == null) return HookResult.Continue;
            if (scriptedDamage) {
                if (info.Attacker.Value is { DesignerName:"player" } source && source.AbsOrigin is Vector from && pawn.AbsOrigin is Vector to) {
                    var delta=to-from;
                    var len=Math.Max(1f,delta.Length());
                    for (int i=0;i<3;i++) {
                        info.DamageDirection[i]=delta[i]/len;
                        info.DamageForce[i]=delta[i]/len*Math.Min(300f,info.Damage*3);
                        info.DamagePosition[i]=to[i]+(i==2?48:0);
                    }
                    if(contactGroups.TryGetValue((source.Index,pawn.Index),out var previous) && ticks-previous.tick<=2)
                        info.HitGroupId=previous.group;
                }
                return HookResult.Continue;
            }
            // Native fire supplies the visuals; area damage is already on the referee tape.
            if (info.Inflictor.Value?.DesignerName=="inferno") return HookResult.Handled;
            if (timedFire != null && !measureRecoil && info.Attacker.Value is { } attacker) {
                int source = Array.FindIndex(actors, p => p.PlayerPawn.Value?.Index == attacker.Index);
                int victim = Array.FindIndex(actors, p => p.PlayerPawn.Value?.Index == pawn.Index);
                if (source >= 0 && victim >= 0) {
                    contactGroups[(attacker.Index,pawn.Index)]=(ticks,info.GetHitGroup());
                    Log($"contact {ticks-FirstTick} {source} {victim}");
                    Log($"contact_group {ticks-FirstTick} {source} {victim} {(int)info.GetHitGroup()}");
                }
            }
            return HookResult.Handled;
        });
        RegisterEventHandler<EventBulletImpact>((e,_) => {
            if ((measureRecoil || auditCamera) && actors != null && e.Userid?.PlayerPawn.Value is { } pawn) {
                int seat = Array.FindIndex(actors, p => p.Slot == e.Userid.Slot);
                var pos = pawn.AbsOrigin;
                if (seat >= 0 && pos != null)
                    Log(FormattableString.Invariant($"impact {ticks-FirstTick} {seat} {e.X:F2} {e.Y:F2} {e.Z:F2} eye {pos.X:F2} {pos.Y:F2} {pos.Z+pawn.ViewOffset.Z:F2} angles {pawn.EyeAngles.X:F3} {pawn.EyeAngles.Y:F3}"));
            }
            return HookResult.Continue;
        });
        RegisterEventHandler<EventPlayerDeath>((e,_) => {
            Log("native death " + Server.TickCount + " " + e.Attacker?.PlayerName + " > " + e.Userid?.PlayerName + " " + e.Weapon);
            return HookResult.Continue;
        });
        RegisterEventHandler<EventPlayerHurt>((e,_) => {
            var pawn=e.Userid?.PlayerPawn.Value;
            if(ticks<FirstTick || pawn?.AbsOrigin==null || e.Health<=0 || e.DmgHealth<=0) return HookResult.Continue;
            if(e.Attacker?.PlayerPawn.Value?.AbsOrigin is Vector from && !string.IsNullOrEmpty(e.Weapon)
                    && !IsUtilityWeapon(e.Weapon) && e.Attacker!=e.Userid) {
                var to=pawn.AbsOrigin;
                var dir=from-to;
                float size=Math.Max(1f,(float)Math.Sqrt(dir.X*dir.X+dir.Y*dir.Y));
                var height=e.Hitgroup==1?65f:e.Hitgroup==6 || e.Hitgroup==7?23f:48f;
                WorldEffect(HitEffect,new Vector(to.X+dir.X/size*11,to.Y+dir.Y/size*11,to.Z+height),28);
            }
            Log($"hurt {ticks-FirstTick} {e.Userid.PlayerName} {e.Health} {e.DmgHealth} {e.Hitgroup}");
            return HookResult.Continue;
        });
        RegisterEventHandler<EventWeaponFire>((e,_) => {
            if (timedFire == null && actors != null && e.Userid != null) {
                int seat = Array.FindIndex(actors, p => p.Slot == e.Userid.Slot);
                if (seat >= 0) lastBurstShot[seat] = ticks;
            }
            if (timedFire != null && e.Userid != null && !smokeBots.Any(p => p.Slot == e.Userid.Slot) && !IsUtilityWeapon(e.Weapon))
                Log($"fire {ticks-FirstTick} {e.Userid.PlayerName} {e.Weapon}");
            return HookResult.Continue;
        });
        RegisterEventHandler<EventHegrenadeDetonate>((e,_) => {
            if(utilities.Any(q=>q.captureEngineThrow))
                Log(FormattableString.Invariant($"practice_burst {ticks-FirstTick} {e.Entityid} {e.X:F3} {e.Y:F3} {e.Z:F3}"));
            return HookResult.Continue;
        });
        RegisterEventHandler<EventSmokegrenadeDetonate>((e,_) => {
            Log(FormattableString.Invariant($"smoke_detonate tick={ticks-FirstTick} pos=({e.X:F1},{e.Y:F1},{e.Z:F1})"));
            return HookResult.Continue;
        });
        RegisterListener<Listeners.OnEntitySpawned>(ent => {
            if (ent.DesignerName=="inferno" && ignitingFire!=null)
                ignitingFire.flames=ent.As<CInferno>();
            if (ignitingFire==null) SuppressPresentationThrow(ent);
            if (ent.DesignerName == "smokegrenade_projectile" && pendingSmokePos.Count > 0)
            {
                Server.NextFrame(() => {
                    if (ent.IsValid && pendingSmokePos.Count>0)
                    {
                        var proj = ent.As<CSmokeGrenadeProjectile>();
                        var thrower = proj.Thrower.Value;
                        if(thrower == null || !pendingSmokePos.TryGetValue(thrower.Index,out var pending) || pending.Count==0) return;
                        var (target,until) = pending.Dequeue();
                        if (pending.Count==0) pendingSmokePos.Remove(thrower.Index);
                        if (ticks-FirstTick>=until) { proj.Remove(); return; }
                        if (until!=int.MaxValue) {
                            if (!smokeEnds.TryGetValue(until,out var list)) smokeEnds[until]=list=new();
                            list.Add(proj);
                        }
                        // The visible flight has already landed on the referee's
                        // mark. A second free fall here delays clouds on ledges.
                        proj.MoveType = MoveType_t.MOVETYPE_NONE;
                        proj.ActualMoveType = MoveType_t.MOVETYPE_NONE;
                        proj.Teleport(target, new QAngle(0, 0, 0), new Vector(0, 0, 0));
                        Log($"smoke_proj_snapped tick={ticks-FirstTick} pos=({target.X:F1},{target.Y:F1},{target.Z:F1})");
                    }
                });
            }
        });
        RegisterListener<Listeners.OnTick>(Tick);
    }

    private void PlantRecordedBomb(JsonElement cue)
    {
        var pos=cue.GetProperty("position");
        var site=cue.GetProperty("site").GetInt32();
        var origin=new Vector(pos[0].GetSingle(),pos[1].GetSingle(),pos[2].GetSingle());
        // Entity state encodes A/B as 0/1. Game events use the map trigger's index.
        var trigger=Utilities.FindAllEntitiesByDesignerName<CBombTarget>("func_bomb_target")
            .OrderBy(t => {
                var center=t.AbsOrigin + (t.Collision.Mins+t.Collision.Maxs)*.5f;
                var delta=center-origin;
                return delta.X*delta.X+delta.Y*delta.Y+delta.Z*delta.Z;
            }).First();
        bombTarget=(int)trigger.Index;
        planted=Utilities.CreateEntityByName<CPlantedC4>("planted_c4");
        planted.Teleport(origin);
        planted.DispatchSpawn();
        planted.BombTicking=true;
        planted.BombSite=site;
        // In the pinned CS2 build the final tone precedes the native blast by about a second.
        float finalTone=roundEnd==RoundEndReason.TargetBombed ? 1f : 0f;
        planted.C4Blow=Server.CurrentTime+(cue.GetProperty("fuse").GetInt32()-(ticks-FirstTick))/64f-finalTone;
        if (cue.TryGetProperty("duration",out var duration)) planted.TimerLength=duration.GetSingle();
        Utilities.SetStateChanged(planted,"CPlantedC4","m_nBombSite");
        Utilities.SetStateChanged(planted,"CPlantedC4","m_flTimerLength");
        Utilities.SetStateChanged(planted,"CPlantedC4","m_flC4Blow");
        var rules=Utilities.FindAllEntitiesByDesignerName<CCSGameRulesProxy>("cs_gamerules").First().GameRules;
        rules.BombPlanted=true;
        rules.BombDefused=false;
        if (cue.GetProperty("announce").GetBoolean()) {
            var ev=new EventBombPlanted(true){Site=bombTarget};
            if (cue.GetProperty("planter") is { ValueKind: JsonValueKind.Number } id) ev.Userid=actors[id.GetInt32()];
            ev.FireEvent(false);
        }
        Log($"bomb_entity {ticks-FirstTick} site={site} trigger={bombTarget}");
    }

    public override void OnAllPluginsLoaded(bool hotReload) => controls = Bots.Get();

    // In the offline re-enactment each Deagle generates a different kick in
    // each take. Sample this take before the replay camera eases into a shot.
    private void StagePistolView(int tick)
    {
        if (measureRecoil) return;
        const int lead = 5;
        foreach (var shot in timedFire[tick+lead])
        {
            if (shot[3].GetString() != "weapon_deagle") continue;
            int seat = shot[1].GetInt32();
            int gap = ticks+lead-lastBurstShot[seat];
            if (gap <= lead || gap > 48) continue;
            var actor = actors[seat];
            var pawn = actor.PlayerPawn.Value;
            var punch = pawn?.AimPunchServices;
            if (punch == null || pawn.WeaponServices?.ActiveWeapon.Value?.DesignerName != "weapon_deagle") continue;
            var angle = punch.PredictableBaseAngle;
            var speed = punch.PredictableBaseAngleVel;
            float x = angle.X, y = angle.Y, vx = speed.X, vy = speed.Y;
            // The sampled base can refresh between bullets. In this 64 Hz recorder
            // it is stamped two ticks past the server command. Use the actual base
            // timestamp and the sub-tick phase measured in the pistol fixture.
            const int commandDelay = 2;
            const float phase = .35f;
            long sinceBase = (long)actor.TickBase - punch.PredictableBaseTick + lead + commandDelay;
            if (sinceBase < 1 || sinceBase > 48) continue;
            float age = sinceBase - punch.PredictableBaseTickInterpAmount + phase;
            // Integrate the two-dimensional camera spring with a midpoint velocity.
            // These coefficients only affect the offline camera, never referee shots.
            while (age > 0)
            {
                float dt = Math.Min(1f, age)/64f;
                float radius = MathF.Sqrt(x*x + y*y);
                float k = Math.Max(0f, MathF.Exp(-8f*dt) - 18f*dt/Math.Max(radius, .00001f));
                float h = MathF.Exp(-2.25f*dt);
                x = x*k + vx*h*dt;
                y = y*k + vy*h*dt;
                vx *= h*h;
                vy *= h*h;
                age -= 1f;
            }
            recoilSample ??= new Vector();
            recoilSample.X = -2f*x;
            recoilSample.Y = -2f*y;
            recoilSample.Z = tick + lead;
            script.Teleport(recoilSample,null,null);
            script.AcceptInput("RunScriptInput",activator:pawn,caller:script,value:"pistol_view");
            if (auditCamera) Log(FormattableString.Invariant($"pistol_view {tick+lead} {seat} {-2f*x:F4} {-2f*y:F4} {gap} {sinceBase}"));
        }
    }

    // The judge supplies the intended aim. Reconstruct a small delayed mouse
    // correction from this pawn's own engine punch, in absolute view angles.
    private void ApplySprayControl()
    {
        for (int i=0; i<actors.Length; i++)
        {
            var pawn = actors[i].PlayerPawn.Value;
            var gun = pawn?.WeaponServices?.ActiveWeapon.Value;
            if (pawn == null || pawn.Health <= 0 || gun == null ||
                gun.DesignerName is not ("weapon_ak47" or "weapon_m4a1" or "weapon_mp9" or "weapon_mac10"))
            {
                pullPitch[i] = pullYaw[i] = 0;
                lastBurstShot[i] = -1000;
                continue;
            }
            var punch = pawn.AimPunchServices?.PredictableBaseAngle;
            if (punch == null) continue;
            int age = ticks-lastBurstShot[i];
            // Use recent impulses only: the network base sample can outlive its
            // visible kick. Release smoothly when the burst stops.
            float envelope = Math.Clamp((14-age)/7f,0f,1f);
            float desiredPitch = Math.Clamp(-punch.X*1.25f,-8f,8f)*envelope;
            float desiredYaw = Math.Clamp(-punch.Y*1.25f,-5f,5f)*envelope;
            pullPitch[i] += .24f*(desiredPitch-pullPitch[i]);
            pullYaw[i] += .24f*(desiredYaw-pullYaw[i]);
            if (Math.Abs(pullPitch[i])+Math.Abs(pullYaw[i]) < .025f) continue;
            // RunScriptInput passes two entities. Use the invisible script's
            // origin for the two scalar values and the activator for identity.
            // VScript applies this offset once to its authoritative base gaze.
            recoilSample ??= new Vector();
            recoilSample.X = pullPitch[i];
            recoilSample.Y = pullYaw[i];
            script.Teleport(recoilSample,null,null);
            script.AcceptInput("RunScriptInput",activator:pawn,caller:script,value:"spray");
            if (auditCamera && age==1)
                Log($"camera {ticks-FirstTick} {actors[i].PlayerName} eyes {pawn.EyeAngles.X:F2} pull {pullPitch[i]:F2} yawPull {pullYaw[i]:F2}");
        }
    }

    private void Tick()
    {
        if (Server.MapName != "de_dust2" && Server.MapName != "de_inferno") return;
        ticks++;
        if (ticks == 64)
        {
            // The replay supplies each gun. A pickup from an eliminated pawn can
            // otherwise move the recorded primary to the holster during a duel.
            Server.ExecuteCommand("mp_death_drop_gun 0");
            Server.ExecuteCommand("sv_cheats 1; sv_hibernate_when_empty 0; bot_join_after_player 0; mp_limitteams 0; mp_autoteambalance 0; mp_autokick 0; mp_tkpunish 0; mp_freezetime 0; mp_warmup_end; mp_ignore_round_win_conditions 1; bot_stop 1; bot_dont_shoot 0; bot_quota_mode normal; bot_quota 10; mp_solid_teammates 0; mp_respawn_on_death_ct 0; mp_respawn_on_death_t 0; mp_spawnprotectiontime 0");
        }
        if (ticks == 320)
        {
            Log("spawn on " + Server.MapName);
            script = Utilities.CreateEntityByName<CBaseEntity>("point_script");
            using var values = new CEntityKeyValues();
            values.SetString("cs_script", "maps/scripts/dust_native.vjs");
            values.SetString("targetname", "dust_league_script");
            script.DispatchSpawn(values);
            Log("script " + script.Index + " players " + string.Join(",",Utilities.GetPlayers().Select(p=>p.PlayerName)));
        }
        if (ticks == 512)
        {
            actors = Utilities.GetPlayers().Where(p => p.IsBot && p.PawnIsAlive && (p.TeamNum == 2 || p.TeamNum == 3))
                .OrderBy(p=>p.TeamNum).ThenBy(p=>p.Slot).ToArray();
            if(actors.Length != 10 || controls == null) throw new InvalidOperationException("Expected ten bots and BotController");
            for(int i=0;i<actors.Length;i++)
            {
                var p=actors[i];
                p.PlayerName=names == null ? (i<5?"TIDE-":"SOLAR-")+i : names[i];
                Utilities.SetStateChanged(p,"CBasePlayerController","m_iszPlayerName");
                controls.Lock(p.Slot,LockKind.All);
            }
            scriptedDamage=true;
            try { script.AcceptInput("RunScriptInput",value:"start"); }
            finally { scriptedDamage=false; }
        }
        if ((hasRig || hasSmokes) && ticks == 520)
        {
            int extraQuota = 10 + (hasRig ? 1 : 0) + smokeLanes;
            Server.ExecuteCommand($"bot_quota {extraQuota}");
        }
        if (hasRig && ticks >= 520 && ticks < FirstTick && rig == null)
        {
            var extra = Utilities.GetPlayers().FirstOrDefault(p => p.IsBot && p.TeamNum >= 2 &&
                actors.All(a => a.Slot != p.Slot) && smokeBots.All(b => b.Slot != p.Slot));
            if (extra != null && extra.PawnIsAlive)
            {
                rig=extra;
                rig.PlayerName="Broadcast-Camera";
                Utilities.SetStateChanged(rig,"CBasePlayerController","m_iszPlayerName");
                controls.Lock(rig.Slot,LockKind.All);
                var pawn=rig.PlayerPawn.Value;
                // SourceTV must still transmit this pawn to attach the spectator.
                pawn.Effects |= 0x10u; // EF_NOSHADOW
                Utilities.SetStateChanged(pawn,"CBaseEntity","m_fEffects");
                pawn.AcceptInput("DisableShadow");
                script.AcceptInput("RunScriptInput",activator:pawn,value:"rig");
            }
            else if (extra != null && ticks%16==0) extra.Respawn();
        }
        if (hasSmokes && ticks >= 520 && ticks < FirstTick && smokeBots.Count < smokeLanes)
        {
            var extra = Utilities.GetPlayers().FirstOrDefault(p => p.IsBot && p.TeamNum >= 2 &&
                actors.All(a => a.Slot != p.Slot) && (rig == null || p.Slot != rig.Slot) && smokeBots.All(b => b.Slot != p.Slot));
            if (extra != null && extra.PawnIsAlive)
            {
                var smokeBot = extra;
                smokeBots.Add(extra);
                smokeBot.PlayerName = smokeBots.Count == 1 ? "Smoke-Rig" : $"Smoke-Rig-{smokeBots.Count}";
                Utilities.SetStateChanged(smokeBot, "CBasePlayerController", "m_iszPlayerName");
                controls.Lock(smokeBot.Slot, LockKind.All);
                smokeBot.RemoveWeapons();
                var pawn = smokeBot.PlayerPawn.Value;
                if (pawn != null)
                {
                    // The pawn only produces a stock projectile. SourceTV can still
                    // interpolate a player model even when EF_NODRAW is set.
                    pawn.GravityScale = 0;
                    pawn.Effects |= 0x10u | 0x20u; // EF_NOSHADOW | EF_NODRAW
                    Utilities.SetStateChanged(pawn, "CBaseEntity", "m_fEffects");
                    pawn.AcceptInput("DisableShadow");
                    pawn.Teleport(new Vector(0, 0, -4000), new QAngle(85, 0, 0), new Vector(0, 0, 0));
                }
                Log($"smoke_bot_ready slot={smokeBot.Slot}");
            }
            else if (extra != null && ticks%16==0) extra.Respawn();
        }
        if (ticks == 640) {
            if (timedFire != null) Server.ExecuteCommand("weapon_accuracy_nospread 1");
            Server.ExecuteCommand("tv_record dust_native_b");
        }
        int finalTick = FirstTick + ((clip.GetArrayLength()-1)*64+4)/5;
        int winTick = decisionTick ?? finalTick;
        if (bombCue is { } cue) {
            int spawnTick=cue.GetProperty("tick").GetInt32();
            if (spawnTick==0 && !cue.GetProperty("announce").GetBoolean() && roundEnd==RoundEndReason.TargetBombed)
                spawnTick=Math.Min(0,cue.GetProperty("fuse").GetInt32()-80);
            if (ticks-FirstTick==spawnTick) PlantRecordedBomb(cue);
        }
        if (planted?.IsValid == true && ticks==winTick && roundEnd!=RoundEndReason.TargetBombed) {
            planted.BombTicking=false;
            planted.BombDefused=roundEnd==RoundEndReason.BombDefused;
            Utilities.SetStateChanged(planted,"CPlantedC4","m_bBombTicking");
            Utilities.SetStateChanged(planted,"CPlantedC4","m_bBombDefused");
            if (planted.BombDefused) {
                var rules=Utilities.FindAllEntitiesByDesignerName<CCSGameRulesProxy>("cs_gamerules").First().GameRules;
                rules.BombDefused=true;
                rules.BombPlanted=false;
                var ev=new EventBombDefused(true){Site=bombTarget};
                if (bombCue.Value.TryGetProperty("defuser",out var seat)) ev.Userid=actors[seat.GetInt32()];
                ev.FireEvent(false);
            } else planted.Remove();
        }
        int damageDelay = timedFire == null ? 0 : 1;
        if (smokeEnds.Remove(ticks-FirstTick,out var expiring)) {
            foreach (var cloud in expiring) {
                if (cloud.IsValid) {
                    Log($"smoke_end {ticks-FirstTick} {cloud.Index}");
                    cloud.Remove();
                }
            }
        }
        if (actors != null && ticks >= FirstTick-32 && ticks <= finalTick+recordTail)
            PlayUtility(ticks-FirstTick);
        if (ticks >= FirstTick-16 && ticks < FirstTick && actors?.Length == 10)
            ReplayScopes(ticks - FirstTick);
        // Early smoke cues are prepared during SourceTV preroll.
        if (hasSmokes && ticks >= FirstTick-101 && ticks <= finalTick)
        {
            int relTick = ticks - FirstTick;
            foreach (var job in smokeJobs)
            {
                if (relTick != job.prepTick && relTick != job.throwTick) continue;
                if (job.lane >= smokeBots.Count || !smokeBots[job.lane].PawnIsAlive) {
                    Log($"smoke_helper_missing lane={job.lane} tick={relTick}");
                    continue;
                }
                var smokeBot = smokeBots[job.lane];
                var spawn = smokeBot.PlayerPawn.Value;
                if (relTick == job.prepTick && spawn != null)
                {
                    smokeBot.RemoveWeapons();
                    smokeBot.GiveNamedItem("weapon_smokegrenade");
                    spawn.Effects |= 0x10u | 0x20u;
                    Utilities.SetStateChanged(spawn, "CBaseEntity", "m_fEffects");
                    // Keep the helper outside the playing area. Only the
                    // projectile is moved to the recorded landing position.
                    spawn.Teleport(new Vector(0, 0, -4000), new QAngle(85f, 0f, 0f), new Vector(0, 0, 0));
                    Log($"smoke_prep tick={relTick} pos=({job.x:F1},{job.y:F1},{job.z:F1})");
                }
                else if (relTick == job.throwTick && spawn != null)
                {
                    var inv = spawn.WeaponServices;
                    var nade = inv?.ActiveWeapon.Value;
                    if (nade != null)
                    {
                        nade.NextPrimaryAttackTick = 0;
                        nade.NextPrimaryAttackTickRatio = 0;
                        nade.NextSecondaryAttackTick = 0;
                        nade.NextSecondaryAttackTickRatio = 0;
                        nade.Effects |= 0x20u;
                        Utilities.SetStateChanged(nade, "CBaseEntity", "m_fEffects");
                    }
                    if (inv != null) inv.As<CCSPlayer_WeaponServices>().NextAttack = 0;
                    if (!pendingSmokePos.TryGetValue(spawn.Index, out var queue))
                        pendingSmokePos[spawn.Index] = queue = new();
                    queue.Enqueue((new Vector(job.x, job.y, job.z + 6f),job.until));
                    controls.InjectUsercmd(smokeBot.Slot, 2048, 120);
                    Log($"smoke_throw tick={relTick} hasNade={nade?.DesignerName}");
                }
            }
        }
        if (ticks >= FirstTick && ticks <= finalTick+damageDelay && actors?.Length == 10)
        {
            // The game consumes the requested button on its following command tick.
            int frame=Math.Min(clip.GetArrayLength()-1,(ticks-FirstTick+1)*5/64);
            if(jumpCommands != null)
                foreach(var job in jumpCommands[ticks-FirstTick]) {
                    int seat=job[1].GetInt32();
                    var actor=actors[seat];
                    if(actor.PawnIsAlive) {
                        jumpMoves[seat]=(controls.StartUsercmdMovement(actor.Slot,0,0),FirstTick+job[4].GetInt32(),
                                         job[2].GetSingle(),job[3].GetSingle());
                        if(job.GetArrayLength()>5) {
                            if(job.GetArrayLength()>9 && job[9].GetString()=="ground_buffer") {
                                pendingJumps[seat]=ticks+6;
                            } else {
                                controls.InjectUsercmd(actor.Slot,2,32);
                                Log($"jump {ticks-FirstTick} {seat}");
                            }
                        }
                    }
                }
            // A runner can be airborne for a few ticks on a descending
            // sidewalk. A jump edge sent there is discarded by CS2.
            foreach (var (seat, deadline) in pendingJumps.ToArray()) {
                var actor = actors[seat];
                var pawn = actor.PlayerPawn.Value;
                if (!actor.PawnIsAlive || pawn == null || ticks>deadline) {
                    pendingJumps.Remove(seat);
                } else if ((pawn.Flags & 1u) != 0) {
                    controls.InjectUsercmd(actor.Slot,2,32);
                    Log($"jump {ticks-FirstTick} {seat}");
                    pendingJumps.Remove(seat);
                }
            }
            if(jumpDucks != null)
                foreach(int seat in jumpDucks[ticks-FirstTick])
                    if(actors[seat].PawnIsAlive) controls.InjectUsercmd(actors[seat].Slot,4,340);
            foreach(var (seat,move) in jumpMoves.ToArray()) {
                var actor=actors[seat];
                var pawn=actor.PlayerPawn.Value;
                var pos=pawn?.AbsOrigin;
                if(ticks>=move.end || pos==null || !actor.PawnIsAlive) {
                    controls.CancelUsercmdMovement(actor.Slot,move.token);
                    jumpMoves.Remove(seat);
                    continue;
                }
                double dx=move.x-pos.X,dy=move.y-pos.Y;
                double yaw=pawn.EyeAngles.Y*Math.PI/180;
                double gain=1/Math.Max(11,Math.Sqrt(dx*dx+dy*dy));
                controls.UpdateUsercmdMovement(actor.Slot,move.token,
                    (float)((dx*Math.Cos(yaw)+dy*Math.Sin(yaw))*gain),
                    (float)((-dx*Math.Sin(yaw)+dy*Math.Cos(yaw))*gain));
            }
            ReplayScopes(ticks - FirstTick);
            if(timedFire != null)
            {
                StagePistolView(ticks-FirstTick);
                foreach(var shot in timedFire[ticks-FirstTick])
                {
                    int seat = shot[1].GetInt32();
                    var shooter = actors[seat];
                    var inventory = shooter.PlayerPawn.Value?.WeaponServices;
                    var gun = inventory?.ActiveWeapon.Value;
                    if (gun == null) continue;
                    // The nearest 64 Hz tick may precede a game's fractional
                    // cooldown by a few milliseconds. The referee already checked it.
                    gun.NextPrimaryAttackTick = 0;
                    gun.NextPrimaryAttackTickRatio = 0;
                    gun.Clip1 = shot[2].GetInt32();
                    inventory.As<CCSPlayer_WeaponServices>().NextAttack = 0;
                    if (gun.DesignerName == "weapon_awp")
                    {
                        var pawn = shooter.PlayerPawn.Value;
                        Log($"awp_shot {ticks-FirstTick} {seat} {(pawn.IsScoped ? 1 : 0)} {gun.As<CCSWeaponBaseGun>().ZoomLevel}");
                    }
                    controls.InjectUsercmd(shooter.Slot,1,30);
                    lastBurstShot[seat] = ticks;
                }
            }
            else if(frame!=lastFrame)
            {
                foreach(var shot in clip[frame].GetProperty("shots").EnumerateArray())
                {
                    var shooter = actors[shot[0].GetInt32()];
                    var token=controls.InjectUsercmd(shooter.Slot,1,30);
                    if(token<0) Log("button rejected for " + shooter.PlayerName);
                }
                lastFrame=frame;
            }
            // A same-tick trade must give both game commands a chance to fire
            // before the replay applies the two deaths.
            if(ticks >= FirstTick+damageDelay) {
                if (timedFire == null) ApplySprayControl();
                scriptedDamage=true;
                try { script.AcceptInput("RunScriptInput",value:"step"); }
                finally { scriptedDamage=false; }
            }
            if (timedFire != null) script.AcceptInput("RunScriptInput",value:"sightline");
            if (defuseTaps != null && ticks >= FirstTick+damageDelay)
                foreach (int seat in defuseTaps[ticks-FirstTick-damageDelay]) {
                    actors[seat].PlayerPawn.Value.EmitSound("c4.disarmstart");
                    Log($"defuse_tap {ticks-FirstTick-damageDelay} {seat}");
                }
            if (auditCamera) LogMotion(ticks-FirstTick);
            if (jumpSamples!=null)
                foreach(int seat in jumpSamples[ticks-FirstTick]) {
                    var pawn=actors[seat].PlayerPawn.Value;
                    if(pawn?.AbsOrigin is Vector at && pawn.Health>0)
                        Log(FormattableString.Invariant($"jump_sample {ticks-FirstTick} {seat} {at.Z:F2} {pawn.Flags} {pawn.AbsVelocity.Z:F2}"));
                }
        }
        bool waitForBlast = bombCue.HasValue && roundEnd==RoundEndReason.TargetBombed;
        if (!roundFinished && roundEnd.HasValue && ticks >= winTick+damageDelay+1 &&
                (!waitForBlast || bombExploded)) {
            var rules = Utilities.FindAllEntitiesByDesignerName<CCSGameRulesProxy>("cs_gamerules").First().GameRules;
            roundFinished=true;
            rules.TerminateRound(12f,roundEnd.Value);
        }
        if (ticks == finalTick+recordTail)
        {
            Log($"tape_span {ticks - (FirstTick + damageDelay)}");
            Server.ExecuteCommand("tv_stoprecord");
        }
        if (ticks == finalTick+recordTail+128) { Log("finished"); Server.ExecuteCommand("quit"); }
    }
}
