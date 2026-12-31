# CS2Sim

[简体中文](README.md) | **English**

CS2Sim is the 5v5 match simulator used in the AI CS Major. Write a player in Python, pit two teams against each other on Dust II or Inferno, and save the shots, grenades, economy and team radio to a JSON replay. You can then pick a round and record it as a SourceTV demo (`.dem`) to watch in Counter-Strike 2.

Each player makes a decision every 200 milliseconds. Regulation uses MR12. Teams switch sides after round 12. The first team to reach 13 wins. A 12–12 score ends in a draw by default. Add `--overtime 4` to play up to four MR3 periods.

**2.5.4** [Movement](docs/protocol.md) now lets players recover their route across floor seams after contact. When two moving teammates block each other and standard detours fail, one can step aside on verified ground. Stationary teammates keep their positions. Existing scripts need no changes.

**2.5.3** [Flashbangs](docs/protocol.md) prevent players from seeing enemies or shooting during full white. Normal aiming resumes as soon as full white ends, with no accuracy penalty during the visual fade. Flashes that cause no full white leave a held angle intact.

**2.5.2** [Throwing on the move](docs/protocol.md#边跑边投). Use the existing smoke, flash, HE and fire actions while running or walking. During preparation, `wait` keeps the current movement. The referee checks the actual release position. Use `hold` to stop before a stationary throw.

**2.5.1** [Directional aim](docs/aim-research.md). Visual shots use correlated Gaussian offsets calibrated with median absolute deviations from professional demos. Rifle tracking limits extreme upward errors. AWP `hit_pct` queries use finer sampling. The bot API stays compatible on both maps in Standard and Pro. A seed can produce different outcomes across versions.

**2.4.5** [Lineup expansion](docs/utility.md). Recorded throws can land on props outside the walking graph. Airbursts keep the recorded 3D position. New smoke landings have dedicated server samples. The opening catalogue groups similar effects and keeps all previous lineups. Other throws appear at their launch positions in `me.lineup_variants`.

**2.4.4** [Visible fire cells](docs/fire-cells.md). Player scripts can read the visible part of a spreading lineup fire in `me.zones`. Walls and smoke obscure individual cells. Use `me.in_fire` to check contact even when blinded.

**2.4.3** [Measured fire spread](docs/fire-cells.md). All 32 Dust II and 28 Inferno fire lineups use 3D fire cells from professional demos or dedicated server measurements. The referee checks spread timing, height and cover. Smoke can extinguish part of a fire. Direct throws retain their previous rules.

**2.4.2** [Inferno balcony route](docs/inferno.md#草车上二楼). Both teams can climb from Short or Pit via the barrel and truck cab, then vault the balcony railing. The native DEM recorder supports both the original and updated Inferno navigation files.

**2.4.1** [Fire damage and bullet tagging](docs/hit-response.md). Fire damage ramps up with the age of the fire, reaching 8 HP per 0.2 seconds after about two seconds. Fire does not slow players. Bullet hits temporarily reduce ground speed based on the attacking weapon, held equipment and time between hits. Both maps use the same rules in Standard and Pro.

**2.4.0** [Weapon timing and calibration](docs/calibration-2.4.md). Switching, drawing a pickup, returning from a grenade and reloading use per-weapon timing. Reloads discard the rounds left in the old magazine. Updated target acquisition, hit regions, smoke sprays and the Glock-18, MAC-10 and Desert Eagle curves. Removed the radio accuracy penalty. AWP first shots from a held angle use timing, aim error and tracking data from professional demos.

**2.3.0** The sound system uses CS2 game data to calibrate gunfire, footstep and defuse ranges. Players can read the weapon, approximate bearing and distance band from `obs["gunshots"]` and decide whether to turn. This applies to Standard and Pro on Dust II and Inferno. [Hearing rules and example](docs/protocol.md#枪声与脚步)

Dust II and Inferno now use the same referee, including shooting, cover, sound-guided sprays and grenade flight validation. Dust II remains the default. [Inferno setup and cross-map checks](docs/inferno.md)

**2.2.0** Dust II has 140 throws sampled from match demos. Short direct throws check the map along the flight arc. Long and banked throws require a recorded setup. Read targets from the opening board and stay in position until release. [Lineups and migration](docs/utility.md)

**2.1.3** Fixed an issue where the chest intercepted every shot aimed at the head from a steep uphill angle. Standard and Pro now sample several heights on the head and use the first body part struck by the selected ray. [Uphill shots](docs/protocol.md#掩体与命中部位)

**2.1.2** Standard and Pro both check which body parts are exposed. If only the head is visible, cover stops shots aimed at the body. The estimated `hit_pct` reflects this change. [Cover rules](docs/protocol.md#掩体与命中部位)

**2.1.1** Standard and Pro report `me.in_fire` even when a player faces away from the fire. Active patches the player touched remain in `me.zones` while the player is alive. `me.damage_taken` gives actual HP lost by damage type on the previous tick. Each living ally in `obs["teammates"]` now includes current `hp` every tick.

**2.1.0** Standard remains the default. Add `--pro` to keep notes for each individual player across rounds, side switches and overtime on one map. Each new map starts empty, even within a BO3.

**2.0.4** Each living ally in `obs["teammates"]` now includes `yaw` in degrees, just like `me.yaw`. All ten seats receive the previous tick’s eliminations in `obs["killfeed"]`, even after death. Each entry has `killer` (seat ID or `None` for C4), `victim`, `weapon`, `name`, `headshot` and `teamkill`. Store events in `memory` for a round history. Neither feature costs a radio call.

**2.0.3** Orders from CT spawn to the A bombsite normally take the ramp. Target `ENTRANCES["short"]` to climb the crates toward A Short, or node `1587` to stop on the platform.

**2.0.2** Dust II players can now climb the crates from CT spawn to A Short. Existing `move` and `walk` orders automatically use the four jumps when the climb is the fastest route.

**2.0.1** keeps a defuse tap at its original position for four seconds. Through smoke the per-bullet hit probability drops linearly from 25% at contact to 5% at 800 units. Shots into empty space miss. Existing scripts keep using `shoot`. [Rules](docs/protocol.md)

**2.0.0** separates the simulation rules from map data. This distribution includes Dust II. Existing scripts can still use `map_dust2`, `dust2sim.py` and `dust_league.py`. New scripts can import `cs2_map`. Node IDs, economy, shooting and radio rules are unchanged. [Map adapter and compatibility notes](docs/map-packs.md)

**1.5.1** recalibrates per-shot hit probabilities for the AK-47 and M4A4 using [matches across seven maps](docs/rifle-sources.json) from the 2026 Cologne Major. Acquisition timing, damage, fire rates, other weapons and the player API are unchanged. Use the original referee version to reproduce an earlier match.

**1.5.0** adds [weapon drops and pickups](docs/protocol.md#掉枪捡枪和局后行动) on Dust II. Survivors can fight, retreat or recover guns for five seconds after the outcome is locked. A newly recovered gun takes one second to draw before firing. Survivors keep the actual weapon model across rounds. Existing scripts still work. Players can now use [team radio after death](docs/protocol.md#阵亡后如何报点).

**1.3.0** uses [measured smoke volumes](docs/smoke-volumes.md) at 310 Dust II landings and corrects DEM timing for closely spaced smoke grenades. A stationary AWP held on target for 200 ms can reach a 99% base hit chance on a fully exposed, centred opponent. Use `["knife"]` to run at 250 units/s and `["switch"]` to draw the original gun. The referee now resolves competing jumps to a shared Xbox landing. Existing scripts work unchanged. Simulating a match again can produce a different result.

**1.2.1** adds the Desert Eagle. Both sides can spend $700 with `["buy","deagle"]` and keep their primary. The pistol supports teammate transfers, saves and native DEM playback. Its shot and recovery parameters were calibrated on professional Dust II demos. Existing player scripts can run unchanged.

**1.2.0** ships a [C++17 and Cython referee](cpp/README.md). Python player scripts, map data and replay formats stay compatible. A teammate blocking an Xbox landing no longer causes an out-of-range trajectory read. Smoke can hide an incoming flashbang, but its burst can still blind players through smoke. Solid cover still blocks the burst. These fixes can change the outcome of rerun matches.

**1.1.7** connects Mid Doors and A Short via Xbox in both directions. Use `map_dust2.XBOX` to stop on top of the box. Blind shots at a heard defuse position are capped at 1% per bullet when smoke blocks sight. New DEM recordings also improve small camera turns and flashbang visibility.

**1.1.6** adds [standard Dust II lineups](dust2_pack.py). Look up the available setups in `me.lineups` and use the same throw actions as before. See the [seat example](docs/protocol.md#标准投掷).

**1.1.5** updates target acquisition, tracking and equipment recovery in the simulator. Switching targets starts a new acquisition timer while equipment state continues to recover. Existing scripts and maps still work. The same scripts and seed can produce different scores under different rules.

This release includes the visibility, smoke and single-player defuse changes from 1.1.4. A standard 16:9 camera has a 106.26° horizontal field of view. Smoke expands and fades, and it can obscure individual parts of a player. Visibility around corners can still differ from the game's volumetric smoke. See the [protocol and replay fields](docs/protocol.md).

## Run your first round

Download and unpack the source from [Dust2Sim](https://github.com/lshhhhhhh/Dust2Sim) or clone the repository. To reproduce a particular match, check the replay's `rules_revision` against the [version history](docs/versions.md). Open Windows PowerShell in the project root and use 64-bit Python 3.12. The development build requires a C++17 compiler. Recording a DEM also requires a local CS2 server.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install .
.venv\Scripts\python tools/import_map.py --download
.venv\Scripts\python cs2sim.py scrim --map dust2 --seed 100 --rounds 1 --replay out/match.json
```

If you already have the matching Windows wheel, replace `.` in the second command with its path. Keep the installed engine and source versions in sync. [Build and verification guide in Chinese](cpp/README.md)

The installer downloads about 67 MB of [Dust2Sim tables](https://github.com/lshhhhhhh/Dust2Sim/releases/download/v1.0.0/Dust2Sim-1.0.0-tables.zip) and [AWPy geometry](https://github.com/pnxenopoulos/awpy-data/releases/download/2000950/geometry.zip), verifies the files and installs them in `dust2/`. You can then train offline. If you downloaded both ZIPs manually, use `.venv\Scripts\python tools/import_map.py --archives Dust2Sim-1.0.0-tables.zip geometry.zip` instead of the download command. [Other map setup options in Chinese](docs/map-data.md)

The last command plays one round with [Easy Bot](easy_bot.py) in all ten slots and writes `out/match.json`. Omit `--rounds` to play a full regulation match.

**1.1.1 restores travel through B window in both directions.** Existing map data still works. Running `tools/import_map.py --download` or starting your first round builds the updated graph locally. Use `map_dust2.B_WINDOW` as a regular movement goal. The simulator handles takeoff and landing. Read the active graph from `obs["board"]["navigation"]` on turn zero.

## Play against Easy Bot

Copy [`easy_bot.py`](easy_bot.py) to `player.py` and edit `decide(obs, memory)`. This example starts your script in the five T slots and Easy Bot in the five CT slots.

```powershell
$lineup = @("player.py") * 5 + @("easy_bot.py") * 5
.venv\Scripts\python dust2sim.py scrim --lineup @lineup --seed 100 --replay out/training.json
```

At tick zero of each round, `obs["board"]` includes the sites, entrances and navigation file path. Import `XYZ` and `EDGES` from [`map_dust2.py`](map_dust2.py) to access node coordinates and neighbors. For example, `EDGES[obs["me"]["node"]]` lists the outgoing links from your current node. [Actions and observation fields in Chinese](docs/protocol.md)

During the buy phase a captain can return `{"action": ["buy", "armor"], "say": "ATTACK A"}` to buy armor and call an A attack. Teammates receive the message on the next tick. Standard resets `memory` after every round.

In Pro, store personal notes in `memory.setdefault("match_memory", {})`. Only this field persists. Use a JSON object with string keys, finite numbers and at most 65,536 bytes of compact UTF-8 JSON. Clearing the dictionary also deletes the notes. Notes are private to each seat and excluded from replays. Teammates still communicate by radio. When `obs["match"].get("mode") == "pro"`, `obs["match"]["previous"]` is either `None` or the previous round's number, winning team, reason and plant tick (`round`, `winner`, `reason`, `plant_turn`). Compare the winner to `obs["match"]["team"]` across side switches.

You can pass ten different script paths after `--lineup`. Add `--strict` to give each slot its own process and enforce response deadlines. Both modes execute the submitted Python code, so run third-party scripts in a controlled environment.

## Watch a round in CS2

The recorder uses a local Windows CS2 server. The tested setup uses server build 2000952 and the Visual Studio Roslyn C# compiler. Put the Metamod:Source, CounterStrikeSharp and BotController ZIPs listed in the setup guide into one directory. Prepare the server once, then select a round from the JSON replay. [Plugin versions and setup guide in Chinese](docs/native-replay.md)

```powershell
.venv\Scripts\python native/restore_renderer.py "path\to\CS2\game" "path\to\plugin-zips"
.venv\Scripts\python native/record_demo.py out/match.json out/round01.dem --round 1
```

Open the console in a matching CS2 client and enter `playdemo "path/to/round01.dem"`. The accompanying `.recording.json` lists the server build, discrepancies between native and simulated hits, and corrections to jumps and positions. [Recorder](native/record_demo.py) · [Server plugin](native/DustReplay.cs) · [Replay script](native/replay.js)

**Version 1.1.3 moves AWP zoom into DEM recording.** Bots use the normal `hold` and `shoot` actions. Version 1.3.0 adjusts the fitted model for a steady, centred AWP hold. The recorder schedules native zoom around movement, observed angles and shot times. These camera cues never affect match results. Older tapes with explicit zoom still play as recorded. Compare planned and native views in `awp_scope.shots`.

If a contact hits a different body part, the default export stops. Pass `--preview` to keep a review copy with the differences listed under `hitgroups.discrepancies`.

## Run the tests

```powershell
.venv\Scripts\python -m unittest discover -s tests
.venv\Scripts\python -m unittest discover -s native
node --test native/test_replay_motion.mjs native/test_replay_shots.mjs
```

The first command requires the local map data. The other two can run without it.

## License and credits

Original project code is available under the [MIT License](LICENSE). The ten-process scheduler is derived from meow-ai-arena. [Upstream source](https://github.com/chen-006/meow-ai-arena/blob/988f5b8718d7d1a9e56e7b54417e04721f5acdac/arena/core.py) · [Upstream license](upstream/LICENSE)

CS2 assets belong to their respective rights holders. Awpy, Metamod, CounterStrikeSharp and BotController are installed separately and retain their upstream licenses.
