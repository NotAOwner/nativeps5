# nativeps5

Play your own PlayStation 5 games natively on Apple silicon Macs. The game's x86-64 code is translated ahead of time into a native arm64 macOS program, linked against reimplemented system libraries and drawn through Vulkan on Metal.

It is not an emulator: there is no JIT and no interpreter. Nothing from any game is in this repository or in its component repositories, and the project is not affiliated with Sony Interactive Entertainment or any game publisher. "PlayStation" and "PS5" are trademarks of their owners.

[Games](#games) · [Limitations](#limitations) · [Where the project is](#where-the-project-is) · [Performance](#performance) · [How it fits together](#how-it-fits-together) · [Requirements](#requirements) · [How to play](#how-to-play) · [Contributing](#contributing) · [Acknowledgements](#acknowledgements) · [License](#license)

## Games

You need your own legally dumped copy of each game. Each game's note records the tested version and Mac, frame rates, settings and known issues.

| Game | Title ID | Version | Status |
|---|---|---|---|
| [ASTRO BOT](games/PPSA21564/README.md) | `PPSA21564` | 01.007 | **Supported (preview).** Title, world map and every level tried show a correct picture; controller works. Performance table below. |
| [ASTRO BOT (EU package)](games/PPSA21567/README.md) | `PPSA21567` | 01.019 | **Supported (preview), v1.5.0.** v1.5.0 runs Sky Garden at about 28.5 fps and the mana-tree level at about 28.9 fps in the M5 Pro test rig (v1.4.8: 21.2 and 19.6 fps; 540p, standing still; see [Performance](#performance)); new default upscaling is the game's own temporal upscale plus a light sharpen. Built from your own debug/fake-signed package, read in place (exFAT, FAT, NTFS or APFS drive). Same defaults as 01.007 (MetalFX 720p, automatic render scale), physics sub-steps, Apes level fix and world-map seeds re-found for 01.019; a shader list of 3,557 pipelines (v1.5.0; cold prepare 2,371 s = 40 min on an M5 Pro 16-core, 24 GB); Sky Garden 19.0 fps p50 at 97 % game speed on an M5 Pro in v1.4.6, first visit after a cold prepare (118 s run, n=1). Known issue (under investigation): a flat beige disc on the Apes plaza paving. Your 01.007 save carries over. Start here: [player guide and bring-up record](docs/astrobot-eu-01019.md). |
| [SAROS](games/PPSA07631/README.md) | `PPSA07631` | 01.005.002 | **Plays, not yet measured.** Builds and starts with v1.4.1 or later (v1.4.0 and v1.3.x could not build it). Unreal Engine 5.5, Kyty back end, MetalFX 720p scene to 4K. v1.5.0: a cold prepare passes (823 s on an M5 Pro 16-core, 24 GB; 777 pipelines replayed) and a 150 s start compiled 1 Metal library and 1 pipeline while playing (inside the allowance of 2 and 3); frame interval 30.2 ms in that pad smoke (v1.4.8: 30.4 and 31.3 ms), which sits at the 30 fps cap. On an M5 Pro, three 150 s player-path runs ended DONE_FIXED and a user played it in a level with a DualSense: it plays well. **Frame rate: not measured, no claim.** The warm shader list (1,392 shaders, 410 pipelines) is built behind the loading card on the first start (206 s on an M5 Pro from an empty cache; v1.4.4: about 10 minutes after the shader-compiler change, 9 min 46 s measured) and later starts compiled 0 shaders live. Needs about 16.5 GB of memory on the first start. Start it with `nps5 run PPSA07631 --play` (the .app skips the warm list). Since v1.4.7 `nps5 run` writes the game's scalability settings into its own settings file (needs `USERDATA` in `titles/PPSA07631.env`). |
| [Astro's Playroom](games/PPSA01325/README.md) | `PPSA01325` | 01.905.000 | **Preview, v1.4.7** (contributed by AsynchronousAI; v1.5.0: cold prepare passes in 701 s on an M5 Pro 16-core, 24 GB and a hub start compiles nothing while playing). Plays the opening, the DualSense tour and the hub; the worlds beyond the hub are not checked yet. v1.5.1: PlayStation Labo is lit with hardware ray tracing (M3 and later; contributed, nativeps5 #10) and the default render size is MetalFX spatial from a 1440p scene to 4K (with ray tracing: 25.3 ms per frame at 100 % game speed against 44.0 ms at 75 % at native 4K, M5 Pro, one run each). Render size in the Graphics menu: MetalFX spatial from a 1440p (default), 1080p or 720p scene to 4K, or native 4K, 1440p, 1080p, 720p. Touch pad from a DualSense, or the mouse (drag = one finger). Warm shader list from KytyPS5's upstream list: run `nps5 cache prepare PPSA01325` once. **Frame rate: not measured, no claim.** |
| [Rayman Legends Retold](games/PPSA34056/README.md) | `PPSA34056` | 01.000.000 | **Preview (bring-up), v1.5.1.** Your dump of 01.000.000, its folder or its `.pkg`. Plays the intro movies (VP9 in VideoToolbox), the title, the menus, saves and the levels on the Kyty back end, without ray tracing (the game's own `-noraytracing`) at 1080p output, with a 30 fps frame pacer (off: `--env KYTY_PACER=0`) and the game at real time (speed 1.00). M4 Pro, level 1: 27.1-27.2 ms per frame uncapped (about 37 fps), at the pacer 96-98 % of frames on 33.3 +-2 ms; 0 shaders compiled while playing after `nps5 cache prepare PPSA34056` (a static list of 2,740 pipelines). Memory guard 18432 MiB on 24 GB Macs, 16 GB Macs untested. The game's own fog per level (its injection pass put back under `-noraytracing`). Known issues: the church level may still strobe at times (greatly reduced, not proven gone), a one-frame geometry stretch on some first loads, some levels 20-35 % darker (no ray-traced ambient), no ray tracing. Start here: [game note](games/PPSA34056/README.md). |
| [SHINOBI: Art of Vengeance](games/PPSA19461/README.md) | `PPSA19461` | 01.200.000 | **Preview (bring-up), v1.5.2.** Your dump of 01.200.000, its folder or its `.pkg`. Unity IL2CPP player on the Kyty back end: the menus, saves and every stage start in the package were opened, with a 60 fps frame pacer (off: `--env KYTY_PACER=0`; uncapped 150 fps average in the first stage, p99 10.6 ms, M5 Pro). After `nps5 cache prepare PPSA19461` six of six stage starts compiled nothing while playing; later parts of the stages may still compile a few pipelines on a first visit. Footprint 6.5-7.7 GB. Known issues: one of 33 automated runs ended with a fault that did not repeat; no online features. Start here: [game note](games/PPSA19461/README.md). |
| [God of War Sons of Sparta](games/PPSA28997/README.md) | `PPSA28997` | 01.008 | **Playable.** Unity IL2CPP player: boots, plays the intro (press Cross to skip it), the title menu, a new game and the intro cutscene, and renders the first level (the Cyclops fight) correctly with HUD, text and parallax; about 88 fps uncapped (p99 22 ms) measured on an M4 Pro on 2026-11-23, and the v1.2.4 smoke run on an M5 Pro averaged about 115 fps (p50 8.0 ms). v1.5.0 rehearsal (M5 Pro 16-core GPU, 24 GB, player path, the Cross route): reached the first level (the Cyclops fight) in 172 s on a first, a second and a third start, no crash; the warm starts compiled 0 shaders, libraries or pipelines while playing (the first start compiles a few shaders: there is no shipped shader list for this title). Audio and a real-controller session are not verified; only the first level has been tried. |
| [Cronos: The New Dawn](games/PPSA24096/README.md) | `PPSA24096` | 01.010.000 | **Bring-up only, not supported.** Boots to the menu and into the game with a warm cache; no gameplay frame rate measured, no profile yet. |
| [A Game About Digging A Hole](games/PPSA30552/README.md) | `PPSA30552` | not recorded | **Bring-up, not finished.** On the AnyPS5 back end; the menu, intro cutscene and gameplay run. |

[games/README.md](games/README.md) explains the per-game profiles. Other titles are not supported; the translator is generic but each game needs its own profile and fixes.

## Limitations

### General

- **Preview software.** Apple silicon only. ASTRO BOT (01.007 `PPSA21564` and the EU package 01.019 `PPSA21567`) is the one supported title; verified on an M4 Pro and an M5 Pro (24 GB) with macOS 26 and 27. M1, M2 and M3 Macs are untested.
- **You need your own legally dumped copy** of the game; nothing from any game is here or in the components.
- **Memory:** 24 GB or more. `nps5 run` keeps a memory self-limit (about 18.9 GB on a 24 GB Mac) that is never raised for a scene. A 16 GB Mac will not run an ASTRO BOT level or SAROS. Since v1.4.7 the ASTRO BOT EU 01.019 memory trim (`MallocLargeCache=0`) is set only on 16 GB Macs, where memory is the limit.

### Per game

- **ASTRO BOT, memory:** entering "Apes on the Loose" right after other levels can end the game with exit code 86 (the memory self-limit) on 24 GB Macs. A footprint governor lowers the footprint (one measured run, no exit 86), but it is not proven to prevent it: restart and enter the level from the world map.
- **ASTRO BOT, level:** catching the ape very quickly at the end of "Apes on the Loose" can stop the level from finishing: let it run for a moment first. In Sky Garden the flower-pod switch does not pop up and the pull bar is already out, so that puzzle cannot be finished.
- **ASTRO BOT, picture:** PlayStation symbols look garbled in the warp from the world map into a level. Astro's visor cracks flickered now and then in the crash-landing close-up before v1.1 and were clean in the v1.1 checks. Levels not in the shipped shader list may still compile some shaders on first visit (short stutters).
- **SAROS:** frame rate not measured; needs about 16.5 GB on the first start; starting `SAROS.app` directly skips the warm shader list, use `nps5 run PPSA07631 --play`.
- **God of War Sons of Sparta:** only the intro and the first level have been played; audio and a real-controller session are not verified; no game profile folder (its settings live in the translator's Unity engine profile, which already sets the FMOD socket-option mapping, so nothing extra to enable).
- **Rayman Legends Retold:** preview; no ray tracing; measured on an M4 Pro only; known issues in its [game note](games/PPSA34056/README.md#known-issues).
- **SHINOBI: Art of Vengeance:** preview; stages beyond their first minutes are little tested; no online features; known issues in its [game note](games/PPSA19461/README.md#known-issues).
- **Cronos, A Game About Digging A Hole:** bring-up only, see the Games table.

### Platform and behaviour

- **Speed:** below the console's in most scenes; the GPU back end and, in the busiest levels, the CPU cost of draw submission are the limits. See the performance table.
- **First start:** rebuilds the shader cache (times under Performance). The first-start crash at the end of the loading card (an Apple Metal bug hit when MetalFX starts during the shader-archive save) is fixed since v1.4.2. SAROS: the first start with an empty cache opens and closes a small warm-up window by itself, which is not a crash.
- **macOS 27:** M4 Pro class and M5 class are checked by our OS gate; M6 class is not gated on macOS 27.
- **Saves:** early-preview data. Keep a backup of your save folder.
- **Controller:** DualSense, DualShock 4, Switch Pro and Xbox pads through SDL; DualSense haptics; motion controls need a pad with a gyro. Keyboard and mouse also work: the keyboard as a pad, the mouse as the right stick (F7) or the touch pad ([keys](docs/keyboard.md)).
- **No online features and no trophies.**

Details and causes: [ASTRO BOT known issues](games/PPSA21564/README.md#known-issues), [the SAROS note](games/PPSA07631/README.md) and the "Known limits" of each release in [CHANGELOG.md](CHANGELOG.md).

## Where the project is

The latest release is **v1.5.2** (see [release notes](https://github.com/computerguy526/nativeps5/releases/tag/v1.5.2) and [CHANGELOG.md](CHANGELOG.md) for every release). It is still a preview for people who are comfortable building from source and reading logs, but it is well past a proof of concept:

- **ASTRO BOT** is the reference title. The title screen, the world map and every level tried show a correct picture and play with a controller (DualSense haptics and motion included). Releases since v1.0 added physics that holds up at lower frame rates, an automatic 720p / 540p render scale, game speed that tracks real time (98 % in the Sky Garden check), our own verified Metal shaders for a large part of the game (hundreds of graphics and compute rows, chosen per GPU class: M4, M5 and M6 family), a warm shader list so first visits stutter less, and lower memory use.
- **ASTRO BOT EU 01.019** (`PPSA21567`, v1.4.6) builds from the package on an external drive (exFAT/NTFS supported) and has its own [guide](docs/astrobot-eu-01019.md). **v1.5.0 is the speed release for this build:** foliage wind level 1 and GI probes off by default and less memory (Sky Garden 47.2 -> 35.1 ms per frame, mana-tree level 51.0 -> 34.6 ms, footprint about 1.4 GB lower, M5 Pro 16-core GPU, 24 GB, test rig 540p standing still), the game's own temporal upscale plus a light sharpen as the default upscaling, a working pipeline start replay and a fix for live compiles after a second `nps5 cache prepare`; on an M4 Pro (20-core GPU, 24 GB) Sky Garden went 30.98 -> 22.83 ms per frame in one run each, same test rig (single runs; the mana-tree level is not measured there). v1.5.0 moves the translator and Kyty's code generation, so every title needs `nps5 build` and `nps5 cache prepare` again. v1.4.7 added the hair and skin physics time-step fix and a lower memory footprint for this build; it moves the translator, so every title needs `nps5 build` again.
- **SAROS** (Unreal Engine 5.5) builds with `nps5 build` and plays with a controller since v1.4.1, with a warm shader list since v1.4.2.
- **Astro's Playroom** (`PPSA01325`, v1.4.7 preview, contributed) plays into the hub with a touch pad from a DualSense or the mouse and a MetalFX scene upscale (from 1440p by default since v1.5.1); PlayStation Labo is lit with hardware ray tracing since v1.5.1.
- **Rayman Legends Retold** (`PPSA34056`, v1.5.1 preview) plays from the intro to the levels on the Kyty back end, with a static shader list (nothing compiles while playing after `nps5 cache prepare`) and a 30 fps frame pacer; see its [game note](games/PPSA34056/README.md).
- **SHINOBI: Art of Vengeance** (`PPSA19461`, v1.5.2 preview) plays its stages with a controller; see its [game note](games/PPSA19461/README.md).
- **Add-ons (DLC)** kept in a `DLC` folder beside the game are picked up by `nps5 build` (v1.5.2; unlock-type add-ons only).
- **Your dump as you have it:** a profile names a game version, and any dump of that version works, its folder or its `.pkg`, whatever form its eboot is in; `nps5 run` reads the rest from the package (v1.4.7).
- **Tooling for players**: `nps5 doctor`, `nps5 build`, `nps5 cache prepare`, `nps5 run --play`, `nps5 log`, `nps5 bug-report`, optional lossless game-folder compression, and per-Mac hardware presets. macOS 26 and macOS 27 are both checked (see [Requirements](#requirements)).
- **Every release is checked** by unit tests, a repository privacy check (`scripts/check.sh`: no game data, secrets or personal paths), a key guard for our Metal shader rows, and a rehearsal of the player path from the dump on real hardware.

What is not there yet: frame rates are below the console's in most scenes, a 16 GB Mac cannot run these titles, only ASTRO BOT is far enough along to call supported, and there are no online features or trophies. Details below.

## Performance

All numbers are measured, from [CHANGELOG.md](CHANGELOG.md) and the game notes, on the Macs named. They are not promises for your Mac, and some are from older releases (marked). A number that was not measured is not given.

| What | Result | Mac, release |
|---|---|---|
| ASTRO BOT, world map | 29.9 fps (p50 33.5 ms); about 38 fps at the crash site | M4 Pro, v1.0.3, MetalFX 720p |
| ASTRO BOT, Sky Garden | 14.6 fps in v1.0.3, about 17 fps in v1.1; mean frame time 36.9-37.2 ms at about 100 % game speed in v1.4.0 | M4 Pro (v1.0.3, v1.1); M5 Pro (v1.4.0) |
| ASTRO BOT, Sky Garden (v1.5.0) | **47.15 / 47.20 ms per frame in v1.4.8 -> 35.10 ms in v1.5.0 (about 21.2 -> 28.5 fps, -25.6 % frame time)**; footprint plateau 15.0 -> 13.5 GB; 0 shaders compiled while playing | M5 Pro 16-core GPU, 24 GB; v1.4.8 against v1.5.0, A-B-A, one v1.5.0 run; test rig `NPS5_RENDER=540` + a still pad script, the command processor's wall time per frame (CpGaps), both with their own cold prepare |
| ASTRO BOT, mana-tree level (v1.5.0) | **50.7 / 51.3 ms per frame in v1.4.8 -> 34.64 ms in v1.5.0 (about 19.6 -> 28.9 fps, -31.9 %)**; footprint plateau 15.6 -> 14.2 GB; v1.4.8 compiles 1-2 Metal libraries / 1 pipeline live in this level, v1.5.0 none | same rig and Mac |
| SAROS (v1.5.0) | frame interval 30.35 / 31.28 ms (v1.4.8) against 30.19 ms (v1.5.0): no change, both at the 30 fps cap | M5 Pro 16-core GPU, 24 GB; 150 s pad smoke |
| ASTRO BOT, Apes on the Loose | median frame 34.4 ms to 32.9 ms with the v1.4.3 GPU conversion of the indirect mesh draw | M5 Pro, v1.4.3 |
| ASTRO BOT, native 1080p (`NPS5_ASTRO_UPSCALING=off`) | world map 25.6 fps, `hoover_beach` about 20 fps, Sky Garden 13-16 fps | M4 Pro, v1.0 |
| God of War Sons of Sparta | about 88 fps uncapped (p99 22 ms) on an M4 Pro, 2026-11-23; about 115 fps average (p50 8.0 ms) in the v1.2.4 smoke run | M4 Pro; M5 Pro, v1.2.4 |
| SAROS | see the v1.5.0 row above; no other measurement | |
| Rayman Legends Retold, level 1 (v1.5.1) | 27.1-27.2 ms per frame uncapped (about 37 fps), p99 40.7-42.6 ms, game speed 1.000; at the default 30 fps pacer 96-98 % of frames on 33.3 +-2 ms; 0 shaders compiled while playing | M4 Pro 20-core GPU, 24 GB; test rig = the profile's words with its own prepared cache, walking, one run |

| ASTRO BOT, Sky Garden (v1.5.0, M4 Pro) | **30.98 ms per frame in v1.4.8 -> 22.83 ms in v1.5.0 (about 32.3 -> 43.8 fps, -26.3 % frame time)**; footprint plateau 15.1 -> 12.5 GB; 0 shaders compiled while playing | M4 Pro 20-core GPU, 24 GB, Automatic power mode; **1 run each (one v1.4.8 run, one v1.5.0 run, no repeat)**; same test rig as the M5 Pro row above (`NPS5_RENDER=540` + a still pad script, CpGaps wall time per frame). Not the player default settings; the mana-tree level and the player-default settings are not measured on this Mac yet |

What the settings do: MetalFX spatial upscaling renders the scene at 720p by default (menus and text stay sharp, edges look more jagged than native); the automatic render scale drops ASTRO BOT to 540p while frames take over 33 ms (about 6 % shorter frames in Sky Garden); real-time priority for the GPU threads (about -6 % frame time in an A/B/A); lossless depth compression kept. The v1.4.4 changes to our Metal shaders are per-shader timings (for example 0.88 to 0.90 of the time for two compute shaders on an M4 Pro and an M5 Pro), not frame-rate claims.

**Shader cache.** The first start after installing or updating rebuilds the shader cache once behind a loading card. v1.4.4 measured from an empty cache: ASTRO BOT 17 min 37 s on an M5 Pro and 16 min 32 s on an M4 Pro laptop (with other work running); SAROS 9 min 46 s on an M5 Pro. v1.4.6, ASTRO BOT EU 01.019 with its larger list (3,542 pipelines): 37 min on an M5 Pro from an empty cache (2,202 s); a stopped prepare now continues where it stopped. Later starts are unchanged. Updating macOS keeps your shader history.

## How it fits together

One clone of this repository is all you fetch by hand. `scripts/fetch-components.sh` then clones the three component repositories at the commits pinned in [components.lock](components.lock); you never clone them yourself.

| Component | What it does | Based on | Licence |
|---|---|---|---|
| `ps5recomp` ([nativeps5-recomp](https://github.com/computerguy526/nativeps5-recomp)) | the x86-64 to arm64 translator, the runtime and the packager (`nps5 build`) | PS4Recomp | GPL-2.0 |
| `kyty` ([nativeps5-kyty](https://github.com/computerguy526/nativeps5-kyty)) | the GPU back end, KytyPS5's renderer built as `kyty_gpu.dylib` for arm64 macOS | KytyPS5, with the AstroHybrid `kyty-hybrid` series | GPL-2.0 |
| `anyps5` ([nativeps5-anyps5](https://github.com/computerguy526/nativeps5-anyps5)) | the PS5 system libraries (kernel, libc, pad, audio and about 1,300 other exports) | AnyPS5 | GPL-2.0 |
| `kosmickrisp/` (in this repository) | a patch series on Mesa's KosmicKrisp, the Vulkan-on-Metal driver; built from a pinned Mesa commit | Mesa | MIT |

## Requirements

- An Apple silicon Mac with macOS 26 or later (Metal 4). Verified on a MacBook Pro with an M4 Pro (24 GB, macOS 26.6 and 27) and on an M5 Pro (24 GB, macOS 27). Macs with 24 GB or more should work; 16 GB cannot run ASTRO BOT levels or SAROS; M1 to M3 are untested ([hardware](docs/reference/hardware.md)).
- Xcode 26 or newer, or at least the Command Line Tools; the shader tools need Xcode's `metal` compiler (`xcodebuild -downloadComponent MetalToolchain`).
- [Homebrew](https://brew.sh) with the packages listed in [BUILDING.md](BUILDING.md) (git, go, cmake, ninja, meson, llvm, python and others), and an arm64 Python 3 for the Mesa build.
- About 7 GB of free disk for the sources and build trees, and tens of GB more for one title's translated code and caches, on a disk outside iCloud-synced folders.
- **Your own, legally dumped copy of a game you own**, decrypted and extracted as it sits on the console. No game data is distributed here and none is accepted. How you dump your console is outside this project. Keep the dump read-only; nothing here writes to it.

## How to play

From a fresh Mac to a running game. The steps are CPU only until the last one. The full commands, times and what was verified are in [BUILDING.md](BUILDING.md); this is the short path for ASTRO BOT 01.007. For the EU package build 01.019 (`PPSA21567`) follow [its guide](docs/astrobot-eu-01019.md).

1. **Install the tools** (once): Xcode or the Command Line Tools, Homebrew, and the `brew install` line from [BUILDING.md](BUILDING.md), step 0.
2. **Get the project.** One clone, then one script that fetches and pins the three components:

   ```sh
   mkdir nativeps5-ws && cd nativeps5-ws
   git clone https://github.com/computerguy526/nativeps5 && cd nativeps5
   cp nps5.conf.example nps5.conf       # set NPS5_DUMPS_DIR to the folder that holds your dump
   scripts/fetch-components.sh          # clones ps5recomp, kyty and anyps5 next to this checkout
   ```

3. **Check the Mac.** After building the translator (next step), `scripts/nps5 doctor` lists what the toolkit still misses; `python3 scripts/nps5lib/hw.py doctor` prints this Mac's class and limits.
4. **Build the components** (about 40 minutes in total on the tested Mac):

   ```sh
   . scripts/nps5-env.sh                # in every new shell
   scripts/build.sh recomp
   scripts/build.sh kosmickrisp
   scripts/build.sh anyps5
   scripts/build.sh kyty
   ```

5. **Translate your dump** (about 11 minutes and several GB of scratch for ASTRO BOT):

   ```sh
   scripts/nps5 build "$NPS5_DUMPS_DIR/<your dump: its folder or its .pkg>" -o "$NPS5_SCRATCH/apps" -j 4
   cp titles/example.env titles/PPSA21564.env      # set BIN (the `native` program nps5 build printed), GAME (your dump: folder or .pkg), GPU=kyty
   ```

   **Add-ons (DLC).** Put your add-on packages (`.pkg`) in a folder named `DLC` in the folder that holds the game (beside the game's
   `.pkg`, or inside the game folder), or name another folder with `--dlc <folder>`. `nps5 build` reads only each package's plain
   header (content id, nothing decrypted or copied) and bundles the list of add-ons for the title into the app; the game then sees them
   as owned and installed. Add or remove an add-on by building again (`--no-dlc` builds without them). Add-ons that carry their own
   game data cannot be used this way, only those that unlock content of the game itself.

6. **Prepare the shader cache** from the pipeline list shipped in `games/PPSA21564/` (the list holds keys and hashes only, no game code). It compiles the game's listed pipelines once (2,367 in the list; 1,259 of 1,260 built in about 90 seconds on an M4 Pro for the earlier, smaller list), so the first visit to a scene does not stutter:

   ```sh
   scripts/nps5 cache prepare PPSA21564
   scripts/nps5 cache status PPSA21564    # says whether the caches match the current build
   ```

7. **Run.** Keep `ENV="NPS5_PERF=2"` in `titles/PPSA21564.env`. A binary you translated yourself needs `--patch dr`. A run without `--scene` starts the game normally. `nps5 run` is a test runner: a run is silent, capped at 90 seconds (180 with `NPS5_RUN_REASON=<why>`) and stopped early on a black or stalled picture (a stall limit is 45 s, 150 s while an `--until scene:` target is pending; `--until ...,stall:N,black:N` overrides). To play, add `--play`: sound on, no early stop, up to two hours:

   ```sh
   scripts/nps5 run PPSA21564 --patch dr --play
   ```

   `--scene worldmap` skips the intro; `--dry-run` prints the environment and command and starts nothing. The profile's canonical settings are in [games/PPSA21564/README.md](games/PPSA21564/README.md). It also lists the optional binary patches, including `nt`, which always takes the non-tiled lighting path and skips the tiled-lighting compute kernels; that changes the picture and has not been reviewed.
8. **Quit** by closing the window. This exits at once, without the renderer teardown; since v1.0.3 the Vulkan driver pipeline cache is written first (up to about 3 s), and the pipeline journals are written as they grow. Only one title runs at a time, and `nps5 run` refuses to start while another GPU process is running.

### Save disk space: keep the game folder compressed

`nps5 build` asks about this itself: before it translates a title whose dump still has big files (512 MiB or more) that are not
packed, it prints a dry-run estimate (size now, expected saving, how many files over 1.9 GiB become `.nps5seg` segment folders,
a rough time and the free disk needed) and asks `Compress the game files? [Y/n]`. The packing is lossless and reversible: the
game reads the same bytes, and each original is removed only after its packed copy has been read back and compared by
SHA-256 (`scripts/gamepack.py unpack` rebuilds it). After you answer, `nps5 cache prepare` asks about the shader cache and
defaults to your answer. Without a terminal nothing is asked and nothing is packed; `NPS5_GAME_COMPRESS=1` packs without a
question, `NPS5_GAME_COMPRESS=0` says no. It never runs while a game runs, and it leaves a dump on an external volume
(`/Volumes`), a read-only folder or a non-APFS disk alone and says why.

An extracted game is large (ASTRO BOT: about 160 GB) and mostly textures and models, which compress well. On an APFS
disk macOS can store files compressed and still hand every program the original bytes, so nothing else changes:

```sh
scripts/nps5 data compress "<your game folder>"            # dry run: what would be done, an estimate, free space
scripts/nps5 data compress "<your game folder>" --apply    # do it (safe to stop and run again)
scripts/nps5 data status "<your game folder>"              # what it saved
scripts/nps5 data decompress "<your game folder>" --apply  # undo
```

On the development machine 32 GB of ASTRO BOT data (22,000 files) went to 9.6 GB in about six minutes on two
cores, and reading compressed data costs about one CPU-second per GB. The folder must be on APFS (a Mac's internal disk, or an external disk formatted as APFS); exFAT
and network disks are refused with a message. Each file is written to a temporary file, read back and compared by
SHA-256, and only then renamed over the original, so a crash or a power cut leaves every file either as it was or
complete. Symbolic links, hard-linked files, tiny files and files that do not shrink are left alone. It changes how
your copy is stored, never its content (permissions, dates, extended attributes and flags are kept). Name the game
folder itself: a whole disk, your home folder, ~/Library and system folders are refused, because other programs write
to files there. Files written in the last minute (a fresh copy, a decompress) are left for a second run a
minute later: the command says NOT DONE YET and exits with code 3 (0 = done, 1 = some files failed and are unchanged,
2 = the folder cannot be used). Details: `scripts/nps5 data --help`.

`nps5 run` sets a memory limit from your RAM, silences audio by default and scrubs the environment. These rules exist because breaking them has rebooted the development machine; read "Running safely" in [AGENTS.md](AGENTS.md) before doing GPU work of your own.

If a step fails for you, that is a bug in [BUILDING.md](BUILDING.md): open an issue with the command and its output.

**Troubleshooting.** `nps5 doctor` checks the machine. After a run that stopped, crashed or looks wrong, `nps5 log --last` shows the log without the noise and ends with a SUMMARY block (verdict, fps, compiles, stalls, crashes, settings), and `nps5 bug-report` writes one zip of redacted text (log, versions, commits, settings, crash report) to attach to an issue; `--dry-run` lists what would go in. It never includes game files. See [docs/reference/logging.md](docs/reference/logging.md). For a stall, a slow run or a run ended by a guard, also turn on the flight recorder (below).

### Opt-in (v1.2.1, off by default)

- **ProMotion frame cap** (`KYTY_FPS_AUTOCAP=promotion`, with the default `KYTY_FPS_LIMIT_MILLI=auto`): on an adaptive
  (ProMotion) screen the cap becomes the highest 120/n (60, 40, 30, 24 fps) the scene holds, so frames land on whole
  refreshes. Without it, adaptive screens stay uncapped as before.
- **Fullscreen on a chosen display** (`NPS5_WINDOW_SCREEN=builtin|main|<index>` together with fullscreen): the window opens
  on that display and goes fullscreen there. Without the variable, fullscreen opens as before.

### Flight recorder (off by default)

`KYTY_FLIGHTREC=1` turns on a small recorder in the Kyty back end (about 13 MB of memory, a ring write per event) that keeps the
last seconds of submissions, compile and file events (files as hashes), memory samples and counters. It writes a dump when
something goes wrong (GPU watchdog, a frame or present stall over 2 s, the memory limit, a crash, SIGTERM) and at exit. A dump holds
ids, sizes, hashes and timings, no game bytes and no paths. `nps5 run` puts it in `<run dir>/flightrec` as `<tag>.<n>.<why>.flightrec`
(otherwise `./flightrec`); the run logs are in the same run folder (`run.err`, `run.summary.txt`). Attach the `.flightrec` file and
the `nps5 bug-report` zip to your issue, or send them to us; we decode them ourselves. `KYTY_MEMLOG=1` adds a once-a-second memory line.

### Game speed (v1.2, ps5recomp)

ASTRO BOT advances its game time by a fixed step per frame, read from one block that ps5recomp rewrites from the measured
frame rate (`framerate_block` in `games/PPSA21564/game.tsv`). Up to v1.1.2 the estimate was an average of per-frame rates,
which reads too high when frames arrive unevenly (pairs of fast frames, then a long one), and a load freeze could hold it
at 60 fps for 30-50 s while a level streamed in: the game then ran at about half speed (Sky Garden: 47-54 % of real time,
30-33 % in the first minute). v1.2 averages the frame period instead and caps the load freeze at 8 s
(`NPS5_FRAMERATE_LOAD_MAX_MS`, `0` = no cap, the old behaviour): 98 % of real time (92 % in the first minute) on the
same Sky Garden route. The `[framerate]` line every 5 s shows the estimate and why it is frozen
(`frozen -|video|phase|vfs[ streaming]`).

### Options on by default (v1.1.2 - v1.2.4)

The ASTRO BOT profile (`games/PPSA21564/game.tsv`) turns these on. Each has an off switch: pass it with
`nps5 run --env NAME=VALUE` or put it on the `ENV=` line of `titles/<id>.env` (both win over the profile).
- **Physics steps that fit a slower frame rate** (v1.2.1, ps5recomp `[physsub]`, needs `nps5 build` again): the game steps
  its physics once per frame with the frame time, which below 30 fps is three times the step it was tuned for. ps5recomp
  now splits the Havok world step into steps of at most 1/60 s (at most 4 per frame), clamps the cloth step to 1/60 s,
  and splits the rope-bridge spring steps to at most 1/600 s (at most 8 per call). This fixes the crumpled pool membrane
  in Sky Garden, the crash at the "feel the wall" gate (Havok particles) and the missing rope bridge after it. The
  functions are named by address and sha256 in `profiles/funcrepl/PPSA21564-physsub.json` of nativeps5-recomp: another
  build of the game is refused by `nps5 build`. Off (no rebuild needed): `NPS5_PHYS_SUBSTEP=0` (world + cloth),
  `NPS5_PHYS_SUBSTEP_WORLD=0`, `NPS5_PHYS_SUBSTEP_CLOTH=off`, `NPS5_PHYS_SPRING=0`; `NPS5_PHYS_SUBSTEP_LOG=1` and
  `NPS5_PHYS_SPRING_LOG=1` print `[physsub]` lines.
  v1.2.2: after a split world step the frame's real dt is written back, which stops the leaves flickering (off: `NPS5_PHYS_SUBSTEP_DTFIX=0`; needs `nps5 build` again).
- **Automatic render scale** (v1.2.2, ps5recomp `render_scale` setting + `[rscale]` controller, needs `nps5 build` again): the 3D
  scene renders at 720p and drops to 540p while the frame time stays over a budget of 33 ms (30 fps), then returns to 720p when
  there is headroom (hysteresis, at least 20 s between switches). It uses the game's own dynamic-resolution pipeline sets, so a
  switch is seamless; MetalFX upscales either size and menus and text stay sharp. On a MacBook Pro M4 Pro, Sky Garden runs at
  540p (about 6 % shorter frames, a softer picture); a Mac whose GPU holds 30 fps at 720p stays at 720p. `NPS5_RENDER=720`
  (or `patch.render_scale=p720`) = 720p always, as in v1.2.1; `NPS5_RENDER=540` = 540p always; `NPS5_RENDER_LEVELS=
  <level>=auto|720|540,...,*=<mode>` per level; `NPS5_RENDER_TARGET_MS=<ms>` another budget. One `[rscale]` line per switch.
- **Four Kyty options** (v1.2.2, set by the ASTRO BOT profile; off: `--env NAME=0`; exact in our checks, no frame-time change measured):
  `KYTY_SUBRES_CONTAINS` and `KYTY_DEPTH_GROW_RECREATE` (upstream KytyPS5 #2410 image subresources compared by containment, #2417
  depth targets narrower than the request are recreated); `KYTY_ALIAS_REBUILD_PRESERVE_TIGHT` (a partial render-target rebuild
  moves only the blocks it owns; `=verify` compares both moves on the GPU); `KYTY_COMPUTE_IMAGE_COPY` (a guest compute pass proven
  to copy a whole surface becomes a native image copy; `verify-kernel` / `verify` compare against the guest's own result).
- **Wet Astro without a yellow/red tint or stripes** (v1.2.3, `KYTY_GBCOPY_REMAP=auto`): the game copies its G-buffer into an
  image allocated at the native render size (1920x1080, or 2432x1368 for the second dynamic-resolution level), while Upscaling
  720p/900p and the 540p render scale make the G-buffer smaller; the wet decals then read the copy at the wrong place. Kyty now
  gives that copy the scaled size, taken from the translated program's own Upscaling / Render scale settings (one `[decalfix]`
  line per size at start). A stopgap until the copy's size is patched in the game profile. Off: `KYTY_GBCOPY_REMAP=0`.
- **Stuck shader build and close guards** (v1.2.3): a draw waits at most 8 s for a pipeline build that never returns from the
  driver, then is skipped until the build finishes (`KYTY_PIPELINE_TAKE_TIMEOUT_MS=8000`), and closing the window exits
  within 5 s even if the pipeline cache save is stuck (`KYTY_CLOSE_SAVE_TIMEOUT_MS=5000`). `0` = wait for ever (the old
  behaviour). With the flight recorder on, its dumps also backtrace every thread (`KYTY_FLIGHTREC_ALLTHREADS=1`).
- **Write faults without a GPU wait** (v1.2.3, `KYTY_FAULT_HOST_READBACK=1`): when the CPU writes to bytes the GPU produced and
  every GPU writer of them has finished, Kyty copies them on the host instead of waiting for the whole GPU backlog. Fewer CPU
  stalls on these faults; no frame-rate change was measured. Off: `KYTY_FAULT_HOST_READBACK=0`.
- **Banner text layout** (v1.2.1, ps5recomp libSceFont): `sceFontGetHorizontalLayout` returns the face bounding box, as the
  PS5 font driver does, so banners such as BOT RESCUED no longer lose the tops of their capitals. Old values:
  `NPS5_FONT_LAYOUT=hhea`.
- **Command-processor lead bound** (v1.2.1, `KYTY_CP_LEAD_MAX_MS=16`): Kyty's command processor runs at most 16 ms ahead
  of the GPU (the wait is bounded and never fatal). Off: `KYTY_CP_LEAD_MAX_MS=0`.
- **GPU threads at real-time priority** (v1.4, `NPS5_QOS_GPU=rt`, ASTRO BOT only): the threads that feed the GPU run at a real-time priority class.
  Measured on an M5 Pro in Sky Garden (earlier v1.4 development libraries): mean frame time 41.7 / 38.9 / 41.1 ms in an A/B/A (-6.1 %), game speed 98-99 %.
  Side effect: the guest's fault handling per frame rose from about 5 to about 25 ms (the frame time is still lower). **Release-candidate re-measurement: PENDING.**
  Off: `--env NPS5_QOS_GPU=off`.
- **Depth compression kept** (v1.4, `KYTY_DEPTH_FEEDBACK_USAGE=0`, ASTRO BOT on Kyty): depth images are created without the attachment feedback-loop usage, so KosmicKrisp keeps Metal's lossless depth compression
  (about -2 ms GPU per frame in the rpass A/B/A on an M4 Pro; **not yet measured on the shipped composition on an M5**). Off: `--env KYTY_DEPTH_FEEDBACK_USAGE=1`.
- **Metal shaders follow what you play** (v1.4, `NPS5_METAL_REFRESH=1`): our Metal kernels and pairs are generated from the programs your own cache has translated. A
  fresh `nps5 cache prepare` knows only the programs of the shipped list (on an M5 Pro: 30 of 70 kernels and 67 of 218 pairs); programs compiled while you play join `programs.bin`, and when it has grown
  `nps5 run` regenerates the Metal rows after the title has exited (CPU only, bounded to 5 minutes, one line in the run output). Off: `NPS5_METAL_REFRESH=0`; by hand: `nps5 cache metal PPSA21564`.
- **Faster Metal shaders per GPU class** (v1.2.1 - v1.2.4): the Metal lists carry rows for M4-family (`g16`, 130 graphics rows
  incl. 5 mesh pipelines + 2 kernels), M5-family (`g17`, 46 incl. 2 mesh) and M6-family (`g18`, 125 incl. 2 mesh + 2 kernels) GPUs,
  used only on that class; other Macs keep the shared rows (32 graphics pairs + 69 kernels). Mesh rows (v1.2.3) need KosmicKrisp
  patches 0029/0030; `nps5` sets `KK_MSL_OVERRIDE_MESH=1` only when a mesh row was generated (`NPS5_MESH_ROWS=0` = skip them). Since v1.2.2 the rows match on every macOS and GPU (canonical KosmicKrisp keys, KosmicKrisp patch 0027;
  `NPS5_METAL_CANON=0` = off). `NPS5_METAL_SHADERS=0` turns all of our shaders off.
- **Ray-tracing load hold and budget guard** (`KYTY_RT_LOAD_HOLD=1`, `KYTY_RT_BUDGET_GUARD=1`): Kyty's software ray tracing
  waits while a level streams in (5 s after a level opens, and while the game reads files fast), and skips its dispatches
  for a moment when they run out of their BVH node budget (a BVH that is not valid yet). This removes the long GPU stalls (and the GPU watchdog stops they could cause) at level entry.
  The lighting it feeds catches up a moment later. Off: `KYTY_RT_LOAD_HOLD=0`, `KYTY_RT_BUDGET_GUARD=0`
  (`KYTY_RT_LOAD_HOLD_PHASE=0` keeps only the file-read trigger).
- **Quiet cache saves during level loads** (`KYTY_SAVE_LOAD_QUIET_S=20`): the periodic pipeline/program cache saves wait
  until 20 s after a level load. KosmicKrisp's own pipeline archive is written at exit instead of a few seconds into a
  level (`KK_PIPELINE_ARCHIVE_FLUSH_N=4096`, `KK_PIPELINE_ARCHIVE_FLUSH_S=1800`). **Caveat:** if the game crashes, the
  pipelines it compiled in that session are not in the archive and compile again next time (the Metal library cache and
  Kyty's caches are still saved). Off: `KYTY_SAVE_LOAD_QUIET_S=0`, and `KK_PIPELINE_ARCHIVE_FLUSH_N=32
  KK_PIPELINE_ARCHIVE_FLUSH_S=10` for the old archive timing. `nps5 cache prepare` always uses the old timing.
- **Display-aware frame cap** (`KYTY_FPS_LIMIT_MILLI=auto`): on a fixed-refresh display of R Hz the game is capped at R/n
  (n >= 2, picked from the frame rate it holds, e.g. 37.5 fps on a 75 Hz monitor), never below 30 fps: a game that cannot
  hold R/n >= 30 runs uncapped (`KYTY_FPS_AUTOCAP_MIN` sets that floor). On an adaptive display (ProMotion) there is no cap. Frames are still presented as soon as they are ready (no vsync queue). The choice is logged as
  `[autocap] screen <name> <R> Hz fixed|adaptive -> cap <x> fps`. A number (`KYTY_FPS_LIMIT_MILLI=30`) sets a fixed cap;
  `KYTY_FPS_LIMIT_MILLI=0` turns the cap off.
- **Learned fault classes** (`KYTY_FAULT_CLASS=1`, `KYTY_CLEAN_PAGE=1`): guest pages that the CPU reads every frame from
  GPU output stay readable (the read sees bytes up to a few frames old, as served reads already did), and a store to a
  page whose GPU bytes are already published no longer waits for the GPU. In Sky Garden the fault handler time fell from
  about 57 to 21 ms per frame. Off: `KYTY_FAULT_CLASS=0 KYTY_CLEAN_PAGE=0`.
- **GPU accuracy low** (`KYTY_GPU_ACCURACY=low`): fast math for pixel and compute shaders, except the ones listed in
  `games/PPSA21564/fast-math-deny.txt` (guest shader hashes only): those are the shaders our own Metal translations replace,
  so they keep exact math and their verified texts. About 1 ms per frame faster; a very slight flicker on a few rocks up
  close was seen in play. `nps5 cache prepare` builds this tier, so the first start is warm. Exact math everywhere:
  `KYTY_GPU_ACCURACY=high`; put it on the `ENV=` line of `titles/<id>.env` and run `nps5 cache prepare` again, which then
  prepares that tier (with `--env` alone its pipelines compile on first use). `normal` is an in-between tier (fast math outside an Inf/NaN-sensitive set).

- **Less memory** (v1.1.2, every Mac): `KYTY_TEX_MIP_SKIP=2` (large textures start two mip levels down; it needs
  `KYTY_TEXTURE_RESIDENT_TRIM=1`, which the profile sets) and `KYTY_BDA_PAGETABLE_MB=64` (a smaller GPU address table).
  Without them Sky Garden peaked at 17.9-19.1 GB on a 24 GB Mac, at the 18.9 GB memory limit `nps5 run` sets. Off:
  `KYTY_TEX_MIP_SKIP=0` (full texture detail), `KYTY_BDA_PAGETABLE_MB=0` (the whole table).

- **Partial render-target rebuild** (v1.2, `KYTY_ALIAS_REBUILD_PARTIAL=1`): when the game writes into part of a render
  target that another image owns, Kyty now rebuilds only the blocks the target does not own (and skips blocks whose
  bytes already match), instead of tiling the whole target out and back. In Sky Garden the tiler traffic fell from
  about 2.4 to 1.8-2.0 GB/s; frame times were the same or slightly better (n=3 A/B), no picture differences. Off:
  `KYTY_ALIAS_REBUILD_PARTIAL=0`.

- **GPU conversion of the per-frame indirect mesh draw** (v1.4.3, `KYTY_NATIVE_INDIRECT_MESH=1`): ASTRO BOT issues one
  indirect mesh draw per frame whose argument record a compute pass of the same frame has just written. Reading it on the
  CPU made the command processor wait 10-16 ms for the GPU every frame; now a small compute dispatch derives the draw from
  the same bytes on the GPU. Apes (`hero_ape_escape`, M5 Pro, 3 runs per arm): median frame 34.4 / 34.3 -> 32.9 ms, the
  frames over 70 ms 172 / 159 -> 119, game speed the same; Sky Garden the same within 1 ms. Off: pass it empty,
  `--env KYTY_NATIVE_INDIRECT_MESH=` (do not use `0`: that changes the shader fingerprint and starts a cold pipeline cache).

The flight recorder (below) and the rest of memory trim (`KYTY_MEMTRIM_BIG_WIDTH`) stay off by default.

### Memory and GPU options (off by default, v1.1.1)

Opt-in Kyty switches for Macs short on memory; pass them with `nps5 run --env NAME=VALUE` or the `ENV=` line of
`titles/<id>.env`. Each is off unless you set it.
- `KYTY_MEMTRIM_BIG_WIDTH=2400` (v1.1.2: `KYTY_BDA_PAGETABLE_MB=64` is now a default): the large off-resolution
  render targets get their own Metal heap so their memory goes back to the system when they are retired.
- `KYTY_TEX_MIP_SKIP=1` or `2` (needs `KYTY_TEXTURE_RESIDENT_TRIM=1`, which the ASTRO BOT profile sets): drops the
  finest mip level(s) of large textures; in Sky Garden texture memory fell from about 1.9 GB to 0.2 GB with `2`, at the
  cost of texture detail. The ASTRO BOT profile uses `2` on every Mac since v1.1.2.
- `KYTY_DEPTH_FEEDBACK_USAGE=0`: lets KosmicKrisp keep Metal's lossless depth compression (about 2 ms per frame faster in
  ASTRO BOT).

## Save disk space: pack a title

Big game containers can take tens of GB. `scripts/gamepack.py` shrinks them with macOS's transparent (APFS) compression, which cannot handle a single file over 2 GiB, so it stores each big file `<name>` as a folder `<name>.nps5seg/` of 1 GiB compressed pieces plus a `manifest.json`. **No setting is needed to play a packed title:** when a game opens a file that is missing but has a valid `<name>.nps5seg/` next to it, the runtime serves it as the original single file (same size, same bytes). A plain file always wins; `NPS5_VFS_SEGFILES=0` switches the feature off. If the manifest does not match its pieces, the runtime logs it once and treats the file as missing.

```sh
python3 scripts/gamepack.py pack --dry-run <title folder>   # what would be packed and what it saves; changes nothing
python3 scripts/gamepack.py pack <title folder>             # pack (quit the game first)
python3 scripts/gamepack.py verify <title folder>           # re-check every piece against the manifest
python3 scripts/gamepack.py unpack <title folder>           # get the original files back, bit for bit
```

Safe by default: `pack` checks free space, byte-compares the packed pieces against the original, and deletes the original only after that passes (`--keep` leaves it in place). It refuses to run while a game is running or the file is open. `python3 scripts/gamepack.py --help` lists every option.

## Contributing

Contributions are welcome, from a bug report to a patch. The most useful things right now:

- **Play and report.** Run a title with `nps5 run --play`, and if something stops or looks wrong, attach the `nps5 bug-report` zip (redacted text only, never game files) to an issue.
- **Share your shader list** (below): your play grows the shipped list so the next player stutters less.
- **Fix or measure.** Open items are in the known issues of each game note and in [docs/learnings.md](docs/learnings.md); search it before building an idea, because many have been tried. Every change needs focused tests and evidence ([CONTRIBUTING.md](CONTRIBUTING.md)).
- **No game data, ever**: not in a commit, an issue, a log or a screenshot.

Developer references:

- [BUILDING.md](BUILDING.md): the build, with the table of what was verified from fresh clones.
- [AGENTS.md](AGENTS.md): rules for running things without taking the machine down; for people and coding agents.
- [CONTRIBUTING.md](CONTRIBUTING.md): how a change gets in, what evidence a PR needs, and the rule that no game data is accepted.
- [docs/README.md](docs/README.md): the map of the documentation; [docs/reference/](docs/reference/README.md) covers architecture, frame rate, rendering, shaders, memory, machine safety and profiling. [docs/learnings.md](docs/learnings.md) and [docs/playbook.md](docs/playbook.md) record what was tried, what worked and what failed.
- Per-game profiles, pipeline lists and benchmark routes: [games/](games/README.md). Commands: `nps5 doctor | build | patch | run | log | bug-report | cache | bench | regress | analyze | report`.
- Before every commit run `scripts/check.sh` (game data, secrets, personal paths); `scripts/install-hooks.sh` makes it a pre-commit hook.

**AI assistance.** Pull requests written by hand or with a coding agent are welcome on the same terms. Fill in the "AI assistance" line of the pull request template for every PR, name the agent if you used one, and confirm that a person read the diff and the evidence. A person decides what gets in. Details in [CONTRIBUTING.md](CONTRIBUTING.md).

Questions and bugs: open an issue or a discussion on this repository.

## Share your shader list

> **No game content is ever shared.** A shader list holds *references* only: hashes that identify a shader and the pipeline state it was drawn with. It contains no shader code, no game files, no textures or audio, and nothing that can rebuild any part of the game. Every list is checked against your own copy of the game to prove that no 64-byte piece of its code is inside, before you can send it.

Every first visit to a scene compiles pipelines and stutters; the shipped list (`games/<title id>/pipelines.kyplst`) lets `nps5 cache prepare` build them before you play. It only knows the scenes somebody has visited, so **your play helps everyone**: the pipelines you hit that the list lacks become the next version's list, and the next player's first visit does not stutter.

```sh
scripts/nps5 cache share PPSA21564        # after you played with nps5 run; add --pr to open the pull request for you
```

It reads the pipeline journals your runs left in the scratch folder, compares them with the shipped list for **your game version**, says how many shaders (vertex / pixel / compute), permutations and pipelines are new, and writes your list (references only) to `games/PPSA21564/contrib/<date>-<hash>.kyplst`. If nothing is new it says thanks and writes nothing. Then it prints the exact steps (fork, branch, `gh pr create`, or "attach the two files to a **Shader list** issue" if you do not use git).

**Privacy.** The file holds keys, hashes and pipeline state only: no shader code, no game files, no user name, paths or machine serial (the header has the title, the app version, the nps5 commit and the machine class such as `m4pro-24g`). `nps5 cache share` proves that against your own copy of the game (`.verified` record) and runs the repository's list rules before it offers the file. Lists are per game version; a different version of the game gets its own list. Details: [games/README.md](games/README.md#share-your-list).

## Acknowledgements

This project is built on other people's work ([NOTICE](NOTICE) has the licence texts and the full list; each component repository carries its own):

- **[PS4Recomp](https://github.com/wie-project/PS4Recomp)** (GPL-2.0) is the static recompiler this project grew from: the x86-64 to native translator and the runtime that runs the result. `nativeps5-recomp` is a fork of it, and its history is kept.
- **[KytyPS5](https://github.com/Jetsku/KytyPS5)** (GPL-2.0; Kyty's original code by InoriRus is MIT) provides the PS5 GPU renderer and shader recompiler. `nativeps5-kyty` builds it as `kyty_gpu.dylib` for arm64 macOS.
- **[AstroHybrid](https://github.com/imnotsharingmyname/pcportastrobot)**, folder `Source/kyty-hybrid`: a series of 36 patches on KytyPS5 (the GPU bridge that lets Kyty's renderer run inside a natively translated program, and the tuning preset). The series is a derivative of GPL-2.0 KytyPS5 and `nativeps5-kyty` carries it with its authorship. Running Kyty's renderer inside a native program is that author's idea. The rest of that repository has no licence, so nothing else was copied; it was read for ideas only.
- **Contributors:** AsynchronousAI (the Astro's Playroom bring-up in v1.4.7: its profile, runtime pieces, four Kyty AGC routes and the render-size menu) and Michael McCrimmons (the translator's 64-bit absolute-address `MOV` forms, v1.4.7). Their commits keep their authorship.
- **KytyPS5's upstream pipeline lists** (Jetsku): the shipped shader lists of ASTRO BOT EU 01.019 and Astro's Playroom start from them, converted to our bindings (`kyrebind`); keys and hashes only.
- **[AnyPS5](https://github.com/boykopovar/AnyPS5)** (GPL-2.0) provides the PS5 system libraries (libkernel, libc, pad, audio and about 1,300 other exports) and the AGC graphics driver. `nativeps5-anyps5` builds the arm64 macOS host side.
- **[Mesa](https://gitlab.freedesktop.org/mesa/mesa) and KosmicKrisp** (MIT) are the Vulkan-on-Metal driver every picture goes through. This repository carries a patch series on a pinned Mesa commit (pipeline archive, mesh shaders, shader trims) and no Mesa source.
- **Libraries the Kyty and AnyPS5 builds pull in as submodules**, each under its own licence: [SDL3](https://github.com/libsdl-org/SDL), [SPIRV-Tools](https://github.com/KhronosGroup/SPIRV-Tools), [SPIRV-Headers](https://github.com/KhronosGroup/SPIRV-Headers), [Vulkan-Headers](https://github.com/KhronosGroup/Vulkan-Headers), [glslang](https://github.com/KhronosGroup/glslang) (AnyPS5 build), [VulkanMemoryAllocator](https://github.com/GPUOpen-LibrariesAndSDKs/VulkanMemoryAllocator), [xxHash](https://github.com/Cyan4973/xxHash), [zstd](https://github.com/facebook/zstd), [FreeType](https://github.com/freetype/freetype), [Dear ImGui](https://github.com/ocornut/imgui), [fmt](https://github.com/fmtlib/fmt) and [spdlog](https://github.com/gabime/spdlog), [LibAtrac9](https://github.com/shadps4-emu/ext-LibAtrac9) and others listed in the `.gitmodules` of each repository. The build tools (Go, CMake, Meson, Python with mako, pyyaml and packaging) are used, not distributed.
- **[NXNative](https://github.com/seedds/nxnative)** (MIT): read as a reference for running console games natively on Apple platforms. A few conventions were reused with attribution (see [NOTICE](NOTICE)); the contribution rules and this README follow the shape of its.

Thanks also to the projects whose research this work leans on and that are credited in [NOTICE](NOTICE): FEX-Emu, RPCS3, ARMSX2/3 and shadPS4.

## License

GPL-2.0-only ([LICENSE](LICENSE)) for this repository and for the forks, which keep the licence of their upstream. The KosmicKrisp patches in `kosmickrisp/` are MIT, as Mesa. Third-party code keeps its own licence.
