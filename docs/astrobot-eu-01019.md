# ASTRO BOT EU 01.019 (`PPSA21567`): player guide and bring-up record

How to play the EU package build of ASTRO BOT (version 01.019) with v1.4.6, and how this build was brought up from the
01.007 profile ([PPSA21564](../games/PPSA21564/README.md)). The game note with the per-site table is [games/PPSA21567/README.md](../games/PPSA21567/README.md).
No game data is here and none is accepted: you need your own legally obtained copy. Every number below was measured on the
machine named next to it; nothing is extrapolated.

## Part 1: play it

### What you need

- Your own debug/fake-signed package of ASTRO BOT 01.019 EU (content ID `EP9000-PPSA21567_00-...`). The package is read in
  place (FIH signed byte 0x00): no keys are used and a retail package is refused.
- An Apple silicon Mac with 24 GB or more (checked: M5 Pro 24 GB on macOS 27, M4 Pro laptop on macOS 26/27) and about
  40 GB free for the package plus a few GB for the build and caches.
- The toolkit built as in [BUILDING.md](../BUILDING.md) (v1.4.6: `components.lock` pins every component).

### 1. Put the package where you want it

The package can stay on an external drive. v1.4.6 builds from drives formatted **exFAT, FAT or NTFS** (and SMB shares),
not only APFS: `nps5 build` skips the `._*` files macOS leaves on such drives; an nps5 home on such a drive keeps each
title in an APFS disk image (`nps5-<id>.sparsebundle`) on that same drive, created and mounted automatically; and `-o` on
such a drive puts the app into that image and leaves a stand-in `<Name>.app` that mounts it on a double click.
`NPS5_HOME_IMAGE=0` turns the images off. `nps5 data compress` still needs APFS and refuses other drives with a message.

### 2. Make the game folder and build

```sh
. scripts/nps5-env.sh
scripts/nps5 build "<your .pkg>" -o "$NPS5_SCRATCH/apps" -j 4   # makes the game folder once, then builds from it
cp titles/example.env titles/PPSA21567.env
```

Set in `titles/PPSA21567.env`: `BIN` (the program `nps5 build` printed), `GAME=<your .pkg>` and `GPU=kyty`. nps5 recognises
the package, makes and reuses the game folder (`$NPS5_SCRATCH/game/<package name>/app0`) and finds `nps5-pkgfsd` beside the
toolkit (`../nps5-pkgfsd`), in `ps5recomp/bin` or on `PATH`. A game folder you made yourself with `tools/pkgref_stubs.py`
(the v1.4.6 steps) keeps working with the `ENV="NPS5_PKG=... NPS5_PKGFSD=..."` words. `nps5-pkgfsd` is a separate GPL-3.0 program that reads files
out of the package on demand ([packaging.md](https://github.com/computerguy526/nativeps5-recomp/blob/main/docs/m3/packaging.md)).
Build time on box 3 (M5 Pro, `-j 4`): about 6 minutes for the v1.4.6 RC.

### 3. Prepare the shader cache (once per install or update)

```sh
scripts/nps5 cache prepare PPSA21567
```

The v1.4.6 list is much larger than the bring-up's first 01.019 list (1,764 shaders, 2,019 permutations, 3,542 pipelines,
was 579 / 745 / 531),
so the first prepare takes longer:

| Mac | start state | prepare wall time |
|---|---|---|
| M5 Pro (box 3), v1.4.6 release candidate, High Power | empty cache | 2,202 s (37 min); 4,048 graphics + 174 compute pipelines replayed, 0 failed |
| M5 Pro (box 3), v1.4.6 release candidate, High Power | a test machine's cache from the 01.019 bring-up (v1.4.5-era stack; not a released 01.019 install) | 1,965 s (33 min) |
| M4 Pro laptop, v1.4.6 pre-RC | 1,061 Metal libraries already in the store | 1,375 s (23 min); not a cold figure |

A loading card with a progress bar is open the whole time. **Stopping is safe**: run the command again and it continues
(the card says "resuming (N of T already prepared)"); before v1.4.6 a stop started over from zero. When it is done,
`scripts/nps5 cache status PPSA21567` says the cache matches the build.

### 4. Run

```sh
scripts/nps5 run PPSA21567 --play
```

Defaults on 01.019 (the same as 01.007): **MetalFX 720p** (the scene renders at 1280x720 and MetalFX spatial upscales
it; menus and text stay sharp) and the **automatic render scale** (drops to 540p while frames take over 33 ms, back up
when they are short). Turn them off with `--env NPS5_ASTRO_UPSCALING=off` or `--env NPS5_RENDER=720`. Measured on box 3
in the first level (n=1 each, 95 s): 24.8 fps at 98 % game speed with MetalFX 720p, against 21.7 fps at 99 % at the game's 1080p. In Sky Garden the v1.4.6 release candidate measured 19.0 fps p50 at 97 % game speed on the first visit right after a cold prepare (118 s run, M5 Pro, n=1), with 0 shaders compiled live.

### Keys

| key | what |
|---|---|
| F11, Cmd+Ctrl+F, Alt+Enter | fullscreen |
| Cmd+Q | quit cleanly (the caches are saved) |
| F2 / Cmd+P, Shift+F2, Ctrl+F2 | performance overlay, details, frame-limit cycle |
| F7, F8, 1-3, F6 / Tab / Backspace | mouse-to-stick, keyboard player, pad setting cycles, touchpad, keyboard pad |
| Cmd+Shift+F | live frame-rate floor cycle; opt-in: `--env NPS5_FRAMERATE_HOTKEY=1` |
| 4-9 | scenery keys; opt-in: `--scenery-keys on`. 4 help, 5 preset (balanced / performance), 6 flowers, 7 grass, 8 moss, 9 other |
| 0, - | cheats (v1.4.8); opt-in: `--env KYTY_SCENE_KEYS=1 --env NPS5_CHEAT_KEYS=1`. 0 infinite jumps (hold Cross to keep climbing), - invincible ([keyboard.md](keyboard.md#opt-in-number-keys-all-off-by-default)) |
| Shift+6 | GI probes on / off (v1.5.0; on by default, no switch needed). The game starts with them off ([v1.5.0 defaults](#v150-defaults-gi-probes-off-foliage-wind-level-1)) |
| Shift+7, Shift+8 | foliage wind level (1 > 2 > 0) and STILL (v1.5.0); with `--scenery-keys on` |

The scenery keys change the level files, so **a change shows when you enter a level again** (back to the world map and
in). Since v1.4.8 01.019 also ships instant per-draw rows for the flowers of four levels (key 6 acts on them at once there;
other levels and categories log `0 shader pairs active`, which is expected). 01.019 covers the same levels and categories
as 01.007 (Sky Garden and Apes on the Loose). A key press could not be scripted in our
runs; a check with real keys on 01.019 is still open (see Known issues).

### Flowers off (v1.4.8, opt-in, for weaker or 16 GB Macs)

```sh
scripts/nps5 run PPSA21567 --play --flowers off
```

(or `NPS5_FLOWERS=off`). The flowers of four levels are not drawn, from the first frame, with no keys needed; nothing else
changes. Measured on box 3 (M5 Pro, 540p, 0 live compiles, wall ms per frame): 47.4 -> 45.4 in one level, 46.0 -> 41.9 in
another, game speed 98-105 %. The yellow flowers are gone; the rest looks the same. Kyty back end only; off by default.

### v1.5.0: closer to the 30 fps goal (measured on an M5 Pro 16-core GPU, 24 GB)

v1.5.0 against v1.4.8 on the same Mac, each with its own cold `nps5 cache prepare`; test rig `NPS5_RENDER=540` + a still pad script, the command processor's own wall time per frame, A-B-A order, one v1.5.0 run per level, 0 shaders compiled while playing in the v1.5.0 runs: **Sky Garden 47.15 / 47.20 -> 35.10 ms per frame (about 21.2 -> 28.5 fps)**, **the mana-tree level 50.7 / 51.3 -> 34.64 ms (about 19.6 -> 28.9 fps)**, footprint plateau about 1.4 GB lower. That brings these two levels close to the 30 fps goal (33.3 ms) on this Mac; it is a test-rig number (540p, standing still), not a promise for play. The gain comes from the foliage wind level 1 and GI-probes-off defaults below plus the memory work. **M4 Pro (20-core GPU, 24 GB, Automatic power mode), Sky Garden only, one run each (v1.4.8 then v1.5.0, no repeat), same test rig (`NPS5_RENDER=540` + still pad, CpGaps wall time per frame): 30.98 -> 22.83 ms per frame (about 32.3 -> 43.8 fps, -26.3 %); footprint plateau 15.1 -> 12.5 GB; 0 shaders, libraries or pipelines compiled while playing in both runs (the v1.4.8 run fails the v1.5.0 shadergate only on the custom-shader baseline counts, which are set for the v1.5.0 list).** A single pair is a data point, not an A-B-A: the second v1.4.8 run, the mana-tree level and a run with the player default settings (game's own temporal upscale + sharpen, for an absolute fps) are still to be measured on this Mac.

### v1.5.0 defaults: GI probes off, foliage wind level 1

Two speed options are on by default for 01.019 since v1.5.0. Each has a key to compare it in play and a switch to turn it off.

- **Global-illumination probes off.** Indirect light is flatter (the probes' bounce light is gone); Sky Garden -3.5 ms per frame
  on an M4 Pro. Shift+6 switches the probes on and off in play (the message shows `GI: ON` / `GI: OFF`). Off for a whole
  session: `--env NPS5_ASTRO_GI_PROBES_OFF=0`.
- **Foliage wind level 1.** Wind-moved plants are drawn without the game's own wind-displacement feedback store; the vertex
  output is exact, and the GPU keeps its vertex reuse. Wind-heavy levels -6.7 to -18 ms per frame on an M5 (box 3: 43.1 -> 30.5
  in one level, 51 -> 32.6 in another). Shift+7 picks the wind level (1 > 2 > 0; 0 is the game's own wind, 2 acts only while
  STILL is on) and Shift+8 stops the wind (STILL); both need `--scenery-keys on`. Off: `--env KYTY_FOLIAGE_START=fast=0`.

`nps5 cache prepare` builds every GI and foliage state, so these keys do not compile shaders in play.

### Bring your 01.007 save

01.019 writes the same save as 01.007; the two `param.sfo` files differ only in `TITLE_ID`. Copy your
`savedata/user_10000000/sce_sdmemory/` folder from the PPSA21564 user data into the PPSA21567 one and change
`TITLE_ID` in `sce_sys/param.sfo` from `PPSA21564` to `PPSA21567` (same length, so a byte replace is enough);
`memory.dat` stays untouched. Checked: the game opened the player's hub from such a copy and saved it back in its own
format. Keep a backup of the original.

## Part 2: bring-up record (what was done for 01.019)

01.019 is a different executable from 01.007 (258.9 MB against 251.9 MB, 323,141 functions against 319,575; most code
moved). Everything keyed by a guest address had to be found again; everything keyed by a hash was checked and carried.

| Item | What was done | How it was proven |
|---|---|---|
| Physics sub-steps | the 12 functions the 01.007 physics table wraps (Havok world step, attaching update, simulation, particle collide, two bridge spring solvers, six object dt clamps) were re-found by instruction shape and call graph, not by byte windows (relocations and register choice moved the bytes); two struct offsets moved and the table follows them | each site: two or more independent confirmations (call graph, string references in order, size, entry shape); 3 runs on box 3 (first level, Apes, a cave level) with the wraps installed; the inner split of the world step is not available on 01.019 |
| Cloth dt clamp, fast lighting, Havok guard, dynres, soft assert | located with AstroHybrid v1.2.33's published byte signatures for 01.019 | each asserted by its function's SHA-256 at translation time |
| MetalFX 720p and render scale | 01.019 reads the per-level sizes from data tables (01.007 had constants in code), so the translator gained a patch kind that writes table words before the game starts | run lines `8 table words set before the game starts`, Kyty `spatial` at 1280x720; 540p step-down logged live |
| Apes on the Loose soft-lock | the `levelfix` row re-derived for the 01.019 level file (same object, delay 0.6 s -> 8.0 s) | the generated overlay logs `level fixes: hero_ape_escape`; default on, `NPS5_LEVELFIX=0` off |
| Texture-name crash guard | the 01.007 guard site is byte-identical in 01.019 | function SHA-256 asserted |
| World-map stall | the first 01.019 profile carried no tier-1 seeds, and with an empty translation cache the world map stopped for 20-25 s while code was translated live; the 01.019 seeds were added (3 entry points) with a test that every physics profile carries seeds | M4 laptop: no stall, 0 live compiles; the v1.4.6 E2E starts from an empty `tier1_cache` on purpose |
| Shader list | KytyPS5's upstream list for this title, converted to our bindings and the Apple device form with `kyrebind`, merged with our 01.007 list carried to 01.019 and our 01.019 harvests, then rebound for the v1.4.6 shader codegen (fast-math deny list included) | `pipelines.kyplst.ship` records source, USER decision and codegen; `shiplist.py` fails a release that shrinks it; cold prepare on box 3 compiled every listed pipeline and the runs compiled 0 shaders live |
| Our Metal shaders | compute kernels and vertex/pixel pairs chosen per GPU class; on M5 class (g17) 106 kernels and 100 pairs match the 01.019 shaders | the release shadergate (below) |

### Our Metal shaders per GPU class (release floors)

The release gate (`scripts/nps5lib/shadergate.py`, floors in `scripts/gates/custom/PPSA21567.tsv`, counts only):

| class | kernels matched | pairs matched | compute used (Sky Garden) | graphics used (Sky Garden) |
|---|---|---|---|---|
| g17 (M5) | >= 106 | >= 100 | >= 21 | >= 53 uses AND all 22 distinct pairs |
| g16 (M4) | >= 68 (the M4 laptop prepare matched 106 of 116) | >= 100 (matched 100 of 330) | not gated yet | not gated yet |
| g18 (M6) | >= 68 | >= 100 | not gated yet | not gated yet |

The g17 graphics floor is "distinct + tolerance" (USER decision, 2026-12-01): the use count of the same route varied
between 53 and 57 with the same 22 distinct pairs every time, so a run passes only when every one of the 22 pairs fired
and the uses are at least 53. A missing pair fails even with many uses. Every other floor is strict.

## Known issues

- Scenery keys 4-9: our runs could not press a key (no key injection in run scripts); the USER's 01.019 playtest logged no
  key event at all, so a check with real keys (press, then enter a level again) is open.
- Frame rate is below the console's in busy levels (Sky Garden about 21-22 fps on an M5 Pro).
- The PS5 Pro path (PSSR) is not used: the runtime answers as a base PS5.
- M4 (g16) and M6 (g18) used counts of our Metal shaders are not gated yet (no 01.019 run of that class in the gate).
- Everything listed for 01.007 in [PPSA21564](../games/PPSA21564/README.md#known-issues) applies unless fixed above.

## Credits

- **AstroHybrid** v1.2.33 (imnotsharingmyname, pcportastrobot): the byte signatures that located the cloth, lighting,
  Havok, dynamic-resolution, Garlic pool and command-buffer sites in 01.019. Only facts (addresses, instruction bytes,
  intent) are used; no AstroHybrid code.
- **KytyPS5** (Jetsku): the upstream pipeline list for this title (`tools/PipelineLists/PPSA21567.kyplst`, recorded on
  01.018), the base of the v1.4.6 list.

No game content is included.
