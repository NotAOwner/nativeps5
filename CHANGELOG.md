# Changelog

Changes across the four repositories (this one, `nativeps5-recomp`, `nativeps5-kyty`, `nativeps5-anyps5`); the
pinned commits are in [components.lock](components.lock).

## v1.5.3 (2026-12-12)

**Hotfix for v1.5.2, this repository only.** `nativeps5-kyty`, `nativeps5-recomp` and `nativeps5-anyps5` stay where v1.5.2 put them ([components.lock](components.lock)); no new `nps5 build` or `nps5 cache prepare` is needed.
- **A game started from its `.pkg` uses its shader list again (nps5).** Three titles' lists (Rayman Legends Retold: 4, SAROS: 1, SHINOBI: 1) need some of the game's own data files as real files; a start from a package found only the package's placeholders, ignored the whole list and compiled shaders while playing (stutter on first visits). A start from a package now copies those files out of it once, next to the game folder nps5 makes (about 670 MB for Rayman). Starts from a game folder were not affected. Tests: test_kyplst, test_pkgsource, test_run.
- **Rayman Legends Retold: a re-packaged dump of 01.000.000 is accepted (profile).** One repackaging of that version patches the eboot for older firmware (other SDK field, a few import stubs) but leaves every address the profile uses byte-identical; it now has its own build row (`eboot=` and `canon=` both required when a version has several rows). Checked on an M6: prepare 0 failed, menu and two levels with the fixes active.

## v1.5.2 (2026-12-11)

**Update note: every title needs `nps5 build` again** (the translator changed), then `nps5 cache prepare <title>`. `nativeps5-kyty` and `nativeps5-recomp` move to `v1.5.2` together with this repository ([components.lock](components.lock)); `nativeps5-anyps5` stays at `v1.4.7` and the KosmicKrisp series stays at patch 0052. Kyty's shader code generation is unchanged (the fingerprint of v1.5.1).
- **New title: SHINOBI: Art of Vengeance (`PPSA19461`, version 01.200.000), preview (bring-up).** Your dump of that version, its folder or its `.pkg`: `nps5 build`, `nps5 cache prepare PPSA19461`, `nps5 run PPSA19461 --play` ([game note](games/PPSA19461/README.md)). A Unity IL2CPP player on the Kyty back end: the menus, saves and every stage start in the package (1-5, 7-13, two bonus stages and the training room) were opened; a player tried a few levels with a controller ("all good"). A 60 fps frame pacer is on (`--env KYTY_PACER=0` runs uncapped: 150 fps average, p50 7.2 ms, p99 10.6 ms in the first stage on an M5 Pro). Peak footprint 6.5 GB. Shader list: 194 shaders, 198 permutations, 177 pipelines (hashes and keys only). Their code comes from your own game files: the list's shaders live in compressed Unity bundles, which `nps5 build` unpacks into a local store that never leaves your Mac (off: `NPS5_UNITY_CODESTORE=0`). After a prepare, six of six stage starts compiled nothing while playing. Later parts of the stages may still compile a few pipelines on a first visit.
- **Add-ons (DLC): `nps5 build` picks up the add-on packages beside your game** (nps5, recomp). Put them in a folder called `DLC`, next to your `.pkg` or inside the game's folder (or name one with `--dlc <folder>`; `--no-dlc` leaves them out). Only each package's plain header is read (title id, content id and entitlement label); add-ons that unlock something already in the game work, add-ons that bring their own data are not supported. Checked with one add-on of one title (its bonus content appeared, and did not with the add-ons off).
- **Rayman Legends Retold: landing dust and enemy puffs are no longer black (Kyty `KYTY_PS_INPUT_STANDIN`, profile).** Without ray tracing the particle programs read their light from a black placeholder texture; the listed bindings now read a neutral grey instead. Off: `--env KYTY_PS_INPUT_STANDIN=`. The pink and white flash of a defeated enemy is still missing.
- **Rayman Legends Retold: the invaded Enchanted Forest is no longer black (Kyty, MetalFX).** The game's last upscaler pass also writes its picture into a second image, which the rest of the frame draws on; MetalFX in that pass's place filled only the first, so the level was black but for a few flames. Both images get the picture now (an image of another size or format leaves the pass to the game). Test: metalfx_ue 172 checks. The shader list gains the 1 permutation and 4 pipelines that level draws once it is visible (3,809 / 2,744).
- **ASTRO BOT EU 01.019: 14 more levels checked, 1 pipeline added to the shader list** (the ending, the Christmas level, challenge and hard variants; every one ran with nothing compiled while playing). The list now holds 3,558 pipelines.
- **A diagnostic run no longer throws the shader cache away (Kyty).** 24 logging, dump and statistics switches counted in the cache identity, so setting one, even at its default, made the next start rebuild everything (198 shaders and an 835 ms wait at the first draw in one check; now 0 and 0 ms). `KYTY_CACHE_IDENTITY_DIAG_NEUTRAL=0` restores the old rule. `KYTY_DIAG_LIVE_KEYS=1` names the list row a pipeline built in play should have had.
- **Rect-list pipelines can be listed and replayed (Kyty, opt-in per profile).** Their generated tessellation stages had no name a list could hold, so they compiled in play after every prepare (`KYTY_JOURNAL_GENERATED_STAGES=1`, `KYTY_PIPELINE_JOURNAL_STAGES=4`; on for PPSA19461).
- **Emulated tilt has a rest zone (Kyty).** On a pad without a gyro, with tilt emulation on, a stick that rests a little off centre no longer tilts the game (10 % rest zone, full tilt unchanged).
- **Translator and runtime (recomp):** the SSE instructions PSADBW and PEXTRW on MMX registers (they stopped a game at the first level load; tested against Rosetta), the ULT thread runtimes, queues and mutexes (`NPS5_ULT`; these calls answered 0 without locking before), import names from the right module's library table, and `NPS5_AO2_PUSH_ROOM=1` (opt-in): sound engines that render only after an audio push returns kept silent without input.
- **`shadergate game`** splits Metal libraries built from source into slow ones and ones the system cache served. **`docs/env_switches.tsv`** lists every switch the pinned sources read.
- **Known issues:** Rayman: the church level may still strobe at times (greatly reduced in v1.5.1, not proven gone: skip that level if flashing lights are a problem for you), a one-frame vertex stretch on some first level loads (a fix is in the code and off), two short hitches in the intro on the first start, some levels darker than on the console (no ray-traced ambient), fog levels at about 30 fps or just below on an M4 Pro. SHINOBI: one run in 33 ended with a fault at 62 s in stage 3 and did not repeat; no online features. Sons of Sparta: the first start can stay black (2 of 4 first starts): quit and start again.

## v1.5.1 (2026-12-10)

**Update note: every title needs `nps5 build` and `nps5 cache prepare` again.** `nativeps5-kyty` and `nativeps5-recomp` move to `v1.5.1` together with this repository (components.lock); `nativeps5-anyps5` stays at `v1.4.7`. Kyty's code generation changed (nativeps5-kyty #5 and the new title's switches, which stay off for every other title) and KosmicKrisp gains patch 0052 (a new driver binary), so the shader caches of v1.5.0 are not used; `nps5 cache prepare` builds the new ones.
- **New title: Rayman Legends Retold (`PPSA34056`, version 01.000.000), preview (bring-up).** Your dump of that version, its folder or its `.pkg`: `nps5 build`, `nps5 cache prepare PPSA34056`, `nps5 run PPSA34056 --play` ([game note](games/PPSA34056/README.md)). The intro movies (VP9 in the VideoToolbox decoder, Opus audio through libopus), the warning and logo screens, the title, the menus, saves and the levels run on the Kyty back end, without ray tracing (the game's own `-noraytracing`) at 1080p output (`-1080p`). The profile is the test rig of the bring-up, every word with a register row (games/PPSA34056/promotions.tsv) and a test that pins the set: a 30 fps frame pacer (`KYTY_PACER=30`, `--env KYTY_PACER=0` runs uncapped), the tick scheduler's frame clamp raised to 4/60 s so the game keeps real time below 30 fps (`NPS5_TICK_MAXDT`, applied only after the scheduler's vtable and mode match), and the renderer switches of the bring-up (all off for other titles): GPU-produced indirect dispatch counts, one exit per kill for looping pixel programs, CMASK / HTILE / stencil fixes, the GI and fog inputs filled under `-noraytracing`, lazy BDA write settles on certified fences, first-touch prefault of DMA-read tables (exploding geometry), the object velocity target the game's TAA reads, write-range gather, unmap without a GPU drain, the texture-cache overlap fix (a fatal abort in 3 of 192 runs), the colour-grading table address, and the start-replay hand-over (no skipped draws). Fog: without ray tracing the game leaves its Fog V2 injection pass out of the scattering-volume request; the recomp shim rewrites that request's define list (`NPS5_RY_FOG_INJECT`, four define names, each block name's guest literal checked before the rule applies) so the game's own injection runs and each level gets its own fog colour; the stand-in fog fills yield to it (`KYTY_CS_INPUT_FILL_UNLESS_WRITTEN`, hold 60 frames). Level 1, test rig, A-B-A uncapped: 28.90 / 29.03 and 28.04 / 27.87 ms per frame without, 29.51 / 29.43 with (GPU +2.4-2.6 ms per frame; wall inside the A-A spread), game speed 1.00. Static shader list games/PPSA34056/pipelines.kyplst: 3,205 shaders, 3,808 permutations, 2,740 pipelines (hashes and keys only), from automated starts of 78 levels and play sessions; driver cache cap 3072 MiB, replay limit 2688 MiB. Measured on an M4 Pro (20-core GPU, 24 GB) with the test rig (the profile's words, its own prepared cache), level 1 walking, one run: 27.1-27.2 ms per frame uncapped (about 37 fps), p99 40.7-42.6 ms, game speed 1.000, 0 shaders compiled while playing, footprint 13.8 GB; at the pacer 96-98 % of frames on 33.3 +-2 ms. Memory guard 18432 MiB on 24 GB Macs; 16 GB Macs untested. Known issues: in its game note.
- **Translator and runtime for the new title (recomp, all opt-in per profile):** AJM Opus decoding (`NPS5_AJM_OPUS`) and the PS5 AJM batch builders, the VP9 VideoToolbox host decoder (`NPS5_RY_VP9_HOST=vt`), guest argv words (`NPS5_GUEST_ARGS`), the tick clamp (`NPS5_TICK_MAXDT`, read-only probe `NPS5_GAMETIME_PROBE`), an indexed guest VM map (`NPS5_DMEM_FASTMAP`), a binary-searched Kyty range table (`NPS5_KYTY_RANGES_FAST`), MONITORX/MWAITX and ENDBR decoding (`-mwaitx-pause`, `-cet-nop`), comma lists for `-hle-replace`, and `NPS5_KYTY_WATCH_REPAIR` (off by default: repairs and reports a page protection a dropped or failed watch call left behind).
- **Rayman Legends Retold: MetalFX temporal + contrast-adaptive sharpening replace the game's FSR 3.0 pass (Kyty, profile).** `KYTY_METALFX_UE=fsr30` finds the FSR 3.0 block in the resource table (dynamic resolution, UV motion role, slots named by `KYTY_METALFX_UE_ROLES`) and feeds MetalFX temporal (`KYTY_METALFX=temporal`, motion/jitter signs `-1`/`1`); `KYTY_SHARPEN=cas:0.4` follows the MetalFX output (B10G11R11 variant). A USER look at level 1: "this metalfx looks good". Default off in Kyty; on in this title's profile only (`--env KYTY_METALFX=off --env KYTY_METALFX_UE=off --env KYTY_SHARPEN=0` turns it off). Unit tests: metalfx_ue 155 checks, sharpen_logic, metalfx_logic.
- **Rayman Legends Retold: the church level strobe is greatly reduced (Kyty `KYTY_TEXCACHE_FORMAT_SEPARATE=1`, profile).** A frame graph that reuses transient memory put a float colour target on bytes a uint image had used, and every frame of one of the two per-frame colour sets came out black. A writing binding of another numeric group (float / normalised / integer) at an equal address now gets its own image; reads, same-format and same-group pairs, depth and block-compressed images are unchanged. Tests: overlap_resolve 121 checks.
- **Rayman Legends Retold: the level-1 mushroom and character flicker is fixed (Kyty `KYTY_STENCIL_SAME_PLANE=1`, profile).** A stencil plane's second record follows its holder instead of keeping a stale copy. A USER playtest of the release candidate: "mushrooms look fixed, Rayman fine too, also the enemy fine". Test: stencil_same_plane 23 checks.
- **Rayman Legends Retold: static list 3,205 shaders / 3,808 permutations / 2,740 pipelines (was 3,116 / 3,696 / 2,452).** The player path built 15 pipelines the first list lacked (7 Metal libraries and 5 pipelines compiled while playing in the first level run); every journal of the playtest sessions was folded in with `kyty_pipeline_list export --base` (hashes and keys only, no shader code: `verify-pipeline-list.sh`).
- **Rayman Legends Retold: the profile names `KK_COMPILE_STATS=10`** (the shader gate reads the `[kk-archive] stats` line; every other title had the row), **and `nps5 health` no longer calls the run-time settings line for the soft command-buffer assert a crash** (HEALTH reported a crash on clean 01.019 runs).
- **Known issues to be fixed in v1.5.2 (Rayman):** a one-frame vertex stretch on some first level loads (the first-touch heap fix, `KYTY_DMA_PREFAULT_*`, is in the code and off: a playtest of it ended in a bus error), black landing dust, two short hitches in the intro on the first start, some levels darker than on the console (no ray-traced ambient), fog levels such as OMX1 at about 30 fps or just below on an M4 Pro, and an occasional black cold start of Sons of Sparta (1 of 3 cold starts on fresh homes).
- **Astro's Playroom: the default render size is MetalFX spatial from a 1440p scene to 4K (recomp profile).** With hardware ray tracing on (below), PlayStation Labo took 44.0 ms per frame at native 4K (75 % game speed) and takes 25.3 ms at the new default (100 %); M5 Pro, one run each, 2026-12-09. Native 4K and the other sizes stay in the Graphics menu.
- **`nps5 health` (nps5).** One HEALTH line per run and per prepare: the driver cache against its cap, the start replay, journal records not published, live compiles, skipped draws, crash, frozen frame dumps, footprint against the guard; printed at the end of `nps5 run` and `nps5 cache prepare` (`NPS5_HEALTH=0` turns it off). `shadergate --release` fails on a HEALTH FAIL (frozen frames alone never).
- **Astro's Playroom: PlayStation Labo lit correctly with hardware ray tracing (contributed by AsynchronousAI, nativeps5 #10 and nativeps5-kyty #5; KosmicKrisp 0052, Kyty, profile).** KosmicKrisp patch 0052 adds `VK_KHR_acceleration_structure` and `VK_KHR_ray_query` on Metal (Apple GPU family 9: M3 and later; `KK_RAYTRACING=0` hides them), and Kyty traces Playroom's wave32 BVH walk with host ray queries (`KYTY_RT_HW=1`, on in the PPSA01325 profile; other titles do not request the extensions). Box 3 (M5 Pro), Labo started without a save, one run per side, 2026-12-06 and 2026-12-09: the lighting and shadows are correct (frame mean brightness 155 against about 8) and no frame takes over 100 ms (without it the budget guard skips the lighting and a frame takes 0.7-0.9 s about every 10 s), at 22.4-22.6 fps, 74-75 % game speed (frames over 33.3 ms slow the game clock), against 27.9-32.7 fps, 90-92 %, black. On M1/M2 the switch turns itself off and the guard runs as before. `scripts/playroom-start-level.sh <level>` starts a level without a save (folder or `.pkg` game). Off: `--env KYTY_RT_HW=0` (then prepare again).
- **No live compiles at the first ray tracing frame (Kyty, `KYTY_RT_HW_PREWARM`).** With `KYTY_RT_HW` the first ray tracing dispatch of a level compiled 6 Metal libraries and 6 pipelines in play (about 0.5 s; the TLAS/BLAS walk pipelines, KosmicKrisp's instance conversion and three `vkCmdUpdateBuffer` copy kernels), after any prepare. They are now built at start-up whenever `KYTY_RT_HW` is active (a command buffer recorded and never submitted reaches the driver's helpers), so `nps5 cache prepare` stores them: box 3, fresh prepare on the new stack (gate PASS) then Labo with ray tracing on: 0 shaders, 0 Metal libraries and 0 pipelines compiled in play (before: 6 and 6), lit (frame mean 155.5), 22.7 fps, p95 44.9 ms, no frame over 100 ms, 76 % game speed, peak 12.3 GB; the start-up prewarm takes 37 ms from a prepared cache. `KYTY_RT_HW_PREWARM=0` turns it off.

- **`nps5 health`: one cache HEALTH line per run (this repository).** `nps5 run` and `nps5 cache prepare` end with it (driver cache cap, boot replay, not-published records, skipped draws, live compiles, crash, frozen frames, footprint vs the memory guard), `nps5 health <run dir>` reads any finished run, and the release shadergate fails a run dir whose HEALTH is FAIL. Advice only for players: it never changes a run's exit code (`NPS5_HEALTH=0` turns it off).

## v1.5.0

**Update note: every title needs `nps5 build` and `nps5 cache prepare` again.** `nativeps5-recomp` and `nativeps5-kyty` move to `v1.5.0` together with this repository (components.lock); `nativeps5-anyps5` stays at `v1.4.7` (unchanged). Kyty's code generation changed (the foliage wind variants), so the shader caches of v1.4.8 are not used; `nps5 cache prepare` builds the new ones (with the progress card, as before).
- **v1.5.0 docs: M4 Pro numbers (single runs).** Sky Garden on an M4 Pro (20-core GPU, 24 GB) with the M5 Pro test rig: 30.98 ms per frame in v1.4.8, 22.83 ms in v1.5.0 (one run each, 0 live compiles); see the README performance table.
- **ASTRO BOT EU 01.019: more frames per second than v1.4.8 in the two levels we measured (+34 % and +47 %; frame time -26 % and -32 %).** v1.4.8 against v1.5.0 on the same Mac, both with their own cold `nps5 cache prepare` and 0 shaders compiled while playing in the v1.5.0 runs; Apple M5 Pro (test rig: 540p render, a still pad script, the command processor's own wall time per frame, A-B-A order, one v1.5.0 run per level): **Sky Garden 47.15 / 47.20 -> 35.10 ms per frame (about 21.2 -> 28.5 fps, -25.6 %)**, **the mana-tree level 50.7 / 51.3 -> 34.64 ms per frame (about 19.6 -> 28.9 fps, -31.9 %)**; the memory footprint plateau drops by about 1.4 GB (13.5 against 15.0 GB in Sky Garden, 14.2 against 15.6 GB in the mana-tree level). The gain comes from the foliage wind level 1 default, the GI probes off by default, and the memory work below. SAROS and Astro's Playroom: no speed change (SAROS frame interval 30.2 ms against 30.4 and 31.3 ms for v1.4.8, both at the 30 fps cap). M4 Pro (20-core GPU) numbers are not measured yet and will follow.
- **ASTRO BOT EU 01.019: foliage wind level 1 by default (Kyty, profile).** The wind-moved plants are drawn without the game's own wind-displacement feedback store (`KYTY_FOLIAGE_START=still=0,fast=1`, table `games/PPSA21567/foliage.tsv`); the vertex output is exact and the GPU keeps its vertex reuse. Box 3 (M5): 43.1 -> 30.5 ms per frame in one wind-heavy level, 51 -> 32.6 in another; wind-heavy levels -6.7 to -18 ms per frame. Shift+7 picks the wind level (1 > 2 > 0; 0 is the game's own wind, 2 acts only while STILL is on), Shift+8 stops the wind (STILL); both need `--scenery-keys on`. The prepare builds every state of every listed wind pipeline (`KYTY_FOLIAGE_PREWARM`), so the keys compile nothing in play. Off: `--env KYTY_FOLIAGE_START=fast=0`.
- **ASTRO BOT EU 01.019: the game's own temporal upscale plus a light sharpen is the new default upscaling (recomp profile, Kyty).** The `upscaling` default moves from `metalfx720` (MetalFX spatial, which scales the raw jittered frame, so hard edges stair-step and shimmer on 01.019) to `gameres720`: 720p render, the game's own temporal upscale to the output size, then `KYTY_SHARPEN=cas:0.8`, a contrast-adaptive sharpen of that upscale's output (before the game's post-processing and HUD, so text is not sharpened). It works at any render size, including the 720p -> 540p dynamic switch, with one scratch image and no rebuild. Measured on box 3 (M5; frame dumps of hero_kratos at 720p and 540p, the hub and Sky Garden at 720p): edge shimmer stays at the level of the unsharpened temporal upscale (96 % or more below MetalFX spatial at hero_kratos), thin geometry and walls gain 9-14 % mean gradient (strength 0.8); the cost is 0.4-0.5 ms per frame (hero_kratos, 720p, frame cap off: 22.27 -> 22.77 ms, 2 runs each); at the 30 fps cap the hub and Sky Garden runs show no fps loss (p50 30.0 with it; 30.0 and 28.7 without; 1 run each). The pipeline is built at start-up and in every `nps5 cache prepare` run, so a prepared cache compiles nothing in play. `--env KYTY_SHARPEN=0` turns the sharpen off; `NPS5_ASTRO_UPSCALING=metalfx720` brings back the v1.4.8 upscaler. Kyty's sharpen is off unless a profile or `KYTY_SHARPEN` sets it, so other titles are unchanged.
- **ASTRO BOT EU 01.019: global-illumination probes off by default, Shift+6 to compare (recomp, Kyty, profile).** A run-time patch point of the 01.019 table (`gi_probes`, the probe flag read as 0): flatter indirect light, Sky Garden -3.5 ms per frame on an M4 Pro. Shift+6 switches the probes on and off in play (`GI: ON` / `GI: OFF`; generic Kyty patch key `NPS5_PATCH_LIVE_KEY`); the prepare builds both states. Off for a session: `--env NPS5_ASTRO_GI_PROBES_OFF=0`.
- **ASTRO BOT EU 01.019: less memory at the same speed (Kyty, KosmicKrisp patches 0049-0051, profile).** `KYTY_DRIVER_CACHE_PERSIST_MAP=1` keeps the driver cache file a read-only mapping that KosmicKrisp borrows, `KK_SPIRV_COMPRESS=2` keeps shader-module SPIR-V packed in a spill file. Box 3 (M5), one level, n=2: -1.58 GB footprint plateau, -1.60 GB run maximum, CpGaps wall 45.4 vs 46.7 ms per frame (inside noise), 0 live compiles. Off: `--env KYTY_DRIVER_CACHE_PERSIST_MAP=0 --env KK_SPIRV_COMPRESS=0`.
- **`nps5 cache prepare`: no live compiles after a re-prepare (nps5).** When pass 1 loaded every shader from the metallib store (a second prepare, or an update whose shaders were all built before), pass 1's directory is kept and pass 2 only adds our generated Metal kernels and graphics pairs. Its driver cache, kept too, already sat at the replay limit, so pass 2 built one pipeline and no graphics pair, and every pipeline with one of our pairs compiled in play (box 3: 2 pipelines, 1.1 s, at the first pair of a level). Pass 2 now sets that driver cache aside and replays the whole list (the kept archive answers the rest). Present since v1.1; it shows once a list fills the driver cache (EU 01.019): v1.4.8 players who prepared a second time had these live compiles.
- **ASTRO BOT EU 01.019: the start replay and the prepare's final archive pass work again (nps5, game.tsv `cache cap_mb=`).** With the foliage variant records the 01.019 list fills a 939.6 MB driver cache, over the replay limit of 896 MiB (7/8 of the 1024 MB cap). Kyty's replay builds nothing on a cache over that limit, so every normal start skipped its pipeline replay (the pipelines were created at their first draw in play) and the prepare's final archive pass rebuilt nothing (a pipeline archived from a source-compiled library compiled live, 72 ms, in a Sky Garden smoke). New `cache cap_mb=` word: a title's own driver cache cap (1024..3584; Kyty discards a cache above it); 01.019 uses `cap_mb=1536 limit_mb=1344`. Other titles keep 1024 / 896. The final archive pass and `nps5 cache heal` also set a driver cache at the replay limit aside first, so their replay always covers the whole list.
- **ASTRO BOT EU 01.019: 15 more pipelines in the shipped list (harvest).** Every 01.019 pipeline journal of 2026-12-01..06 (the USER play sessions with GI off, foliage level 1 and STILL, laptop and box-3 homes), `kyty_pipeline_list export --base` + merge, foliage variant records left out (the prepare builds them from the stock records): +15 pipelines (4 GI-off), +1 vertex shader, +2 permutations (1,764 shaders, 2,020 permutations, 3,557 pipelines).
- **Trophies (opt-in `NPS5_TROPHIES=1`; contributed by AsynchronousAI, pull requests nativeps5 #9, recomp #7, kyty #4).** The NpTrophy2 and NpUniversalDataSystem calls are forwarded to Kyty, which keeps the title's trophy state; a SwiftUI trophy viewer (`tools/trophies`, bundled in packed apps) and a Trophies Viewer menu item (only with the switch). Off by default; nothing changes without it.
- **ASTRO BOT EU 01.019: no live compile at the colour-to-depth copy (Kyty).** The renderer's own colour32 -> depth copy pipeline (D32 and D32S8) was built on the first such copy in play, so a prepared cache still compiled 2 Metal libraries + 1 pipeline live the first time a level did it (`path_maker_mana_tree`; found at 540p). `KYTY_HELPER_PREWARM=1` (on in the preset) now builds both at start-up, so a prepare archives them. Players need one `nps5 cache prepare`; no codegen change.

**Known issue (ASTRO BOT EU 01.019, under investigation):** on the brick-paved plaza of the "Apes on the Loose" level (`hero_ape_escape`) a tester sees a flat, beige disc around Astro on the paving; the surrounding tiles are normal. Not reproduced in our automated runs yet; the lead is a paving texture drawn at a coarser detail level than its neighbours. Nothing else in the game is known to be affected.


## v1.4.8

**Update note: every title needs `nps5 build` again.** `nativeps5-recomp` and `nativeps5-kyty` move to `v1.4.8` together with this repository (components.lock); `nativeps5-anyps5` stays at `v1.4.7` (unchanged). The runtime every translated title carries changed (cheat patch points, physics clamps). The Kyty codegen fingerprint is unchanged (`fp-549e3f88`), so shader caches stay valid. ASTRO BOT EU 01.019 needs `nps5 cache prepare PPSA21567` once (6 more pipelines, M5 / M6 pair rows) and Astro's Playroom `nps5 cache prepare PPSA01325` once (511 pipelines).

- **ASTRO BOT EU 01.019: flowers off (opt-in, `nps5 run PPSA21567 --flowers off` or `NPS5_FLOWERS=off`; Kyty).** For weaker or 16 GB Macs: 38 instant draw-skip rows (one mesh of a program pair each; hashes and index counts only) leave out the flowers of four levels from the first frame, without the scenery keys; nothing else changes. Box 3 (M5 Pro, 540p, 0 live compiles, frame-weighted wall ms per frame): 47.4 -> 45.4 in one level, 46.0 -> 41.9 in another, game speed 98-105 %. Default on: the launch is unchanged. The same rows act on key 6 with `--scenery-keys on`.
- **Cheats (opt-in, off by default; recomp, Kyty).** ASTRO BOT 01.007 and EU 01.019 and Astro's Playroom 01.905: infinite jumps and invincibility as run-time patch points (`NPS5_ASTRO_CHEAT_JUMP`, `NPS5_ASTRO_GODMODE`, `NPS5_PLAYROOM_CHEAT_JUMP`, `NPS5_PLAYROOM_GODMODE`) and in-game keys 0 and - (`NPS5_CHEAT_KEYS=1` with `KYTY_SCENE_KEYS=1`), listed in the 4 help panel; while infinite jumps is on a held Cross repeats (`NPS5_CHEAT_JUMP_REPEAT_MS`, default 220). New patch op `skip-store` (a memory store not executed while the flag is on). Tests: patch-site shape, size and sha256 per build, the lifted skip-store and branch-always (invincibility shape) run on synthetic code, the key model. Invincibility was toggled in runs but not proven by a hit in a scripted run.
- **Live physics key on Shift+9 (opt-in `NPS5_PHYS_LIVE_KEY=1`, Kyty + recomp).** The key moves from 0 to Shift+9 (0 and - are the cheat keys); each press cycles the mode and the message shows it; on a title without a world step shim (`NPS5_PHYS_LIVE_OBJONLY=1`, Astro's Playroom) it switches the object dt clamps on and off. No key is shared: plain 9 stays the scenery key 9 and Shift+9 never changes the scenery while the physics key is on (tested for every switch combination), keys 4-8 stay scenery, 0 and - stay the cheat keys.
- **Astro's Playroom: object dt clamps (profile, recomp).** The big-leaf plant, the dynamic grass mover and the fan lift updates run at most 1/60 s per call (`NPS5_PHYS_DTCLAMP_OBJ` in the profile and in `games/PPSA01325/game.tsv`). Experiment plumbing that stays off (no profile sets it, no fix is claimed): `NPS5_PHYS_DTSUB_OBJ` / `NPS5_PHYS_DTSUB_MAX` (object substeps) and `NPS5_RENDER_DT_MAX_US` (render-stage dt cap). The wind / grass sway flicker in one level is still open.
- **Astro's Playroom: start a level directly (`nps5 run PPSA01325 --scene level:<name>`)** with the args overlay `games/PPSA01325/levelargs/args.txt`; the name must be one level folder name (letters, digits, `_ . -`), anything else is refused. Warm list 511 pipelines (380 shaders, 444 permutations); a test pins the counts.
- **ASTRO BOT 01.007: the physics words reach `nps5 run` too (profile).** The fix 01.019 got in v1.4.7: `NPS5_PHYS_SUBSTEP_WORLD_CLAMP=1` and `NPS5_PHYS_DTCLAMP_OBJ=all` of the recomp profile reached only a double-clicked `.app`; `games/PPSA21564/game.tsv` now carries them. Synthetic tests only (no run on this build).
- **ASTRO BOT EU 01.019 on M6 Macs (class g18): the pair rows follow the M6 re-validation (list).** 454 rows after the g17 and g18 steps (tests/data/g18val019.tsv). Correctness only, no timing claim.
- **Scenery keys:** mesh rows (`n=<index count>`) for the instant draw skip, a local copy of package-backed level sources, the loaded level's files are never repointed mid-level.
- **ASTRO BOT EU 01.019 on M5 Macs: 7 graphics pairs back to KosmicKrisp (list).** On M5 (class g17) their pixel program runs in both its LOD-statistics and its plain form, but only the LOD-statistics form had our text, the one-sided case behind the v1.4.7 long-grass flicker; the rows leave the g17 list (tests/data/g17twin019.tsv), no shader text changes.
- **ASTRO BOT EU 01.019: 6 more pipelines in the shipped list (harvest).** A 23-level play session recorded 6 pipelines the list lacked (no new shaders or permutations; one level the list had never tagged). `kyty_pipeline_list export` of the session journal (`--base` the shipped list) + `merge` adds them: 1763 shaders, 2018 permutations, 3542 pipelines, and more level tags. No-game-code proof and ship record re-run; a test checks the counts and the new level tag.
- **Release gates (maintainers).** `shadergate.py prepare` fails a prepare whose warm start ended with an error ("warm start N ended rc=X"; such a prepare leaves the pipelines only a warm start builds to compile in play). EU 01.019 custom-pair floors follow the v1.4.8 list (owner OK): M5 (g17) and M6 (g18) 55 -> 52 matched pairs (5 matched pair keys left the list, 2 were added); M4 (g16) 55 -> 52, measured: a cold prepare on an M4 Pro matched 101 of 111 listed kernels and 52 of 271 listed pairs. The M4 (g16) use floors follow the v1.4.7 pair pull (re-emitted from the M4 Pro Sky Garden smoke, as the M5 row was in v1.4.7): graphics overrides used 71 -> 14 (36 -> 12 distinct pairs); compute use 20 unchanged; the 24 pairs no longer used all left the list in v1.4.7. `shaderseal`: an emitted shader list gets a sealed provenance manifest and a policy file.

**Known issues (v1.4.8):**

- Astro's Playroom: the wind / grass sway flicker in one level is still open (parked); the object clamps do not fix it and the experiment switches stay off. The fan lift is clamped, not proven fixed.
- ASTRO BOT EU 01.019: the green shimmer on grass is still open. The foliage-off / no-sway work is not in this release.
- SAROS: a fresh prepare still leaves 2 driver pipelines and 3 Metal libraries to build in the first 150 s of play; the release allowance (`scripts/gates/allow/PPSA07631.tsv`) is unchanged, the Kyty fix is still planned.
- ASTRO BOT EU 01.019 on M5 and M6 Macs: few of our graphics shaders are in use (Sky Garden on M5: 4 overrides, 3 distinct pairs).

## v1.4.7

**Update note: every title needs `nps5 build` again.** `nativeps5-recomp`, `nativeps5-kyty` and `nativeps5-anyps5` all move to `v1.4.7` together with this repository (components.lock); they must be updated as a set, because the translator now routes four more AGC calls to Kyty. The Kyty codegen fingerprint is unchanged (`fp-549e3f88`), so shader caches stay valid. ASTRO BOT also needs `nps5 cache prepare <id>` once for the new shader lists, and SAROS once for its bigger list.

- **Your dump, folder or package: nothing to choose (nps5).** `GAME` in `titles/<id>.env` (the old `APP0` still works) is your dump of the game version the profile names, as its folder or as its `.pkg`; nps5 recognises a package by its bytes, makes the game folder once (`<scratch>/game/<package name>/app0`: the executables as they are, stubs for the rest), finds `nps5-pkgfsd` itself and reads the rest from the package. `nps5 build <your .pkg>` builds from that folder. A build is now recognised by its content: build rows carry `canon=` (the program inside the eboot), so every dump of that version is the same build, whatever form it keeps the eboot in, and no longer stops with "no build row" (one row per version; the whole-file `eboot=` stays). Cache folders, shader lists and their proofs are keyed as before (fp-549e3f88 unchanged; no cache goes cold). The `PKG`/`PKGFSD`/`PKG_CACHE_DIR` keys and the `NPS5_PKG*` words keep working and win; when `GAME` is the `.pkg`, a `PKG` / `NPS5_PKG` that names another package is refused (one package per start). A package replaced under the same name gets its game folder made again from nothing, and a first start from a package has its level fixes.
- **ASTRO BOT EU 01.019: hair and skin dt clamp (recomp, profile).** The 01.019 physics table gains auto dt clamp slots for eleven per-object updates that take the frame dt once per frame and were not covered by the named slots (found with the counting-wrap probe); they stay off unless named. The 01.019 profile names six of them (`NPS5_PHYS_DTCLAMP_OBJ=all,a4502f90,a4502150,a454d6f0,a454cb30,a451d4c0,a109bb60`: two skin component update pairs, the hair attachment update, the model sub-update the skin calls). USER play session confirmed the hair fixed with the drawbridge and the arrow puzzle working; box A/B: the dt those updates saw 0.041 -> 0.0167 s. A test fails if another profile names an auto slot or the 01.019 set changes. 01.007 is unchanged.
- **ASTRO BOT EU 01.019: the physics words now reach `nps5 run` too (profile).** The recomp profile's `NPS5_PHYS_SUBSTEP_WORLD_CLAMP=1` and `NPS5_PHYS_DTCLAMP_OBJ` were written only into the app's `launch.env`, which only a double-clicked `.app` reads; `nps5 run` (the guide's `--play` path) started without them, so the world clamp and the object dt clamps listed as on in `games/PPSA21567/README.md` were off there (v1.4.6 and the first v1.4.7 RC smoke logged no `[physsub] dtclamp on` line). `games/PPSA21567/game.tsv` now carries the same two words; the RC player-path run logs `dtclamp on` for the named slots and all six auto slots. 01.007 is unchanged.
- **ASTRO BOT EU 01.019: `MallocLargeCache=0` (profile, Kyty back end).** libmalloc returns freed large blocks at once. M5 Pro, hero_drake, n=3 per arm: footprint -1.2..-1.5 GB at the same level second (Malloc Large 1.75 -> 0.55 GB), frame time and game speed unchanged. M4 Pro laptop A-B-A (path_maker_mana_tree, 1 run without, 2 with): second-half median -0.35..-0.42 GB, no `[mem]` sample over 500 ms. Register row in `games/PPSA21567/promotions.tsv`; EU 01.019 profile only (no SAROS / 01.007 A/B). **ASTRO BOT memory trim now only on 16 GB Macs (`ram<=16`):** memory is the limit only there. On box 3 (M5, 24 GB) hero_aloy +90 median fps was 20.2, 21.4 and 20.3 with the trim and 25.3, 22.4, 20.9 and 21.1 without it; runs on this route vary widely, so no frame-rate claim either way. SAROS keeps the trim on every Mac (it needs the headroom; a 150 s smoke without it ended normally, peak not recorded).
- **SAROS: the game's scalability settings and the memory words (profile, `nps5 run`).** New profile row kind `usersettings` (scripts/nps5lib/usersettings.py): before the game starts, `nps5 run` adds the listed keys to the game's own settings file below `/download0` when they are absent. A value the player set stays, a missing file is created, an edited file is copied to `.bak-nps5` first, and `NPS5_USERSETTINGS=0` turns it off. Titles without the row are unchanged. SAROS uses it for the 12 scalability groups `sg.*Quality=0` (until now a hand step in its README) and also gets `MallocLargeCache=0`, `KYTY_TEXTURE_STAGING_MB=64`, `KYTY_TEXTURE_RESIDENT_TRIM=1`, `KYTY_TEX_MIP_SKIP=2` and `KYTY_MEMTRIM_BIG_WIDTH=2400` (Kyty back end). M5 Pro 24 GB, a save at the prologue, 150 s, one run per arm: with the default groups and without the memory words the footprint guard stopped the title 32-63 s in (17.5-17.9 GB); groups at 0 + memory words: p50 28.2 ms after the prologue movie (default groups: 93-96 ms), peak 14.0 GB. The settings file needs `USERDATA` in `titles/PPSA07631.env` (README step 3).
- **SAROS: a bigger warm shader list and a higher memory guard.** The list is the v1.4.3 one plus everything a 6 minute play session compiled: 1,988 shaders, 2,245 permutations and 468 pipelines (was 1,392 / 1,550 / 410; hashes only, the code comes from your own copy of the game). M5 Pro: `nps5 cache prepare` 11 min from cold; the next 150 s run compiled 0 shaders and 0 compute programs. The profile also sets `KYTY_PIPELINE_LIST_TWINS=1` (as ASTRO BOT does): the prepare builds each listed pipeline in both mip-statistics forms of its pixel shader, because a draw picks the form from the textures bound to it and the list holds only the form the recording session journaled. Fresh cache, first 150 s of play: 2 driver pipelines and 3 Metal libraries built in play (84 ms; without the word 123 and 116, 3.3 s of draw wait); the prepare takes 12 min (10.5 without). The footprint guard is 18432 MiB (was 17408; raised by the owner after a session reached 17,479 MiB); that run peaked at 15.0 GB. `kyty_pipeline_list verify --programs` proves a list exported from a program cache.
- **Astro's Playroom (`PPSA01325`, preview; contributed by AsynchronousAI, pull requests nativeps5 #5/#8, recomp #3/#6, kyty #3).** A profile for your own decrypted dump of 01.905.000 with the upstream pipeline list shipped as a warm list (hashes only; no-game-code proof re-run), a memory guard row on 24 GB Macs and up only, and a Render Resolution choice (native 4K, 1440p, 1080p, 720p) in the macOS Graphics menu and the recomp profile. Runtime pieces (recomp): game speed follows real time (timestep replacement), the PS5 language parameter (id 400), the font letter-step call, save memory written when the title sets it, `NPS5_VFS_MISS_LOG=1`, and four more AGC exports routed to Kyty (`sceAgcFuseShaderHalves`, `sceAgcDcbSetIndexSize`, the two `sceAgcDmaDataPatchSet*`). Packer: `tools/pack_standalone_app.py` and `nps5 build` bundle the Kyty library and the composed environment into the `.app` (`NPS5_BUILD_KYTY_LIB`).
- **Astro's Playroom: MetalFX upscaling (Kyty `KYTY_METALFX_PASS=<hash>:input`, profile).** The title's anti-aliasing output is scene-sized and a final colour pass stretches it to the 4K display buffer, so MetalFX never saw an upscale. The new `:input` layout scales that pass's scene image to the target size with the MetalFX spatial scaler into an image of its own and lets the game's pass (and the HUD after it) run unchanged at full size. The render-scale choice gets three MetalFX options (scene 1440p / 1080p / 720p, upscaled to 4K), and the profile's MetalFX rows follow them. Default off for every other title.
- **Touch pad: the mouse, the virtual pad and the network pad (Kyty, AnyPS5).** Without a DualSense, a left-button drag in the game window is touch-pad finger 1 (a click is a short contact; `NPS5_MOUSE_TOUCHPAD`: on unless the active pad has its own touch pad, `0` off, `force` on). Real pads: touch contacts reach the host pad library at its 1920x1080 scale and keep their slots; a touch can claim player 1. `NPS5_PAD_NET` v2 carries two touch contacts (v1 senders and listeners keep working). `NPS5_VPAD_SCRIPT` gains a swipe step (AnyPS5 Kyty host), and comments in a script run to the end of their line.
- **Review fixes of the contributed changes.** The four new AGC routes fall back to AnyPS5 when an older Kyty library lacks them (a stop before); `sceKernelMtypeprotect` no longer invalidates every texture and buffer of the range under Kyty (the CPU-write notice for the font and video decoders still reaches Kyty); the save write-through stops at the title's first Sync and never replaces a save it could not read (first write keeps `memory.dat.bak`); the 1:1 MetalFX resolve (`KYTY_METALFX_AA=1`) keeps the input-width cap; the render-size menu writes the settings file the runtime reads (real path of the app folder), replaced atomically; three words of another title dropped from the Playroom profile. All with unit tests on synthetic data.
- **SAROS release gate (maintainers).** The zero-live-compile gate allows exactly 2 pipelines and 3 Metal libraries for SAROS (`scripts/gates/allow/PPSA07631.tsv`, reason per row): 14 list records of 3 vertex shaders the list loader cannot publish (it re-derives another static key) and one Kyty utility pipeline that no list holds. A Kyty fix is planned for v1.4.8; a test pins the numbers.
- **`kyty_pipeline_list verify --programs` (Kyty)** takes a program cache as known code, so a list exported from a program cache can be verified.
- **Translator: MOV moffs forms A0-A3 (recomp, upstream PR #4 by Michael McCrimmons).** A MOV with a 64-bit absolute address in the instruction was a trap site (`_recomp_unsupported_instruction`); it is now a load/store at that address. Titles without these forms translate unchanged. Tests run each direction and operand size against x86-64 under Rosetta 2.
- **Recomp, ASTRO 01.019 table only:** the particle-system update is modelled in the inner physics split, the frame dt is kept when the inner drain refuses the system list, and a `render_sizes` hint lets the G-buffer copy remap find the render size on 01.019's table-word size settings. Opt-in playtest switch `NPS5_PHYS_LIVE_KEY` (default off).
- **Kyty preset:** `KYTY_EOP_TIMESTAMPS=cbtime` (was `gpu`, which `nps5 run` refuses under the GPU-profile ban). Every shipped profile already set `cbtime`, so no shipped title's settings change; a new profile on the bare preset now starts.
- **ASTRO BOT (01.007 and EU 01.019): 31 Metal pair rows (14 shader texts) no longer ship.** They broke their own correctness rule when re-checked (laptop M4 re-validation of the v1.4.6 rows with recorded failures, or the failure recorded on their own GPU class); KosmicKrisp's own shaders are used for them. 10 listed pair keys leave each list; the 01.007 M4 prepare floor follows (188 -> 177 matched pairs, an upper bound from the first pull of 32 rows / 11 keys; the note is printed by the shader gate on every run).
- **One of the 32 rows first pulled is back under a new registered near-exact rule, `outprec:1d` (decision D122, USER "allow denormal-only").** It is `outprec:1` plus one exception: a 16- or 32-bit float output lane that differs by more than 1 stored unit still passes when both values are zero or denormal (below the smallest normal number of that format) and differ by at most that smallest normal. 8-bit / packed / integer targets, buffers, NaN and infinity are never covered. The row (M4 class only, the world map) differed only in such denormal lanes (about 3e-7 on values about 3e-5) on every recorded level input on the M4; its M5 and M6 rows stay pulled. Validator: `near.py` in the private validation tooling, with synthetic unit tests; the list test checks every row's rule against the registered rule list.
- **ASTRO BOT (01.007 and EU 01.019): 6 Metal compute rows (5 kernel texts) no longer ship.** Replayed on real inputs captured in an 01.019 level (box 3, M5), each wrote output words that differ from KosmicKrisp's kernel (28 to 3,697 words of 7,992 to 34,200 written, exact rule broken), deterministically (our kernel re-run matches itself, KosmicKrisp's matches itself); the same texts pass on synthetic seeded inputs. 4 rows were for every Mac, 1 was M5 class, and 1 M4 row shipped only on that M5 verdict. KosmicKrisp's own kernels are used for them. Compute kernel prepare floors follow as upper bounds (01.007 M4 68 -> 64, 01.019 M5 106 -> 101, M4 68 -> 63, M6 68 -> 64, note printed by the shader gate).
- **ASTRO BOT EU 01.019: four more compute shader variants in the shipped list.** The harvestall gate with a cold-prepared v1.4.7 program cache found four compute override shaders whose second static variant (wave 32) the list lacked, so the level that dispatches them would compile it live. `kyty_pipeline_list export --programs` + `merge` (Kyty v1.4.6 tool) adds them: 1763 shaders, 2018 permutations, 3536 pipelines (+4 compute shaders and permutations; the merge also folds 5 duplicate shader and 6 duplicate pipeline records of the rebound list, nothing dropped by identity). No-game-code proof and ship record re-run; a test checks the four variants.
- **ASTRO BOT EU 01.019: no black flicker in long grass (Metal pair list).** The vertex texts of 87 pair rows are regenerated with the row's emitter mode plus `vsmodes` (the vertex float model that follows KosmicKrisp's own); every fragment text is unchanged (same sha256). Of the 88 pairs the laptop route draws, 43 stay: their vertex outputs match KosmicKrisp's vertex text of the same key with 0 differing position words (vssur, 96 vertices, 2 input profiles, other outputs within 1 ulp). 45 pairs (85 rows, every GPU class) leave the list and KosmicKrisp draws them: 7 could not be validated, 7 failed or skipped the vertex check, 4 failed the pair check, 27 were removed by twin closure (an LOD-stats group keeps both its instrumented and its plain row or neither, so the two never alternate between our text and the driver's). A tester confirmed on a play session (M4 Pro laptop) that the flicker is gone; the green shimmer on grass is a separate issue and still open. 465 rows (was 550). Not validated in this round: the g17/g18 rows of the kept pairs and the rows of pairs the laptop route does not draw. 01.007 is unchanged. Record and gate: `tests/data/ctlvs019.tsv`, `AstroVsExactGateTests` (VS exact + twin closure, synthetic and real list).
- **Release gates (maintainers).** The 01.019 M4 (g16) Sky Garden custom-shader floor is emitted from the v1.4.7 RC cold prepare and two player-path runs on an M4 Pro laptop: 101 kernels / 100 pairs matched, 20 compute (20 distinct) and 71 graphics (36 distinct) overrides used, 0 live compiles (was 63 / 100 / 0 / 0). The 01.019 key-guard account carries the rows taken over from 01.007 whose shaders the 01.019 list lacks. `shadergate.py floors` emits a title's custom-shader floor row from a passing prepare (its own "N of M listed kernels and P of Q listed pairs match" line) and passing game runs, and `shadergate.py game --release` fails a use floor of 0 compute and 0 graphics (the 01.019 M4 row was such a floor and checked nothing). The harvestall gate accepts an accounting file (`games/<id>/harvestall-account.tsv`) for override guests the list has no shader for (rows carried from 01.007 into the 01.019 lists), and fails an entry the list gains or a program cache translated.

- **Release gates (maintainers): EU 01.019 custom-pair floors follow the grass fix (USER OK).** The 45 pairs the vertex-exact regeneration dropped on purpose leave every GPU class's pair floor: M5 (g17) re-emitted with `shadergate.py floors` from the RC box-3 prepare and Sky Garden smoke (101 kernels / 55 pairs matched, 20 compute and 4 graphics overrides used, 0 live compiles); M4 (g16) and M6 (g18) pairs 100 -> 55 by the pair arithmetic, the g16 use counts to be re-emitted in the next laptop smoke. On M5 the Sky Garden route now uses 4 graphics overrides (3 distinct pairs) where v1.4.6 used 57 (22): the kept pairs were validated on M4 only, their M5 rows are re-validated for v1.4.8.
- **`profdrift`: a register row can name the Mac it was decided for** (`hw=<class>` in its note), and is then checked against the profile composed for that Mac; the EU 01.019 `MallocLargeCache=0` row names a 16 GB Mac.
- **Astro's Playroom game note** (`games/PPSA01325/README.md`) and a Games-table row in the README.

**Known issues (v1.4.7):**

- SAROS: a fresh prepare still leaves 2 driver pipelines and 3 Metal libraries to build in the first 150 s of play (84 ms in total); the release gate allows exactly these (`scripts/gates/allow/PPSA07631.tsv`), a Kyty fix is planned for v1.4.8.
- Astro's Playroom: only the opening, the DualSense tour and the hub are checked; the worlds beyond the hub are not in the warm shader list, and `nps5 run` cannot start one yet (game intents are planned).
- ASTRO BOT EU 01.019 on M5 and M6 Macs: far fewer of our graphics shaders are in use than in v1.4.6 (Sky Garden on M5: 4 overrides instead of 57; see the floor note above). The kept pairs were validated on M4 only; re-validating their M5/M6 rows is planned for v1.4.8.
- ASTRO BOT EU 01.019: the green shimmer on grass is a separate issue and still open.

## v1.4.6

**Update note: ASTRO BOT EU 01.019 (`PPSA21567`) rebuilds its shader cache once, from a much larger list.** The list is rebound for this release's Kyty codegen fingerprint (`fp-549e3f88`).

- **ASTRO BOT EU package build 01.019 (`PPSA21567`) is supported (preview).** It builds from your own debug/fake-signed package read in place (`nps5-pkgfsd`), with the same defaults as 01.007: MetalFX 720p and the automatic 720p / 540p render scale (measured on an M5 Pro in the first level, 95 s runs, n=1 each: 24.8 fps at 98 % game speed against 21.7 fps at 99 % at the game's 1080p). New: the [player guide and bring-up record](docs/astrobot-eu-01019.md) (build, prepare times, keys, save migration from 01.007, what was re-found and how it was proven).
- **ASTRO BOT EU 01.019: many more shaders and pipelines are prepared before you play.** The shipped list has **about 3x the shaders and 6.7x the pipelines** of the bring-up's first 01.019 list (579 shaders, 745 permutations, 531 pipelines; not released): **1,764 shaders, 2,019 permutations and 3,542 pipelines**; `nps5 cache prepare` now replays 4,048 graphics pipeline records (pipelines plus their twin forms) and 174 compute pipelines, and the release check runs compiled **0 shaders and 0 pipelines live**. The cost is a longer first prepare: 2,202 s (37 min) on an M5 Pro from an empty cache. The list starts from the KytyPS5 project's pipeline list for this title (KytyPS5/KytyPS5 `tools/PipelineLists/PPSA21567.kyplst`, recorded on 01.018 and shared by Jetsku; thank you), converted to our build and the Apple device form with the new `kyrebind` tool, merged with our own 01.007 and 01.019 lists, and rebound for this release's shader codegen. `pipelines.kyplst.ship` records its source and decision; a release whose list shrinks below 1,700 / 2,000 / 3,500 fails.
- **ASTRO BOT EU 01.019: our Metal shaders.** On M5 class (g17) 106 compute kernels and 100 vertex/pixel pairs match the 01.019 shaders, and a Sky Garden run used 21 compute and 53-57 graphics overrides (22 distinct pairs). M4 Pro class (g16): the M4 prepare matched 106 of 116 kernels and 100 of 330 pairs; their use in a run is not gated yet.
- **ASTRO BOT EU 01.019: fixes carried from 01.007, re-found for the new executable.** The 12 physics sub-step sites (Havok world step and its three callees, two bridge spring solvers, six object dt clamps; each confirmed two or more independent ways), the cloth dt clamp, the Apes on the Loose soft-lock fix (level file re-derived), the texture-name crash guard, and MetalFX / render-scale table words written before the game starts (a new patch kind; 01.019 reads the sizes from tables).
- **ASTRO BOT EU 01.019: no 20-25 s stop on the world map with an empty translation cache.** The first 01.019 profile carried no tier-1 seeds, so the world map's entry points were translated live; the seeds are in, and a test checks every physics profile carries them.
- **Build from exFAT, FAT, NTFS drives and SMB shares.** `nps5 build` skips the `._*` files macOS leaves on those drives; an nps5 home on such a drive keeps each title in an APFS disk image (`nps5-<id>.sparsebundle`) on that drive, created, mounted and remounted automatically; `-o` on such a drive puts the app into that image and leaves a stand-in `<Name>.app` that mounts it on a double click. APFS disks are unchanged; `NPS5_HOME_IMAGE=0` turns the images off.
- **A stopped `nps5 cache prepare` continues where it stopped** instead of starting over; the loading card says "resuming (N of T already prepared)" (Kyty `KYTY_PREPARE_CARD_NOTE`).
- **The program cache is saved on window close, Cmd+Q and SIGTERM** (Kyty, `KYTY_PROGRAM_CACHE_SAVE_ON_EXIT`, default on), so shaders translated in a session's last minute are not translated again next time.
- **`nps5 run` refuses a KosmicKrisp folder without its Vulkan ICD manifest** (exit 2 with what is missing) instead of a start that dies with "Vulkan Portability lacks VK_KHR_surface".
- **Scenery keys (opt-in `--scenery-keys on`): `nps5 run` says when a key takes effect** (the level files change, so at the next level entry; Kyty's "0 shader pairs active" is expected, no title ships instant rows), and a test checks the key table of every title that has scenery rows.
- **macOS menu bar with MetalFX choices (opt-in `KYTY_MACOS_MENUBAR=1`) and MetalFX frame interpolation (experimental, opt-in `KYTY_METALFX_FG`)**, contributed by AsynchronousAI, with KosmicKrisp patch 0045.
- **Opt-in switches, default off (no claim):** KosmicKrisp occlusion results accumulated across split render encoders (`NPS5_KK_OCCLUSION_ACCUMULATE`, patches 0047-0048, picked with authorship kept), exact compute grids for tessellated draws (`NPS5_KK_TESS_EXACT_GRIDS`, patch 0046), and two Kyty switches added for the GTA VI bring-up (`KYTY_SIDE_HOST_READBACK`, `KYTY_UNMAP_HOT_DROP`). None of them is turned on by any shipped profile.
- **Release gates (maintainers).** The custom-shader floor of `shadergate` takes optional distinct counts: the g17 Sky Garden graphics floor is "distinct + tolerance" (USER decision): all 22 distinct pairs must fire and the uses must be at least 53 (the same route varied 53-57); every other floor stays strict. `nps5 cache prepare` writes its console text to `runs/<id>/cache-prepare/prepare.out`, and the prepare gate reads it from the run folder alone.
- **ASTRO BOT: 6 custom Metal shader rows removed (2 shader texts).** Their outputs differed from KosmicKrisp in up to 19 of 8192 words on recorded level inputs on both M6 test machines (in 1 lane by more than 2 stored units for one text, in 14 for the other). KosmicKrisp own shaders are used for these pairs again. 12 further rows that the same check flagged (6 shader texts) stay, labelled `outprec:1` (no lane beyond 1 stored unit) or `outprec:2` (no lane beyond 2). List 530 -> 524 graphics rows.

## v1.4.5

**Update note: the first start after updating rebuilds the shader cache once.** The v1.4.4 clang-format commit is merged into the v1.4.5 Kyty line, and the codegen fingerprint follows the source text, so it changes from v1.4.4 and the program cache of v1.4.4 is replaced. Run `nps5 cache prepare <id>` ahead (or let the first start do it behind the loading card). ASTRO BOT on an M4 Pro laptop: about 18 minutes from an empty cache (10 min 19 s, then 7 min 39 s for the final passes after the first run was stopped by another GPU program; other work running), so plan on about 15 to 20 minutes. Your journals and saves are kept.

- **Pipeline fast-first is off by default (`KYTY_PIPELINE_FAST_FIRST=0` in `titles/kyty-preset.env`; the option is kept).** It measured no gain on KosmicKrisp and it crashed or stalled Sons of Sparta in about 4 of 6 starts. Set `KYTY_PIPELINE_FAST_FIRST=1` to opt in.
- **Kyty: use-after-free fix in fast-first.** The background optimizer could receive a transient tessellation shader module that had already been freed (KosmicKrisp `nir_shader_clone` crash). Kyty now pins the stage modules of a background compile (`nativeps5-kyty` pin moves to the fix commit).
- **ASTRO BOT: no live shader compiles after a fresh `nps5 cache prepare` (`KYTY_PIPELINE_LIST_TWINS=1` in its profile).** A draw uses either the mip-statistics form or the plain form of a pixel program, depending on the images bound to it, so one pipeline exists in two forms. The shipped list holds the form its recording sessions saw, and the other form compiled during play (hoover_beach after a fresh prepare: 12 shader libraries and 17 pipelines). The list replay now also builds the other form of every list pipeline (ASTRO BOT: 784 queued, 642 built); a play session of about 20 levels on the new build compiled nothing live. Cost, measured on an M4 Pro laptop: the first prepare takes about 15 minutes instead of 6, the KosmicKrisp archive grows from 358 to 475 MiB and the driver cache from 449 to 555 MB; a warm launch replays 3,180 pipelines instead of 2,538 (about +0.1 s). They are built in the one-time shader-cache rebuild above. Kyty switch, default off; no other title sets it.
- **Kyty: replay bookkeeping.** A shader permutation that another replay thread published at the same moment counts as present, not as skipped (the prepare gate's "requested == built" failed on 6 to 12 of 1,620 ASTRO BOT permutations, varying from pass to pass). The replay names each list record whose shader modules are not published (first 64, `KYTY_PIPELINE_REPLAY_MISSING_LOG`). Both decisions are unit-tested (`replay_skip_stats_tests`).
- **Tests:** `tests/test_game.py` checks the preset default and that only ASTRO BOT sets `KYTY_PIPELINE_LIST_TWINS`.

## Unreleased (v1.4.4)

**Update note: the first start after updating rebuilds the shader cache once.** `nativeps5-kyty` moves to `v1.4.4` with a new shader-compiler version (codegen fingerprint), so the program cache of v1.4.3 is replaced: the first start of each title replays its warm list behind the loading card, then `nps5 cache metal <id>` (or the start itself) regenerates our Metal rows. Measured from an empty cache: ASTRO BOT 17 min 37 s on an M5 Pro (machine idle), 16 min 32 s on an M4 Pro laptop (some other work running; plan on about 15 to 20 minutes); SAROS 9 min 46 s on the M5 Pro; later starts are unchanged. Your journals and saves are kept.

- **Cache compression on by default (APFS).** Shader and program caches are compressed in place after a run (`cachezip`; ASTRO BOT about -37 % disk, SAROS about -73 %), at a cost of +0.4 to 0.9 s on launch. Files that are APFS clones of another file are left as they are (compressing them would use more disk), and nothing is compressed while free space is below 5 GiB or twice the largest file. Off switch and details in `docs/reference/disk-space.md`.
- **Release gate: presence manifest of our Metal rows (maintainers).** `games/<id>/metal-expected.tsv` records, per row and GPU class (g16 / g17 / g18), whether the list ships it or why it is intentionally off (for example slower on M6); a unit test (`tests/test_metal_expected.py`) fails when a shipped row disappears from the list, a list row is missing from the manifest, or a row of the previous release vanishes without a reason, so a family of rows can no longer be lost silently. No change for players.
- **Release gate `keyguard` (maintainers).** A Kyty or KosmicKrisp change can move the key our Metal rows are found by; the rows then silently stop matching. `scripts/nps5lib/keyguard.py` checks every shipped row against the key the candidate stack produces and writes `games/<id>/keyguard.record`; `scripts/check.sh` refuses a tree whose record is for another Kyty commit, KosmicKrisp tree or list. No change for players.
- **ASTRO BOT: faster vertex shaders on M4 Pro / M5 / M6 class Macs (Kyty `vregion` emitter mode, default off, selected only by 30 verified list rows).** The vertex-input loads of 30 shader pairs are emitted as region loads with integer-only address chains: g16 (M4 Pro class, macOS 27.2.1) 12 rows, g17 (M5 class) 1 row, g18 (M6 class) 17 rows. Every row is exact or `outprec:1` against KosmicKrisp on every pipeline of its key and was timed on its own class at least twice (g18: four to six timings, one 1.48 outlier on one row), every other timing below 1.0 (shader time B/A: worst per row 0.50 to 0.89 on g16, 0.507 on g17, 0.56 to 0.87 on g18 (the 17th row 0.668)). What that is worth on the frame depends on how GPU bound a scene is; no frame-rate claim is made.
- **Updating macOS no longer throws away your shader history.** The cache folder name includes the macOS build, so an update (for example macOS 26 to 27) used to open an empty folder and the first start rebuilt only the shipped list. A start now adopts the newest cache folder of the same GPU family recorded for another macOS build: the pipeline journal and program cache come along, the shader stores that the old macOS compiled are dropped and rebuilt. If our Metal shader rows are missing for the new folder they are regenerated at the start (`NPS5_METAL_AUTOGEN=0` turns that off). A generation that was interrupted half way is set aside (`metal-shaders.partial`) and redone, and one that fails is not retried until an input changes (one `OFF` line per start). Unit-tested on synthetic folders.
- **ASTRO BOT, M4 Pro class (g16) and M5 class (g17): two compute shaders keep our faster text after the macOS 27 key change.** KosmicKrisp names these kernels differently on macOS 27, so our rows no longer matched; alias rows (same verified text) were added where it is faster: 0.88 of the time on g16 (M4 Pro, macOS 27.2.1) and 0.90 on g17 (M5 Pro), worst of three timings. Two other kernels were slower or failed the check and get no row.
- **Precision fix for mesh shading (Kyty).** The v1.4 shader compiler base no longer kept the exact float precision of mesh-shader programs (ASTRO BOT's booster_construction / robot_builder levels): its "position" precision slice did not follow values through the group-shared memory a mesh program stores its vertices in, so the slice was empty and the vertex maths could differ slightly from v1.2.3. The slice now follows positions through shared memory; the other 1,312 of 1,316 ASTRO BOT shader permutations (vertex, pixel, compute) are byte-identical, only 4 mesh programs change. Kill switch `KYTY_POSITION_SLICE_LDS=0`. Pinned by Kyty `precision_spirv_tests` (new, with a census golden) and a `keyguard` precision census here (`keyguard.py precision-record`).
- **ASTRO BOT: mesh-shader rows back, re-keyed after the precision fix.** The 9 mesh-pipeline rows (`mesh-twin`; g16 5, g17 2, g18 2) ship again under the keys KosmicKrisp gives their pipelines now (the precision fix changes the mesh programs, so the old keys can no longer hit). Their texts were regenerated with the final Kyty tool and checked on the GPU (Apple M4 Pro, macOS 27) against KosmicKrisp's own mesh text of the same shader on real captured inputs: primitive counts, every vertex position (bit for bit), indices, cull flags and the render targets are identical for all 5 pipelines and the 3 input windows tried, for both the plain and the spilled-LDS text (the g17 / g18 rows use the plain text, checked on the M4 Pro only: not re-run on M5 / M6 hardware). Correctness only: the rows keep their earlier timing note (about 0.4 to 0.7 of KosmicKrisp's mesh time, not re-measured). `KK_MSL_CANON_MESH=1` is set again because the list has mesh rows.
- **ASTRO BOT: final list of our Metal rows in v1.4.4:** 530 graphics rows (g16 199, g17 115, g18 179, every Mac 37) and 79 compute rows (every Mac 72, g16 4, g17 1, g18 2); 96 rows re-keyed to the new shader-compiler version, 9 more rows added late (5 g16, 3 g18, one g16 compute alias). 64 more g17 rows (M5 class) were added after that: the g16 rows' texts, checked on an M5 (macOS 27.0, `autoval`) and faster in at least 2 of 3 timings (worst B/A under 0.95). macOS 27 is checked by the OS gate on g16 (M4 Pro) and g17 (M5 Pro); g18 is not gated there.
- **ASTRO BOT: warm list grown from a late play-test (v1.4.4).** Three more shaders, three permutations and three pipelines from a level first entered in a late play session join the shipped warm list (1,602 to 1,605 permutations, 2,569 to 2,572 pipelines; 249 compute shaders unchanged), so that level starts without a live compile.
- **ASTRO BOT: warm list grown again from the v1.4.4 retest session.** 14 more shaders (11 vertex, 3 pixel), 15 permutations and 54 pipelines from a longer play session join the shipped warm list (1,225 to 1,239 shaders, 1,605 to 1,620 permutations, 2,572 to 2,626 pipelines; 249 compute shaders unchanged), so those places start with fewer live compiles.
- **Stale custom Metal shaders are regenerated before launch.** `nps5 run` checks that the Metal rows of the cache match the build and regenerates them before the game starts; if that fails it prints a loud warning and records it in `run.json` (`metal_launch`). The shader-rebuild step also hints when the KosmicKrisp store should be kept. Unit-tested.
- **ASTRO BOT mesh-shader rows now work from your own `nps5 cache prepare`.** The prepare did not ask KosmicKrisp to log its mesh pipelines, so `nps5 cache metal` could not find their texts and the 9 mesh rows (M4 Pro / M5 / M6 class) never turned on for players. The prepare now logs them whenever the title's list has mesh rows (the extra setting only names and keys the mesh pipelines; nothing is replaced during that pass). A normal start also sets it when the list has mesh rows and your cache has our Metal shaders.
- **Long `nps5 run --until` runs on Kyty no longer end in a false "stall".** The frame pictures the watcher uses as proof of progress were limited to the first ~75 seconds, so a healthy game was stopped at about 2 minutes. They are now spread over the whole `--secs` window.
- **`nps5 run` keeps a copy of the override index (`index*.tsv`, `skipped*.tsv`) in the run folder**, so a later prepare cannot change what an earlier run's hit log means (tooling only).
- **ASTRO BOT, M4 Pro class (g16), macOS 27: graphics rows re-checked on the GPU.** Two rows whose output differs from KosmicKrisp by one 16-bit float step in one word are now labelled `outprec:1` (the same class as the 56 rows relabelled in v1.4.0); one row (3 words, up to 8 steps, checked on a non-1:1 re-draw) is no longer used on g16 and keeps its g17 and g18 rows. Graphics list at that point: 362 rows (see the final counts below).
- **ASTRO BOT scenery (`reduced` / `minimal`, "Apes on the Loose"): 12 more collision objects stay.** The grass-bump models have collision shapes and were removed with the grass tufts, which could take away ground Astro stands on. A new optional `keep=` word on a scenery row (hashes of model-name prefixes, no names) excludes them: 1,058 of the 1,070 objects are still removed, 12 stay (checked against the level file of this game version). Profile only; no retranslate, no shader-cache re-prepare. Unit-tested (parser, keep, real-file count, no preset drops a collision-family key).
- **ASTRO BOT `scenery minimal` ("Apes on the Loose"): no longer removes the moss patches.** They carry collision bodies, so removing them could take away ground Astro stands on. `minimal` is now the same as `reduced` (flowers and grass tufts). Profile only (`games/PPSA21564/game.tsv`); no retranslate, no shader-cache re-prepare. Unit-tested (`test_scenery`).
- **Fixes to v1.4.3 switches:** `NPS5_LEVELFIX=0` (flag, `--env` or profile) now reaches the game runtime (it was dropped from the launch plan, so only the shell environment worked); the scenery overlay merge follows symlinked sub-folders of your own overlay; README and switch-table wording corrected.
- **ASTRO BOT performance mode (opt-in, off by default):** `nps5 run --scenery balanced|performance|custom:flowers+grass...` thins flowers, grass,
  small moss and other decoration in "Apes on the Loose" and Sky Garden (several level files per level, streaming-group lists kept consistent,
  `balanced` = half of the flowers and grass, `performance` = all four categories). `--scenery-keys on` adds the number-row hotkeys 5 (preset) / 6 (flowers) / 7 (grass) / 8 (moss) / 9 (other) with an on-screen toast (digits, not F keys, because macOS intercepts the F keys; 1-3 stay the keyboard-pad setting keys), and **4 opens a help panel**: the level you are in, the current preset, and for each category whether it exists in this level, on or off, whether it applies at once or when you enter the level again, and its key; it hides itself after 15 seconds or on 4 again (Kyty only,
  default off, nothing is consumed without it). Without `--scenery` (or with `full`) the launch is byte-identical to v1.4.3; `reduced` / `minimal` keep their rows
  (including the collision `keep=` list above). The effect on frame time is not measured yet. Unit-tested (`test_scenery`, `test_scenery_live`, Kyty `scene_skip_tests`).
- **Two ASTRO BOT compute rows (83d00d01, f55326d9) are now judged `ulp:4` instead of `exact`** (a 9-tap sum where KosmicKrisp uses relaxed multiply-add and our text explicit fma: at most 1 ulp on realistic inputs, `ulp:4` matches on every tested input range). Same texts; only the recorded rule changed.
- Kyty v1.4.4 = v1.4.3 + the vregion emitter mode + the scenery hotkey / instant draw-skip code of the performance mode (config-gated).

## v1.4.3

**Update:** `nativeps5-recomp`, `nativeps5-kyty` and this repository move to `v1.4.3`; `nativeps5-anyps5` stays at `v1.4.0` (see [components.lock](components.lock)). Pull, check out the tags, rebuild (`scripts/build.sh recomp`, Kyty) and translate again (`nps5 build`). ASTRO BOT's translation changes (5 host shims, 3 world-map entry points): rebuild it with `nps5 build`. The SAROS translation is unchanged.

- **SAROS (`PPSA07631`): a bigger warm shader list.** 1,392 shaders, 1,550 permutations and 410 pipelines (was 650 / 707 / 222). Hashes only; the code comes from your own copy of the game. Measured on an M5 Pro, player path (`nps5 run PPSA07631 --play`) from an empty shader cache and with the old Metal caches deleted: the first start built the list behind the loading card in 206 s (1,550 of 1,550 shaders, 392 pipelines, 0 failed) and then compiled 0 shaders live (peak 16.5 GB, memory guard 17.4 GB, not raised); the second start waited 64 s and compiled 0 shaders live (peak 15.0 GB). `nps5 cache prepare` does the same work ahead of time (276 to 664 s depending on how busy the Mac is). Frame rates were not compared with v1.4.2.
- **ASTRO BOT: bigger warm shader list** (2,567 pipelines, 1,602 permutations, 1,222 shaders; was 2,549 / 1,597 / 1,217): the union of the earlier list and the sessions since, checked against the game: no shader code in the list.
- **ASTRO BOT: `KYTY_NATIVE_INDIRECT_MESH=1` is a profile word (Kyty).** The per-frame indirect mesh draw is converted on the GPU instead of the command processor waiting for its argument record. Measured (Apes on the Loose, A/B): p50 34.4 / 34.3 ms to 32.9 ms, CP commit 31 to 17 ms; Sky Garden neutral; the verify gate found 0 mismatches. The conversion's helper pipeline is built at start. Off: `--env KYTY_NATIVE_INDIRECT_MESH=` (an empty value; never `0`, which changes the shader fingerprint and starts a cold cache).
- **ASTRO BOT: the world-map code is translated with the game, not while you play.** Three functions the world map reaches were translated live the first time the map opened: a stall of seconds, and a fatal error if the build folder had been moved or deleted. They are now entry points of the ASTRO profile (`profiles/seeds/PPSA21564.seeds`, only for that build of the game). Measured on an M5 (2 runs, build folder without its manifest): the world map opened at 22.5-22.8 s with 0 run-time translations, no fatal error and no stall record. If the build folder is missing, the message now says so ("rebuild with nps5 build").
- **ASTRO BOT: Apes on the Loose 6th-catch soft-lock fix, applied to your own copy only.** One level-file value (`EnterDelay` 0.6 to 8.0) is changed in a copy of the level file that is mounted over the game folder; your game folder is never written. The copy lives in a cache folder next to the program cache (not in your save folder). `NPS5_LEVELFIX=0` turns it off; a game version whose level file differs gets no fix and one warning.
- **`nps5 run --scenery full|reduced|minimal` (ASTRO BOT, off by default):** opt-in thinning of level objects in the Apes level through the same overlay. Effect not measured.
- **UE5 titles: a program the recompiler refuses no longer ends every later start (Kyty, opt-in).** With `KYTY_REFUSED_PROGRAMS=1` (nps5 sets it for Unreal Engine 5 titles only, SAROS today) a program whose translation ends a start is written to `<program cache>.refused`, and the next start and `nps5 cache prepare` skip it, count it and log the first eight by hash. The first start still ends. Off by default for every other title.
- **Harvest tooling:** `scripts/harvest_ue5.sh --probe` translates every program of a list that is in one of the cache dirs' program caches in its own process before the list is made and drops the ones the recompiler refuses (programs found in no program cache are kept and named in `unprobed.txt`) (and ray-tracing programs when the profile turns ray tracing off); an option with a missing value now exits 2. `nps5 check` refuses a proof record that reports uncovered runtime shaders.
- **Diagnostics stay off:** the flight recorder (`KYTY_FLIGHTREC=1`), the Apes object tracer (`NPS5_APEDIAG=1`) and the frame-rate hotkey (`NPS5_FRAMERATE_HOTKEY=1`) are opt-in; no profile turns them on.
- **Known:** starting `SAROS.app` directly skips the warm list; start SAROS with `nps5 run PPSA07631 --play`.

No game content is included.

## v1.4.2

Measured on an M5 Pro (24 GB, macOS 27), player path: `nps5 build` of both titles from the dump with the v1.4.2 tools, then `nps5 run` with no cache or library overrides; every run checked that the loaded `kyty_gpu` and `libnps5_gpu` were the planned libraries.
**Update:** `nativeps5-recomp` and `nativeps5-kyty` move to `v1.4.2`; `nativeps5-anyps5` stays at `v1.4.0` (see [components.lock](components.lock)). Pull, check out the tags, rebuild recomp, Kyty **and KosmicKrisp** (`scripts/build.sh recomp`, `scripts/build.sh kyty`, `scripts/build.sh kosmickrisp`; patch 0043 is new, 43 patches) and run `nps5 build` again (ASTRO BOT needs it for the new render-scale hold; SAROS needs it for the warm shader list). The Kyty codegen version is the same as in v1.4.0 (`0c7bef30035cb680`).

- **The first-start crash at the end of the loading card is fixed (KosmicKrisp 0043 + Kyty).** Metal crashed when the first MetalFX scaler started compiling while KosmicKrisp wrote its shader archive. MetalFX now compiles on a second compiler that has no archive serializer (`KK_FX_PLAIN_COMPILER`, default on), and the launch stays held until the replay-completion save is written (`KYTY_UPGRADE_FLUSH_HELD`, default on). Check from a copy of a v1.3.1-era cache: three starts (1242, 721 and 502 pipelines compiled, 175 s each) ended "prepared"; the archive write finished before the first MetalFX scaler was created (log line 340 against 342), no crash, 0 MTLLibrary errors; the next start compiled 0. One cache, one machine.
- **SAROS (`PPSA07631`) now has a warm shader list (Kyty + recomp).** The list holds 650 shaders and 222 pipelines. It is made for Unreal Engine 5 titles: the shader code comes from your own copy of the game through the game's own decoder, so the list file holds hashes only and no game content. `nps5 cache prepare` compiles it before the first play. Check on an M5 Pro (24 GB, macOS 27): prepare took 459 s; two warm starts afterwards compiled 0 shaders live; the last check reached the verdict DONE_FIXED with a peak footprint of 14.2 GB. A user played SAROS for 779 s on a v1.4.2 build with 0 live shader compiles and no crash. Frame rates were not measured. The earlier "known issue: no warm shader list for SAROS" no longer applies.
- **Exit no longer aborts with `mutex lock failed`**: five statics that the exit path could destroy while threads still used them are now never destroyed.
- **Shader caches survive updates (ASTRO BOT):** the cache folder is named by title, GPU and hardware class instead of by the build (`NPS5_CACHE_STABLE_DIR=1`, profile row); the first start after an update adopts the newest older folder with an APFS clone (the old folder stays). Check: a cache from a v1.3.1-era folder was adopted (its file list unchanged afterwards); after it was prepared, a start with only the build label changed compiled 0 pipelines. Moving from v1.3.1 still needs one full prepare (about 2,300 to 2,700 pipelines, two to three starts); moving between v1.4.x builds with the same codegen does not.
- **ASTRO BOT: `KYTY_RSCALE_HOLD_ON_LOAD=1` now takes effect** (it was in the v1.4.0 profile, but the translated program had no hold): no automatic 720p to 540p switch for 60 s after a level change, nor while the frame average is over 100 ms. The runtime logs `[rscale] hold on load`. Its effect on the "Apes on the Loose" exit 86 is not measured; that caveat stays.
- **`nps5 build` asks "Compress the game files? [Y/n]"** before it translates a title whose dump has big unpacked files: a dry-run estimate (size, saving, files that become `.nps5seg` segments, rough time, free disk needed), then `scripts/gamepack.py pack` on yes. Lossless and reversible; originals stay until each packed copy is verified. The answer makes the shader-cache question after `nps5 cache prepare` default the same way. No terminal: no question, nothing packed; `NPS5_GAME_COMPRESS=1/0` answers it; never while a game runs; a dump on `/Volumes`, a read-only or non-APFS folder is left alone with the reason. Needs the recomp commit that adds it (`pkg/pack/gamezip.go`).
- **First start after an older cache:** moving from v1.3.x (or any cache written before the v1.4.0 codegen change) rebuilds the Metal shader libraries once, besides the pipelines: 1,163 libraries, 318 s of CPU time and no library hits in the first start of the v1.3.1-era check on an M5 Pro (a loaded Mac takes longer). A v1.4.1 cache started with the v1.4.2 libraries rebuilt nothing: 2,128 libraries, 0 slow, 2,751 pipelines from the archive, 0 compiled.
- **Player-path check of both titles (v1.4.2 tools, no prebuilt programs):** `nps5 build` from the compressed dumps took 369 s (ASTRO BOT) and 427 s (SAROS: 2,411 imports, 146 linked PRX, 53 unresolved). Runs with a virtual pad, 150 s each: ASTRO BOT warm cache, 0 unimplemented-function calls, motion works (0 unrouted), 0 pipelines compiled, peak footprint 10,393 MiB; SAROS (from a copy of a played save) 3 runs, 0 unimplemented-function calls, motion works, 0 live shader compiles at the peak, peak footprint 12,868 / 13,977 / 13,704 MiB. Frame rates were not measured.
- **Game files stay compressed in the checks:** the dumps used for the v1.4.2 checks were already APFS-compressed (ASTRO BOT 159.5 GB logical, 49.4 GB on disk; SAROS 167.0 GB logical, 92.9 GB on disk with the large `.ucas` files as `.nps5seg`), and both titles built and ran from them. The time to compress a fresh dump was not measured.
- **Known issue (not new in v1.4.2): do not move or rename the folders after `nps5 build`.** The translated program stores the absolute paths of its lazy translator (`nps5` in the recomp checkout, the lifter manifest, the address map and the tier-1 cache under the build folder). If they moved, the first lazy-translation miss ends the game with `Unresolved indirect jump` / `translator_spawn_failed`. Rebuild with `nps5 build` after moving a checkout. A program built on one Mac and copied to another path hit this. The same code is in v1.4.1 (`nps5_tier1.c` is unchanged); not fixed in v1.4.2.

## v1.4.1 (hotfix)

Everything in v1.4.0, plus the fix that lets players build SAROS. **Update:** `nativeps5-recomp` moves to `v1.4.1` (see [components.lock](components.lock));
`nativeps5-kyty` and `nativeps5-anyps5` stay at `v1.4.0`. Pull, check out the recomp tag, rebuild it (`scripts/build.sh recomp`) and translate SAROS again
(`nps5 build`). ASTRO BOT's translation is unchanged by this release (same functions, imports and program size), so it needs no new translation.

- **SAROS (`PPSA07631`): `nps5 build` now gives a working program (recomp).** v1.4.0 (and v1.3.x) could not:
  - the translator refused the title's MMX and absolute-address instructions;
  - the packed-code discovery the title needs (its functions are packed without alignment) was only a developer environment switch;
  - from a folder of links to the dump, which the game note recommended, none of the game's own modules were linked: the log said `0 linked PRX`, and the run
    stayed black with `Called unimplemented function '_Iswctype'` warnings at a 3.3 GB footprint.

  The v1.4.0 SAROS checks had run a program translated during development, not one made by `nps5 build`.
  Now the SAROS profile translates with `-packed-layout -allow-unsupported`, and the translator follows folders of links and leaves a dump tool's `fakelib/` folder out by
  itself (linked, its `libSceAmpr` would replace the system library). Measured on an M5 Pro (`nps5 build`, then `nps5 run` with the v1.4.0 libraries, 150 s runs):
  - the build from the dump and the build from a folder of links match: 2,411 imports, 146 linked modules, 53 unresolved, 681,043 functions, the same function map;
    the development program also has 146 linked modules and 53 unresolved;
  - three runs ended `DONE_FIXED` with 0 unimplemented-function calls and 0 unsupported-instruction hits; the last frame dump of the longest run shows the title's animated background;
  - motion worked on a virtual pad, with 0 live shader compiles at the peak on a warm cache and a peak footprint of 13.0 to 13.8 GiB (13,292 to 14,114 MiB; 3.3 GiB with the v1.4.0 build).

  A user played SAROS in-level on a v1.4.1 build (M5 Pro, DualSense): it plays well. No frame rate is claimed.
- **Known issue: no warm shader list for SAROS yet.** SAROS has no prebuilt warm shader list yet, so shaders compile while you play: expect a stutter roughly every 2 seconds in new areas. ASTRO BOT's list compiles at the start behind the progress card; SAROS's does not exist yet (its shaders cannot use ASTRO's list format). Shaders compiled during play are kept in your per-player cache, so areas you have already played stutter less on the next start. A warm list compiled at the start for SAROS is the next fix.
- **SAROS: the console-variable list recipe works from the public tools.** `uecvar xref` + `uecvar dumplist` on the eboot gives 5,095 entries. It is identical to the
  list the development checks used.

## v1.4.0 (2026-11-25)

Every number below was measured on a release-candidate build (M5 Pro, ASTRO BOT, the profile settings `nps5 run` composes); numbers marked PENDING are not claims.

**Update:** all of `nativeps5-kyty`, `nativeps5-recomp` and `nativeps5-anyps5` move to `v1.4.0` (see [components.lock](components.lock)). Pull, check out the tags,
rebuild (`scripts/build.sh`) and **rebuild KosmicKrisp** (`scripts/build.sh kosmickrisp`: patches 0041 (`nps5_kk_archive_flush`) and 0042 (barrier memory modes, fixes 47 pipelines that failed to build on some toolchains) are new; 42 patches), then
start the title. The first start on a v1.3.x cache prepares it once behind the loading card (see below); later starts are warm.

- **Astro Bot: an upgraded shader cache is prepared once, then stays warm.** A cache left by v1.3.x holds entries for the old shader code
  that only take room (the old replay limit stopped the pipeline replay after 85 builds and left 4,772 pipelines to compile in play). v1.4 stamps
  the driver cache with the shader-code version. The first start on an older cache sets it aside, shows the loading card, and rebuilds it from the
  pipeline list until it is "prepared". Measured on a clone of a v1.3.x play cache (cold OS Metal cache): three runs, each cut at 175 s, reached
  "prepared" (0 failed, 0 beyond the cache limit), the set-aside copy was removed, and the next start was warm: 0 pipelines compiled in play and 2,207 libraries
  loaded in 0.4 s. The driver cache cap is 1,024 MB with a replay limit of 896 MB. `KYTY_CACHE_UPGRADE=0` turns the upgrade off. A cache is
  re-prepared only when the shader code or a switch that changes it changes (render scale, MetalFX, frame cap, window and QoS settings do not).
- **Astro Bot: pipeline list replaced** by a list of 1,217 shaders, 1,597 permutations and 2,549 pipelines (the 4,892 entries of the
  v1.3.1 list were pairs that differ only in state the device decides; 2,446 were unique). Keys and hashes only; its no-game-code record is
  `games/PPSA21564/pipelines.kyplst.verified`. On the release candidate (box 3, M5 Pro, `nps5 run` on a prepared cache) the start replays the pipeline journal in 0.9 s (2,450 built, 0 failed) and plays with 0 live shader compiles (2,739 pipeline-archive hits, 0 compiled).
- **Astro Bot: 25 more Metal rows for skinned-character and foliage shaders** (`g16` 12, `g17` 7, `g18` 6; graphics list 455 to 480 rows). Each is exact against KosmicKrisp on every pipeline of its key and was timed faster on that GPU class in every run (B/A 0.75-0.99 on the class; the numbers are in the list). They take effect after `nps5 cache prepare` regenerates the Metal rows from your own program cache. PENDING: in-game frame time on the shipped composition (the rows are per shader pair, not an end-to-end claim).
- **Astro Bot: 110 Metal rows removed again** (graphics list 480 to 370 rows). A check of every row against the real-input level captures (not only Sky Garden) found output differences beyond the row's rule on 109 of them (76 on a real captured snapshot, 33 on sampled inputs only) and one row (`g18`) that is no faster than KosmicKrisp. Those shaders keep KosmicKrisp's own code, as before the rows existed. The 25 rows of the line above are 21 now. Hashes: `tests/data/valfix_dropped.tsv`.
- **Astro Bot: 37 more Metal rows removed by the ship gate** (graphics list 370 to 333 rows: `g16` 130, `g17` 46, `g18` 125, shared 32). The ship gate (`shipgate.py`) judges every row by its shader text against all recorded level-profile verdicts, and rows with a registered rule by that rule: 32 texts had a failing verdict on a real level input (29 with rule `exact`, 3 where the rule had been applied and still failed). 70 rows with a rule (outprec / edgeword) stay: their only failing records are exact-engine ones that never applied the rule; they are listed for a re-judge in `tests/data/shipgate_rule_unjudged.tsv`. Dropped hashes: `tests/data/valfix_dropped.tsv` (tier SHIPGATE).
- **Astro Bot: `NPS5_QOS_GPU=rt` is on by default** (the GPU-feeding threads at real-time priority). Sky Garden on an M5 Pro, release candidate, warm cache:
  mean frame time 36.9-37.2 ms at about 100 % game speed with the shipped settings. A/B/A of the switch alone: 36.5 / 39.0 / 37.9 ms (with / `NPS5_QOS_GPU=off` / with;
  -4.6 % against off on the mean of the two). Off with `--env NPS5_QOS_GPU=off`. PENDING: rerun on the final release libraries.
- Upstream fixes taken (neutral in the Astro A/B): memory log no longer prints clamped buffer ranges (KytyPS5 #2540), `V_CMPX_NGE_F16` is decoded (#2532).
  The IPO/PGO build switches exist and are off by default.

- **Motion (gyro, tilt, shake) works while the game window has no keyboard focus (Kyty; DualSense and Switch Pro).** SDL drops every pad event, the sensor samples
  included, while the process owns a window that is not the key window, and a game started from a terminal or script opens its window without focus until it is
  clicked. Kyty now sets `SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS` (`KYTY_PAD_BACKGROUND_INPUT=0` restores SDL's default). Reproduced without the game on a DualSense:
  with a window and no focus 0 sensor events, with the hint about 250 events/s (USB; about 65/s over Bluetooth). Also: neutral motion is never published as live data and
  stalled sensors are re-armed with a back-off, the window loop handles every queued SDL event per step, and a pad that has motion sensors while the host library lacks the
  motion export now logs one loud ERROR naming `DYLD_LIBRARY_PATH` (before it was silent). The new end-to-end test drives an SDL virtual DualSense and Switch Pro through to the game's pose.
  `nps5 run` refuses a missing host-library folder, and after launch checks that the loaded `libnps5_gpu` and `kyty_gpu` are the planned ones (verdict `LOADED_MISMATCH` when not;
  `NPS5_LOADED_CHECK=0` skips the check).
- **Shader cache: saved when you close the window, and the shipped list covers every recorded session.** Closing the window now flushes KosmicKrisp's pipeline archive
  (it was lost on that exit: a 120 s test run after 2,734 compiles wrote 0 archive segments and the next start compiled 2,717 again). The flush time is logged ("Close: KosmicKrisp archive flush ... in N ms");
  PENDING: the effect on the next start's compile count on the final library. The list tool reads `programs.bin` as a source (compute programs that no journal held), and the
  `harvestall` tool builds one union list from all sessions with a coverage and override gate. The ASTRO list above is that union.
- **Exit and window fixes (Kyty).** The window title is always valid UTF-8 (an invalid byte made the title call throw on the main thread: crash). A mutex that saver threads
  outlived at exit is never destroyed (the process could hang after a window close or SIGTERM instead of exiting).
- **Astro Bot: entering "Apes on the Loose" no longer ends in a Kyty assert.** The indirect-draw argument base is kept across command buffers (a reset dropped it, then the level's first indirect draw hit
  the assert and the run ended with exit code 65; seen on an rc13 run). It skips an indirect draw without a base instead of exiting.
- **Astro Bot: footprint governor** (`KYTY_FOOTPRINT_GOVERNOR=1`, set by the ASTRO profile, default off elsewhere): above 86 % of the memory self-limit the GC planning budget is scaled to 0.6 and the native image pool is flushed once, so stale resources
  go before the exit-86 guard (a 24 GB M4 Pro run entered "Apes on the Loose" after a long world-map idle and hit the guard at 19,067 MiB). The limit itself is never raised. On the rc17 run of that level (same 24 GB Mac, 1,194 s, closed by the player) the governor
  activated once and released 7 s later, the peak footprint was 18,663 MiB and there was no exit 86 (one run; not a guarantee). The profile row `KYTY_RSCALE_HOLD_ON_LOAD=1` (no automatic 720p to 540p switch while a level streams) is inert in v1.4.0: it needs the next
  `nativeps5-recomp` and a re-translation of the title.
- **KosmicKrisp patch 0042** (counted above) also has a unit test (`kosmickrisp/tests/memflags`: every variable-kind bit maps to a valid flag); with it a gate prepare built 0 failed pipelines and logged 0 library errors.

- **Astro Bot: Metal shader rows follow your play.** After a session `nps5 run` regenerates our Metal kernels/pairs when `programs.bin` has grown (`NPS5_METAL_REFRESH=0` turns it off).
  A fresh prepare installs 30 of 70 kernels and 67 of 218 pairs on an M5 Pro (the list does not contain the other kernels' programs); they join as you play levels.

- First start after updating: the shader cache is rebuilt behind the loading card (several minutes, once). The OS Metal cache id is now per title and GPU/OS build, so later updates keep the compiled work of unchanged shaders.

**Known issues (v1.4):**
- ASTRO BOT: entering "Apes on the Loose" right after other levels can end the game with exit code 86 (the memory self-limit) on 24 GB Macs. The footprint governor (above) lowers the footprint in the one run measured, but is not proven to prevent it; if it happens restart and enter the level from the world map.
- The first start after installing or updating can crash once at the end of the loading card (an Apple Metal bug that is hit when MetalFX starts while the shader archive is being saved). Start the game again. Fixed in the next version.
- The first start after updating rebuilds the shader cache behind the loading card (several minutes on ASTRO BOT).
- ASTRO BOT: catching the ape very quickly at the end of "Apes on the Loose" can stop the level from finishing; let it run for a moment first.
- With `NPS5_QOS_GPU=rt` the guest fault cost per frame is higher (about 8-13 ms against about 2 ms in the Sky Garden A/B/A); the frame time is still lower.
- KosmicKrisp patch 0041: a failed archive write reports success, so with `KYTY_PREPARE_FLUSH_SYNC=1` the fallback wait is skipped; the switch stays off.
- Closing the window can hit the 5-second save timeout, leaving about 20 Metal archive pipelines unflushed (they compile again next time).
- The first start after an update is longer (the one-time cache preparation).
- `KYTY_SAROS_PROGRAM_CACHE=1`: per-launch cost not measured.
- SAROS (`PPSA07631`) cannot be built with v1.4.0: the shipped profile has empty translate settings so the translator stops on unsupported instructions, a required translate option is missing, and the translator does not follow symlinked folders, so the folder of links the SAROS note tells you to make leaves the libc and audio modules unlinked. This was also true in v1.3.x. All v1.4 SAROS checks used a hand-built binary. Fixed in v1.4.1 (see above). ASTRO BOT is not affected.
- `nps5 cache metal --reproduce`: the bundled fixtures no longer cover all committed Metal rows (v1.4 fixture 69 of 409); rows still install as you play.

- **SAROS (`PPSA07631`): cannot be built with v1.4.0 (fix in v1.4.1); the v1.4 checks below used a hand-built binary.** v1.3.x was not playable (about 1 fps with the hand shaders, no background without them); that text is replaced.
  What changed: the generic indirect-image path, the Nanite raw raster parameters and the shader-bundle compaction (Kyty), and a SAROS player profile in `games/PPSA07631/game.tsv`: MetalFX temporal in the game's FSR3 slot
  (720p scene to 4K), the 32-bit integer target fix (`KYTY_PS_UINT32_TARGETS=1`, the clay-coat look of the main character), Nanite compute culling and raster modes set by Unreal console variables (persistent threads culling, primitive and mesh
  shader raster off), ray tracing off, a bounded buffer-device-address reach, and the command-processor, readback and fault switches the bring-up runs needed. `nps5 run PPSA07631` now starts (the preset's `KYTY_EOP_TIMESTAMPS=gpu` is overridden to
  `cbtime`, as for ASTRO BOT) and refuses to run without the Unreal console-variable list `NPS5_UECVAR_LIST` made from your own eboot (without it the cvar fixes silently did not apply).
  Measured on the release candidate (rc17, box 3, M5 Pro, `nps5 run`, two sessions): both sessions ended with verdict DONE_FIXED, motion works (PASS), 0 live shader compiles at the peak in both, peak footprint 13.7 and 14.5 GB.
  Frame rate on a v1.4 library: PENDING (no number is claimed; the 2026-11-24 development runs are not v1.4 measurements). Limits: needs about 15 GB of memory (a 16 GB Mac cannot run it), no shipped pipeline list (the first session compiles shaders while you play,
  see the next entry), the two crashes and the decal shader in its note stay, audio, saves and trophies are not verified.
- **SAROS (`PPSA07631`): a player's second session starts from the saved caches** (`nps5 run` keeps a per-player cache directory with the pipeline and shader journals, the program cache and the KosmicKrisp archive). In a 150 s run on an M5 Pro the first 100 pipelines needed 4 unoptimized builds instead of 94 and 95 of them hit the driver cache; draws waited on shader builds 17 s instead of 126 s (2 consecutive runs; the second reached a smaller part of the game in the same time, so the 120 s ratio is not the cleaner number).
- **Cronos: The New Dawn (`PPSA24096`)** had the same refusal and gets the same override.
- **Switches removed from the docs:** `KYTY_SAROS_HS_DYNIDX`, `KYTY_SAROS_ASYNC_CS` and `KYTY_SAROS_ASYNC_CS_WAIT_MS` do not exist in v1.4.
  `KYTY_SAROS_PROGRAM_CACHE=1` (hand-shader and Nanite-raw programs kept in the program cache; default off, so those programs recompile on
  every launch) works again. `KYTY_HTILE_PREFIX_REBIND=1` gates an upstream depth-array change (default off until an ASTRO and SAROS
  regression has run).

## v1.3.1 (hotfix)

Everything in v1.3.0. An ASTRO BOT fix for the shader pre-build, a larger pipeline list and honest SAROS text. **Update:** `nativeps5-kyty` moves to the new tag
(`v1.3.1`; see [components.lock](components.lock)), `nativeps5-recomp` and `nativeps5-anyps5` stay at v1.3.0 and v1.1.2: pull, check out the Kyty tag, rebuild Kyty
(`scripts/build.sh kyty`), and run `nps5 cache prepare PPSA21564` once. No new translation of the title is needed.

- **Astro Bot: `nps5 cache prepare` builds the whole list again (Kyty).** On the v1.3.0 Kyty a prepare built only about 300 of the list's pipelines: the list stores each shader permutation with its resource
  specialization, and v1.3.0 changed that encoding (an extra field per image slot), so 560 of 1,382 permutations were skipped and 4,678 pipelines found
  no shader modules; the shaders then compiled during play. Kyty now reads the old layout, re-encodes it in the current one, and logs the skip reasons.
  The same prepare on a fresh cache now compiles 1,185 permutations (197 already present), skips none, and builds 4,844 of the 4,892 listed pipelines
  (14 already known, 34 whose shader module is not published, 0 failed).
- **SAROS (`PPSA07631`) is not playable on v1.3.x, and the v1.3.0 text that said it was is withdrawn.** With the hand shaders on it stalls at about 1 fps; with them off the
  background is missing. No switch combination on the v1.3.0 Kyty fixes both, so v1.3.1 changes no SAROS setting. Support is coming in v1.4. The SAROS note and the
  README Games table now say so (the "about 19 fps" figure came from development builds).
- **Astro Bot: pipeline list extended** with the play sessions since v1.3.0 and the all-levels warm-up recordings: 1,382 shader permutations (1,086 shaders) and 4,892 pipelines (v1.3.0 shipped 1,161 permutations /
  2,381 pipelines). Keys and hashes only, with its no-game-code record (`games/PPSA21564/pipelines.kyplst.verified`). `nps5 cache prepare PPSA21564` builds
  about 4,850 of them (plus 123 compute pipelines) before the first start, so far fewer shaders compile while you play. The first prepare is longer than before
  (it builds the whole list, not a few hundred pipelines); later prepares reuse what is built.

**Known issues** (added to the v1.3.0 list)
- SAROS (`PPSA07631`) is not playable on v1.3.x (stalls at about 1 fps with the hand shaders, missing background without them); support is coming in v1.4.
- A rare crash at startup inside the game's own static initialisation (`fn_64ed360`, a null-guard fault in its logging setup). It was also seen on
  builds before v1.3.0, so it is not a v1.3 regression; the trigger is unknown. Relaunch: it does not repeat on the next start.
- The Metal compiler-service crash on a fully cold shader cache (ASTRO BOT) is still possible: run `nps5 cache prepare PPSA21564` first, or relaunch.

## v1.3.0 (2026-11-24)

One line for every title. The development branches that ran SAROS (`PPSA07631`, Unreal Engine 5.5) are now part of the release line, so
Astro Bot, God of War Sons of Sparta and SAROS build from the same four repositories and the same KosmicKrisp. Everything in the v1.2.5
candidate below is included. **Update:** all three component repositories move to new tags (see [components.lock](components.lock)): pull,
check out the tags, rebuild everything (`scripts/build.sh recomp`, `kyty`, `anyps5`, `kosmickrisp`: patches 0031-0040 are new, 40 patches,
`EXPECTED_TREE` ae17f099). **The first start after the update rebuilds the shaders once** (Kyty's shader recompiler sources changed, so the
program cache and the pipeline cache of every title get a new key); run `nps5 cache prepare <id>` or expect one longer first launch.
- **SAROS (`PPSA07631`, experimental) boots and plays from the release line.** Kyty decodes the flat-pointer shader operands UE5.5 uses
  (scalar sources `0xEB`-`0xEE`), lowers 64-bit atomics, and carries the SAROS hand shaders for its bindless lighting passes
  (`KYTY_SAROS_HANDSHADERS`; the `HS_DYNIDX` canonical-group switch of that release was not carried into v1.4), the Nanite raster parameter path (`KYTY_SAROS_NANITE_RAW`), the
  shader-bundle compaction (`KYTY_BUNDLE_COMPACT`) and the command-processor switches found by the SAROS experiments. The recompiler has
  the packed-code discovery (`NPS5_SEED_AFTER_UD2`), `VFMADDSUB`/`VFMSUBADD`, and the SDK 11 shims the title imports. KosmicKrisp gains
  opt-in 64-bit image and buffer atomics (`NPS5_KK_IMAGE_INT64`, `NPS5_KK_BUFFER_INT64`), the switch tree (`NPS5_KK_SWITCH_TREE`) and the
  residency lock. Everything is off unless the `PPSA07631` profile (or the environment) sets it.
- **No behaviour change for other titles by default.** Every title-specific switch reads as off when unset; a build gate
  (`tests/one/run_one_tests.sh` in `nativeps5-kyty`) checks the switch defaults and that the library exports every graphics entry Astro
  Bot, SAROS and Sons of Sparta import. POSIX `pthread_exit` takes the full thread-exit path only with `NPS5_PTHREAD_EXIT_SCE=1` (set by
  the `PPSA07631` profile).
- **MetalFX for Unreal titles (opt-in, experimental).** `KYTY_METALFX_UE=log|fsr3` places MetalFX temporal in the engine's third-party
  upscaler slot; `KYTY_METALFX_PASS=<hash>:blit` uses MetalFX spatial at a full-screen upscale draw. Off by default.
- **Astro Bot: flower jitter fixed (physics).** The world step is clamped instead of split, and the per-object dt clamp covers plants, springs,
  ropes and soft bodies. On by default for `PPSA21564` (profile `env`: `NPS5_PHYS_SUBSTEP_WORLD_CLAMP=1`, `NPS5_PHYS_DTCLAMP_OBJ=all`); the code
  stays off for every other title. The clamp table (`profiles/funcrepl/PPSA21564-physsub.json` in `nativeps5-recomp`) wraps six verified
  physics functions (BigLeafPlant, SpringBone, ApRope, ApRopeB, ApSoftBody, ApSoftBodyBall) and a test keeps table and runtime slots in step;
  programs must be translated again (`nps5 build`) to get it.
- **gamepack: pack a title to save disk space.** `scripts/gamepack.py` packs a title's large files; packed titles are detected automatically
  by the runtime (`NPS5_VFS_SEGFILES=0` forces it off). See the README, "Save disk space: pack a title".
- **SAROS profile completed.** `profiles/PPSA07631.json` now sets `KYTY_SAROS_HANDSHADERS`, `KYTY_SAROS_NANITE_RAW` and `KYTY_BUNDLE_COMPACT` (the test
  runners used to pass them) and keeps the approved `r.LightFunctionQuality=1` look. New game notes: [SAROS](games/PPSA07631/README.md) (setup, settings,
  known issues) and [Cronos](games/PPSA24096/README.md) (bring-up status only: boots, warm cache, no profile, the pipeline-list tool cannot list
  Unreal shaders, footprint guard 18432 MiB). The README Games table lists both.
- **Mip-count clamp keeps the guest layout (Kyty, `KYTY_CLAMP_MIP_TO_EXTENT`, on by default).** A texture declaring more mip levels than its size
  allows is clamped on the host image and views only; the declared layout (slice stride of array and 3D textures) is kept. The first version moved
  the stride and is the likely cause of the SAROS fireball artefacts. Legal textures (all of ASTRO BOT's) are unchanged.
- **Three upstream KytyPS5 fixes, credited to Jetsku** (authorship kept): D16 depth copy, MSAA resolve extent, R8/R16 CMASK clear; with unit tests.
- **New reference page [large games](docs/reference/large-games.md):** the packed-file layer (`<file>.nps5seg/`, automatic), `nps5 data compress`,
  cache compression, the memory guard and which trims are unsafe for which title. `docs/env_switches.tsv` regenerated for this line.
- **Shader library cache repair no longer fails silently on large caches (AnyPS5 `tools/kk-metallib/build_metallib.sh`).** With more than about 8000 collected
  shader texts the file glob overflowed the argument limit (exit 126, nothing built); it now uses `find | xargs -0`. `nps5 cache prepare` uses its own
  `scripts/kk-libcache-build.sh` and was not affected.
- **Builds target macOS 26.0.** `scripts/build.sh` and `kosmickrisp/build-kosmickrisp.sh` set `MACOSX_DEPLOYMENT_TARGET=26.0` unless you set it, and
  fail when a built binary needs a newer macOS (`scripts/check-minos.sh`). A KosmicKrisp built on macOS 27 without it dropped an
  `@available(macOS 27)` guard and crashed on macOS 26 (`-[MTLTextureViewDescriptor setMinLOD:]`).
- **Optional shader-cache compression.** `NPS5_CACHE_COMPRESS=1` makes `nps5 cache prepare` APFS-compress the finished cache (about 2.5x smaller; off by default).
- **AnyPS5: upstream fixes** (13 shader-recompiler fixes for the legacy AnyPS5 GPU path, and the macOS libc arena hint placement, which
  every title uses). The AnyPS5-path pipeline journal is rebuilt once.
- Diagnostics (all off by default): compute and draw probes, bind logs, raw target and BC dumps, the guest-write journal, the input
  profile capture, `NPS5_CRASH_REGDUMP`, `NPS5_TRACE_JOIN`, `NPS5_VFS_RANGELOG`, `NPS5_VFS_HOLE_CHECK`.

**Known issues**
- A fully cold shader cache can crash inside Apple's Metal compiler service while thousands of pipelines build at once (ASTRO BOT, seen at
  about 30 s and 140 s on a fresh cache). Relaunch the title; it was not seen with a warm cache.
- SAROS is experimental and slow (about 19 fps), and stutters while a cold shader cache fills.
- Cronos: The New Dawn (`PPSA24096`) is in bring-up and not supported.
- No online features, no trophies.

## v1.2.5 (not released; part of v1.3.0)

Everything in v1.2.4. Small, switched-off-by-default additions for Unreal Engine 5 titles (SAROS, `PPSA07631`, still experimental), one
Astro Bot crash fix and one display-buffer fix. **Update:** `nativeps5-recomp`, `nativeps5-kyty` and `nativeps5-anyps5` move to the new tags (see
[components.lock](components.lock)): pull, check out the tags in `../ps5recomp`, `../kyty` and `../anyps5`, rebuild (`scripts/build.sh recomp`,
`kyty`, `anyps5`). Astro Bot needs no new `nps5 cache prepare`: no shader translation changed.

- **Astro Bot: no more crash in the space flight (AnyPS5).** A draw whose index count is larger than its `MAX_SIZE` field was refused as an
  invalid packet and the whole submission was dropped; Astro Bot 01.007 then exited (code 134, about 1 run in 8, around the 10-minute mark of
  the space flight). The real hardware simply draws `MAX_SIZE` indices; the driver now does the same (unit test added).
- **Display buffers with any clear colour (Kyty, from upstream KytyPS5 `7d0c350e`).** A compressed (DCC) display buffer is no longer rejected
  because its register clear colour is not zero.
- **SAROS integer render targets (opt-in).** `KYTY_PS_UINT32_TARGETS=1` now also covers signed-integer (SINT) colour targets; still off by default.
- **SAROS command-processor waits (opt-in).** `KYTY_PREDICATION_NO_DRAIN=2` skips waiting for the GPU before a predicated draw when nothing can
  still write the predicate; `KYTY_DCC_KNOWN_FILL_ALIASED=1` lets a recorded DCC fill of an aliased image keep the image's contents (`=verify`
  checks it). New wait counters (`gpuwait.unmap`, `gpuwait.predication`, `gpuwait.gds`) split the old `gpuwait.misc` line of the CP report.
  Both switches are off unless set; the `PPSA07631` profile sets them.
- **Video playback on VideoToolbox (opt-in, `NPS5_AVPLAYER_VT=1|2`).** The `AvPlayer` module can decode H.264 movies on the Apple video decoder
  (`2` maps the frame without a copy), with a software fallback after three decode errors in a row or when a software frame appears. Off by
  default; the `PPSA07631` profile sets `2`. No other title uses it.
- **Faster guest-write fault test (opt-in, `NPS5_SHADOW_FAULT_FAST=1`).** Checks the faulting instruction before scanning the 8192-slot shadow
  registry. Off by default.
- **`PPSA07631` profile** (the only profile touched): the runtime environment found by the SAROS experiments (`KYTY_FAULT_AHEAD_*`, GDS end-of-pipe
  deferral, eager readback pages, the switches above, and Unreal console variables set through `NPS5_UECVAR_SET`: Nanite persistent-thread
  culling and ray tracing off, Nanite raster on the vertex path). `nps5 uecvar` now lists float console variables as float (they were shown as
  integers).
- SAROS itself is still not playable from the release line: its shader decoding, hand shaders (`HS_DYNIDX`) and boot support live on development
  branches; the `PPSA07631` profile and the switches above only take effect together with them.
- Not in this release: the SAROS hand-shader work (`HS_DYNIDX`), the `FAULT_HOST_READBACK` port (already in v1.2.3.1), the KosmicKrisp switch tree,
  the larger AnyPS5 recompiler bundle (it invalidates the pipeline journal).

## v1.2.4 (2026-11-24)

Everything in v1.2.3.1. More Metal shader rows for Astro Bot (the skinned-vertex "bone" shaders and two foliage pairs) and a first
bring-up of a second kind of title: God of War Sons of Sparta (`PPSA28997`, a Unity IL2CPP player). **Update:** `nativeps5-recomp` and
`nativeps5-kyty` move to `v1.2.4` (anyps5 stays at `v1.1.1`): pull, check out `v1.2.4` in `../ps5recomp` and `../kyty`, rebuild the recompiler
(`scripts/build.sh recomp`) and Kyty (`scripts/build.sh kyty`), then run `nps5 cache prepare PPSA21564` once (new Metal rows). Astro Bot
needs no new translation: the recompiler changes are switched on only by the Unity profile, and Astro Bot's output is unchanged without it.

- **More Metal rows (Astro Bot, `PPSA21564`).** The graphics list grows from 395 to 455 rows (64 added, 4 replaced by faster ones), every
  row regenerated text-exact by `kyty_msl_dump` of the v1.2.4 Kyty (`nps5 cache metal --reproduce`: 528 of 528 over both lists: shared `*`
  36 graphics pairs + 69 kernels, M4 family `g16` 176 graphics + 2 kernels, M5 family `g17` 44, M6 family `g18` 199 + 2 kernels). New by group:
  17 skinned-vertex ("bone") rows for `g17` (5) and `g18` (12) with the emitter modes `fix6+vsperf` (+`lsel`); 4 `g18` rows replaced by the
  faster `fix6+vsperf` mode (B/A 0.93 -> 0.86-0.88); 19 `g16` bone rows within the approved edge-word rule (at most 32 differing words
  per large render target; vertex outputs within 1e-3); 8 + 14 `g16` exact bone rows; 2 `g16` foliage forward rows (`fix6+lsel`). A row is
  listed only where the text was verified and timed faster at least twice (cloud M6 for `g18`, M5 Pro for `g17`, laptop M4 Pro for `g16`);
  the per-shader B/A (microbenchmark) of the new rows is 0.66-0.99, median about 0.9 (one edge-word row has no recorded B/A, 0.000; its two M4 runs measured its vertex stage 167 -> 92 us). These are per-shader timings, not a frame-rate promise.
- **God of War Sons of Sparta (`PPSA28997`, experimental).** With `nativeps5-recomp` v1.2.4 and Kyty v1.2.4 the title boots, plays the intro
  (press Cross to skip it), reaches the title menu, a new game and the first level (the Cyclops fight); 5-minute scripted runs on an M5 Pro were
  clean at about 90 fps uncapped; the release smoke run of v1.2.4 itself (170 s, M5 Pro) reached the Cyclops level with no faults at
  about 115 fps average (p50 8.0 ms, p99 14.6 ms). Everything the Unity player needed is behind the new engine profile `profiles/engines/unity-ps5.json`
  (`"base": "unity-ps5"` in `profiles/PPSA28997.json`), so other titles are unaffected: reservation-aware `VirtualQuery`, a PRX entry
  that gets `(argc, argv, NULL)`, `_umtx_op` WAIT/WAKE, real thread stack bounds for the garbage collector, the PS5 `AvPlayer` stream-info,
  seek and looping-back warning, offline `sce::Np::CppWebApi`/save-data/audio-context answers, a socket-option map for FMOD, and a
  fault-livelock verdict for Unity's graphics worker, and the `sceKernelGetOperationMode` and `_sceLibcInternalThreadAtexit` shims
  (found by the release smoke run: without them the title stops at boot). Kyty gains 37 graphics NIDs in its route table (indexes 101-137; 0-100 are
  unchanged). Known: without a button press the Mega Cat Studios logo holds (Cross skips it); the first seconds of a start show
  1-1.5 s load hitches (guest-side asset loading); audio and a real-controller session are not verified; no shader cache is shipped.
- **SAROS character materials (opt-in, `KYTY_PS_UINT32_TARGETS=1`, default off).** A pixel export of raw 32-bit dwords to an integer (UINT)
  colour target was declared as a float output, which is undefined; Unreal Engine 5's virtual-texture page table (R32G32B32A32Uint) received
  garbage, so every virtual-texture material sampled one texel (the flat "clay" character in SAROS). With the switch such exports use the
  emitter's existing uint4 output (the first 8 changed draws are logged as `[uint32targets]`). Nothing changes without it, and no profile sets it.
- **Profiles can build on an engine profile** (`"base": "<name>"`, `profiles/engines/<name>.json`): the title's keys win, env maps merge.
- Quieter: the per-lookup unwind log line of `sceKernelGetModuleInfoForUnwind` is opt-in (`NPS5_UNWIND_LOG=1`).
- Tests: `avloop_unit` tolerates two passes in flight on a loaded host (it failed one run in three under load).

## v1.2.3.1 (hotfix, 2026-11-23)

Only `nativeps5-kyty` changes (`v1.2.3` to `v1.2.3.1`); `nativeps5-recomp` stays at `v1.2.3` and anyps5 at `v1.1.1`. Fixes a rare crash at
startup, before the first frame (`condition (!m_command.IsInvalid())` at `commandScheduler.cpp:623`): the blank frame the vblank thread
draws before the game opens video out and the loading card thread both recorded on the same command scheduler, and could overlap. The
blank frame now takes the present lock first. **Update:** check out `v1.2.3.1` in `../kyty` and run `scripts/build.sh kyty`; no translate
and no cache step (shader caches stay valid). Workaround without updating: `KYTY_LOADCARD=0`. The components lock check now accepts
four-part release tags.

## v1.2.3 (2026-11-23)

Everything in v1.2.2. Fixes for the crash when entering Sky Garden (and other level transitions), the yellow/red tint on wet Astro,
wood sinking into water, a rare freeze when a shader build never returns, and closing the game hanging; more Metal shader rows, now
also for mesh pipelines. **Update:** nativeps5-recomp and nativeps5-kyty move to `v1.2.3` (anyps5 stays at v1.1.1): pull, check out
`v1.2.3` in `../ps5recomp` and `../kyty`, rebuild the recompiler (`scripts/build.sh recomp`), **translate the title again**
(`nps5 build`: the file-read fix and the physics defaults are in the runtime linked into the translated program), rebuild KosmicKrisp
(`scripts/build.sh kosmickrisp`: patches 0029 and 0030 are new, 30 patches, `EXPECTED_TREE` 5238cb05) and Kyty (`scripts/build.sh kyty`),
then run `nps5 cache prepare PPSA21564` once (new Kyty, new Metal rows, bigger pipeline list).

- **Level-transition crash fixed (file reads, nativeps5-recomp, needs `nps5 build` again).** Entering Sky Garden could crash in the
  level loader (`RoomLoad`), sometimes after a few "texture without a name" lines. The cause was a short file read: the game reloads a
  160 MB model file into a buffer whose pages Kyty's write watch was still closing, the runtime's file read gave up after 64 retries of
  the kernel copy, and the game accepted the incomplete buffer and parsed stale bytes. A read now finishes through a 4 MiB host buffer
  when the retries run out, so the game always gets the whole file (`[kio] ... read through a host buffer` in the log when it happens;
  `NPS5_KIO_BOUNCE=0` = the old behaviour, for A/B only). Confirmed in play sessions: the Sky Garden entry that crashed before loads.
  The two earlier guards for the same crash stay as a second line: a model whose texture has no name no longer crashes a level
  transition, and the Havok world lock is taken again per physics sub-step (fixes `Mutex.cpp:418` asserts).
- **No more yellow/red tint (or stripes) on wet Astro (Kyty, on by default, `KYTY_GBCOPY_REMAP=auto`).** The game copies its G-buffer
  into an image allocated at the native render size (1920x1080, or 2432x1368 for the second dynamic-resolution level), while Upscaling
  720p/900p and the 540p render scale make the G-buffer itself smaller; the wet and other decals then read the copy at the wrong
  place. Kyty now gives that copy the scaled size, taken from the translated program's own Upscaling / Render scale settings (one
  `[decalfix]` line per size at start; nothing changes with Upscaling off and Render scale 720p). Checked by eye in play sessions at
  540p and 720p: no tint, no stripes, the wet darkening and sheen remain. A stopgap until the copy's size is patched in the game
  profile. Off: `KYTY_GBCOPY_REMAP=0`.
- **Wood no longer sinks (physics, needs `nps5 build` again):** world sub-steps are at most 1/25 s and the world lock is held across
  them by default (the "feel the wall" gate stays fixed).
- **A rare freeze when a shader build never returns is fixed (Kyty, on by default).** A draw now waits at most 8 s for a pipeline
  build that is stuck in the driver, then is skipped until the build finishes (`KYTY_PIPELINE_TAKE_TIMEOUT_MS=8000`; seen once, in a
  long session under heavy memory pressure).
- **Closing the game always exits (Kyty, on by default).** The pipeline cache save at close gives up after 5 s instead of waiting for
  ever (`KYTY_CLOSE_SAVE_TIMEOUT_MS=5000`). Both guards: `0` = the old behaviour. With the flight recorder on, its dumps now backtrace
  every thread (`KYTY_FLIGHTREC_ALLTHREADS=1`).
- **Write faults without a GPU wait (Kyty, on by default, `KYTY_FAULT_HOST_READBACK=1`).** When the CPU writes to bytes the GPU produced
  and every GPU writer of them has finished, Kyty copies them on the host instead of waiting for the whole GPU backlog. In one Snowy
  Canyon A/B the time the command processor spent in these drains fell from 7.7-10.9 s to 3.3 s per 10 s, but reads of GPU-written pages
  waited longer and the frame rate did not change (within run-to-run noise). Fewer CPU stalls on these faults; no frame-rate gain was
  measured. Off: `KYTY_FAULT_HOST_READBACK=0`.
- **More Metal rows, now also for mesh pipelines.** The lists carry 468 rows, every one regenerated text-exact by `kyty_msl_dump`
  of the v1.2.3 Kyty (`nps5 cache metal --reproduce`: 468 of 468): shared rows (`*`, every Mac) 36 graphics pairs + 69 kernels,
  M4 family `g16` 133 graphics rows (5 of them mesh pipelines) + 2 kernels, M5 family `g17` 39 graphics rows (2 mesh), M6 family
  `g18` 187 graphics rows (2 mesh) + 2 kernels. New: 50 g16 rows from an overnight M4 Pro timing pass (8 of them faster replacements),
  the G-buffer pairs 47d07a80 (g16, g18), the forward pair 3742e841/c3e52ec8, the fullscreen / post / foliage-forward pairs 705290fd,
  8d47e44f, 9b8c69da, 69ca3b3c (per class), two lighting kernels on g16, and 9 mesh-pipeline rows (`mesh-twin`: our mesh-stage text plus
  the twin fragment shader; KosmicKrisp patch 0029 lets a mesh pipeline be replaced, 0030 gives a replacement the device's mesh
  scratch for its LDS). As before, a class row is listed only where the text was verified exact (or within a rule the maintainers
  approved) on captured inputs and timed faster on a Mac of that class. The timings are per shader (microbenchmarks); a title A/B of
  the mesh rows was within run-to-run noise, so the rows are for coverage, not a frame-rate promise.
- **Pipeline list: 1,161 permutations / 2,381 pipelines** (v1.2.2: 989 / 1,752), folded from play sessions and level captures on the
  M4 Pro and an M5 Pro (keys and hashes only, `pipelines.kyplst.verified`): fewer shaders compile while you play after `cache prepare`.
- **KosmicKrisp: 30 patches** (0029 mesh-pipeline replacement, 0030 mesh scratch for replacements).
- Known: SAROS is not playable yet. Two shader sets that the maintainers play with (foliage forward rows and Astro's skinned-vertex
  rewrite) are not in the public lists: their texts are not made by the public Kyty generator yet (planned for v1.2.4).

## v1.2.2 (2026-11-21)

Everything in v1.2.1. Metal shaders now match on every Mac, a bigger list of faster Metal shaders (M4, M5 and M6 families),
an automatic 720p / 540p render scale, a fix for flickering leaves, and four more Kyty options on by default. **Update:** nativeps5-recomp and nativeps5-kyty move to
`v1.2.2` (anyps5 stays at v1.1.1): pull, check out `v1.2.2` in `../ps5recomp` and `../kyty`, rebuild the recompiler
(`scripts/build.sh recomp`), **translate the title again** (`nps5 build`: the render-scale controller is in the runtime that is
linked into the translated program), rebuild KosmicKrisp (`scripts/build.sh kosmickrisp`: patches 0027 and 0028 are new) and
Kyty (`scripts/build.sh kyty`), then run `nps5 cache prepare PPSA21564` once (new Kyty, new Metal rows).

- **Leaves no longer flicker (physics, on by default, needs `nps5 build` again):** v1.2.1's world step split (the fix for the crash
  at the "feel the wall" gate) left the LAST sub-step's dt / n and n / dt as the world's step dt and in the Havok solver info, so
  code that reads them once per frame (the leaves and other debris) saw one step of dt / n for a frame that advanced dt, and the
  leaves flickered. After the last sub-step the shim now writes the frame's dt and 1 / dt back (three parameters in
  `profiles/funcrepl/PPSA21564-physsub.json`). Checked by eye in play sessions (leaves clean, the gate opens, no crash, 26 thousand
  split world calls in one session). Off: `NPS5_PHYS_SUBSTEP_DTFIX=0`; `[physsub] world dtfix on` is in the log.
- **Metal shaders now match on every macOS and GPU.** KosmicKrisp's generated MSL, which the override keys hash, differs between
  macOS 26 and 27 and between GPU families (M4 and M5/M6); v1.2.1's replacements therefore matched only on macOS 26 with an M3/M4
  (on an M6 with macOS 27: 0 of 97 graphics pairs and 0 of 71 kernels were found). KosmicKrisp patch 0027 (`KK_MSL_CANON_KEY`)
  also keys every shader by the text a macOS 26 / GPU family 9 Mac writes (the Mac the lists were made on); `nps5` turns it on by
  default (`NPS5_METAL_CANON=0` = off), and `cache prepare` prints how many listed kernels and pairs match on this Mac. A no-op on
  a Mac that already writes the canonical text.
- **More and faster Metal rows, per GPU class.** The lists now carry 402 rows, every one regenerated text-exact by the public
  `kyty_msl_dump` of Kyty v1.2.2 (`nps5 cache metal --reproduce`: 402 of 402): shared rows (`*`) 36 graphics pairs + 69 kernels,
  M4 family `g16` 82 graphics rows, M5 family `g17` 34 graphics rows (new), M6 family `g18` 179 graphics rows + 2 kernels. New
  are depth-only vertex rows, the foliage rows (vertex-load grouping and constant-load modes), a prepass row and the
  fullscreen-pass rows. A class row is listed only where the text was verified exact on the game's captured inputs and timed
  faster on a Mac of that class. Coverage of Sky Garden's measured GPU time per second (700.7 ms/s of shader time):
  g16 51.8 % covered, 50.1 % of it by a text timed faster (before the last g16 rows: 41.1 % / 39.4 %); g18 45.6 % / 31.6 %; g17 25.2 % / 8.3 %
  (first rows; the shared rows were not timed on an M5). In a frame-time test an earlier 60-key g16 candidate of this list made no
  measurable difference (ABA, moving Sky Garden, 55.1 / 51.8 / 50.6 ms mean, within the run-to-run spread): the list is for
  coverage and correctness, not a frame-rate promise.
- **M5-family Macs (GPU g17) are recognised:** `nps5` picks the `g17` rows only on an M5 (tested on a cloud M5 Pro, macOS 27.0,
  where the canonical keys match as on the M4 Pro, 24 of 24 in a smoke test).
- **Automatic render scale (720p / 540p):** nativeps5-recomp's ASTRO BOT patch profile gets a `render_scale` setting (`auto`
  default, `p540`, `p720` = v1.2.1) and the runtime a controller that switches the game's own dynamic-resolution level from the
  frame time (540p while frames take longer than 33 ms, 720p with headroom; hysteresis, 20 s dwell). New patch-profile site
  operations `override` and `data32` (live settings). `NPS5_RENDER=auto|720|540`, `NPS5_RENDER_LEVELS`, `NPS5_RENDER_TARGET_MS`.
  Needs `nps5 build` again. Measured on an M4 Pro (same binary, warm, moving Sky Garden): 720p 53.5 / 56.4 ms mean frame time
  vs auto 50.3 / 46.3 ms, p99 88.5 / 96.5 vs 82.1 / 77.3 ms, game speed 92 / 86 vs 99 / 100 %; no stutter at 6 forced switches
  (the worst frame within 2 s of a switch 63-117 ms vs 60-168 ms in the 4 s before), no shader compile or render-target
  allocation at a switch. A `[rscale]` line per switch (with the worst frame around it) is in the log.
- KosmicKrisp patch 0028 (upstream Mesa 0db4e29): allocations beyond 95 % of the recommended working set fail with
  `VK_ERROR_OUT_OF_DEVICE_MEMORY` instead of a Metal kernel panic on macOS 26 (workaround 20).
- **Fewer shader compiles in game:** pipeline list refreshed from a 31-minute play session of the clean-room build: 962 -> 989 shader permutations, 1,739 -> 1,752 pipelines (920 shaders). The list holds keys and hashes only; its no-game-code record is `games/PPSA21564/pipelines.kyplst.verified`.
- **Four Kyty options are on by default in the ASTRO BOT profile (each off with `NAME=0`; with them off Kyty behaves as in v1.2.1, the
  shader fingerprint is unchanged).** They were on in a 31-minute play session of the clean-room build ("flying, very responsive"
  was the verdict); exact in our checks, but none changed the frame time we measured in Sky Garden, so no speed-up is claimed.
  `KYTY_SUBRES_CONTAINS` and `KYTY_DEPTH_GROW_RECREATE` (ports of upstream KytyPS5 #2410 and #2417): ABA, moving Sky Garden,
  52.7 / 52.1 / 54.6 ms mean. `KYTY_ALIAS_REBUILD_PRESERVE_TIGHT` (with `KYTY_ALIAS_REBUILD_PARTIAL=1`, `=verify` compares with the
  whole-segment move on the GPU): a partial render-target rebuild moves only the blocks it owns, 14 % fewer tiler bytes;
  bit-exact in 300 unit cases and 1,793 GPU compares (0 mismatches); 49.9 / 56.8 vs 50.1 ms. `KYTY_COMPUTE_IMAGE_COPY`
  (`verify-kernel`, `verify` compare): a guest compute pass proven to be a whole-surface copy becomes a native image copy (tiler
  traffic 1,925 -> 1,337 MB/s, -31 %); exact on 473 kernel and 289 image GPU compares; 49.8 / 49.9 vs 48.6 / 50.1 ms. Both keep
  the old path for everything they cannot prove. They are set by `games/PPSA21564/game.tsv` (the profile), so other titles are
  unchanged.
- Emitter modes for the list rows (`kyty_msl_dump --mode`): `vgroup`, `cload` (vertex load grouping / constant loads), `lcont`,
  `blim`, `gexit` (loop and guard tails). Off = byte-identical text; the list rows name the modes they need.
- `nps5 data compress` was also tested on a cloud Mac with an M5 Pro (macOS 27.0, Python 3.9): a 159.8 GB game folder to
  49.4 GB on disk in 8.4 minutes (88,624 files, 0 failed), SHA-256 read-back of 14 files equal to the original.
- Clean room (public flow from fresh clones of the tagged sources, 24 GB M4 Pro): fresh clones of the tagged sources on a 24 GB M4 Pro (recomp, anyps5, Kyty and KosmicKrisp built from the pins; the KosmicKrisp source tree equals `kosmickrisp/EXPECTED_TREE`), `nps5 build`, `nps5 cache prepare` (537 s the first time, 201 s warm), then title -> hub -> Sky Garden on a recorded pad route for 300 s with the window closed by the test hook: exit 0, no crash, no GPU watchdog, 0 live shader compiles. Metal: 68 of 70 kernels and 65 of 198 listed pairs match on this M4 Pro (g16 class); 69 kernel and 71 graphics overrides were in use during the route. Render scale: 2 automatic switches (720p -> 540p -> 720p), `[physsub] world dtfix on`, the four Kyty options on. Frame time over the route: p50 58.8 fps, p95 38.2 ms (cold-ish first minutes included). A separate 31-minute play session with all options on had no visual issue reported ("flying, very responsive") and a few slow-downs while the system was swapping (peak footprint 16.7 GB, swap up to 8.3 GB). That session ended in a crash on a level transition (the game's room loader reads a null name; see Known issues).
- Known issue: a rare crash on some level transitions / asset loads (the game's room loader reads a null name, `Signal 10` on the asset-loader thread; seen in one 31-minute session and in earlier versions; a fix is in progress).
- Checks: the pinned-list tests accept a `-dev` suffix in a list's emitter tag; the list header records Kyty `5091f4bb` (v1.2.2).

## v1.2.1 (2026-11-21)

Everything in v1.2. Physics that holds up below 30 fps, banner text, a bounded command-processor lead, faster Metal
shaders on M4- and M6-family GPUs, a larger pipeline list and `nps5 data`. **Update:** nativeps5-recomp and
nativeps5-kyty move to `v1.2.1` (anyps5 stays at v1.1.1): pull, check out `v1.2.1` in `../ps5recomp` and `../kyty`,
rebuild the recompiler (`scripts/build.sh recomp`), **translate the title again** (`nps5 build`: the physics and font
fixes are in the runtime linked into the translated program, and the profile now passes the physics table), rebuild
Kyty (`scripts/build.sh kyty`), then run `nps5 cache prepare PPSA21564` once (new Kyty, new list, new Metal rows).

- **Physics sub-steps** (ps5recomp `[physsub]`, on by default for ASTRO BOT): with real-time game speed the game hands its
  physics the real frame time, 43-50 ms in Sky Garden, three times the step it was tuned for. Three things broke:
  the rainbow pool membrane crumpled (ApCloth step), the Havok particle solver ran away to infinity and crashed the game
  at the "feel the wall" gate (3 of 3 sessions without the fix), and the rope bridge after the gate vanished (the game's
  own mass-spring bridge, 10 explicit steps per frame, diverges above a frame time of about 42-45 ms in a model of it).
  The runtime now wraps those step functions ("wrap" entries of a `-hle-replace` table: the guest body stays and the shim
  calls it): the Havok world step is split into steps of at most 1/60 s (at most 4), the cloth step is clamped to 1/60 s,
  and the JungleBridge / SuspentionBridge spring steps are split to at most 1/600 s (at most 8 per call). Checked in play
  sessions: membrane correct, the gate opens with no crash, the bridge is there (0 non-finite nodes). The table
  (`profiles/funcrepl/PPSA21564-physsub.json`, addresses + sha256) is passed by `profiles/PPSA21564.json`; another build
  of the game is refused. The translation stamp now covers the `-hle-replace` table. Off: `NPS5_PHYS_SUBSTEP=0`,
  `NPS5_PHYS_SUBSTEP_WORLD=0`, `NPS5_PHYS_SUBSTEP_CLOTH=off`, `NPS5_PHYS_SPRING=0`. Tests `tools/physsub_unit.sh`,
  `tools/physsub_test.sh`, `pkg/emitter/funcwrap_test.go`.
- **Banner text** (ps5recomp libSceFont): `sceFontGetHorizontalLayout` returned the hhea ascender (0.82 em for the level-name
  font) where the PS5 driver returns the face bounding box (1.274 em); the game places banner baselines from it, so the
  tops of the capitals were cut (BOT RESCUED). Now the bbox layout, as the PS5 FreeType driver. `NPS5_FONT_LAYOUT=hhea` =
  old. Unit test `tests/font/font_glyph_unit.c` section 10.
- **Command-processor lead bound** (Kyty `KYTY_CP_LEAD_MAX_MS`, 16 in the ASTRO BOT profile, `0` off): the CP waits when
  its oldest unfinished submit is older than 16 ms. The wait is bounded (timeout = bound + 50 ms; a stuck tick is
  abandoned and never fatal). Sky Garden, moving route, BEST stack (2 clean runs with against 3 without): mean frame
  time 51.3 / 49.7 ms against 53.7-54.4, p90 62.9 / 60.7 against 67.5-69.3 ms, frames over 70 ms 97 / 68 against
  141-171, game speed 96-97 % against 91-92 %. Test `tests/CpLeadBoundTests.cpp` (407,344 checks).
- **Metal shaders per GPU class** (keys list format 2, pairs list format 3; Kyty `kyty_msl_dump --mode`): rows may name an
  emitter mode and a GPU class (`g16` = M4 family, `g18` = M6 family; class = IORegistry GPU generation + macOS major).
  `nps5 cache prepare` takes the most specific row for the Mac, then `*`, then KosmicKrisp. A class row ships only where
  it was validated against KosmicKrisp on every pipeline of its key AND timed faster on that class (g16 on an M4 Pro,
  g18 on a cloud M6). v1.2.1: g16 47 graphics rows, g18 83 graphics rows + 2 compute rows, the shared `*` rows of v1.2
  unchanged (69 compute rows, 36 graphics rows). The emitter modes are off unless a row names one, so `*` texts are byte-for-byte
  the v1.2 texts.
- **ProMotion frame cap** (Kyty, opt-in `KYTY_FPS_AUTOCAP=promotion`): on an adaptive screen, the highest 120/n cap the
  scene sustains (p90 hysteresis, probe backoff). Default unchanged (no cap on ProMotion). Tests `tests/AutoCapTests.cpp`.
- **Fullscreen on a chosen display** (Kyty, opt-in `NPS5_WINDOW_SCREEN=builtin|main|<index>`): the window is created
  windowed, moved to that display and made fullscreen there. Without the variable fullscreen is unchanged.
- **Pipeline list refreshed** from play sessions since v1.2: 949 -> 962 permutations, 1,608 -> 1,739 pipelines
  (893 shaders), merged with the v1.2 list. Keys and hashes only, with its no-game-code record.
- Clean-room check (public flow on a 24 GB M4 Pro: all components built from the v1.2.1 sources, `nps5 build`,
  `nps5 cache prepare` 312 s, GPU class g16: 68 kernels + 73 graphics pairs; `nps5 cache metal --reproduce` 237 of 237
  rows of every class): recorded route title -> hub -> level, 240 s, window closed by the test hook: rc 0, no crash or
  GPU watchdog, 0 shader compiles in play, game speed 89 % (last 30 s 99 %), peak footprint 16.5 GB, world step split in
  5,399 of 6,728 calls. Direct start in the bridge level (spring_punch_sky_aztec), 120 s: bridge spring steps up to 5 ms
  split, 0 non-finite nodes, no crash. The gate and the bridge themselves were checked in play sessions, not by the route.
- `nps5 data compress|status|decompress <folder>`: stores a game folder with APFS transparent compression (LZFSE,
  the kernel decompresses on read; the game and every tool see identical files). About 3x smaller for ASTRO BOT data.
  Dry run by default with an estimate from a sample; `--apply` works file by file: temporary file, flush, SHA-256
  read-back, unchanged-original check, atomic rename. Resumable, idempotent, refuses non-APFS volumes, leaves symbolic
  links, hard links, tiny and incompressible files alone; `decompress` undoes it. Python standard library plus the
  system's own libcompression; no new dependency. Streams each file (memory: one compressed file per worker, at
  most 1 GB of files in flight), keeps the creation date, refuses volume roots, the home folder, ~/Library, system
  folders and read-only volumes (in any letter case, through links or firmlinks); files written in the last
  minute are left for a re-run and reported. Tests: `tests/test_data.py` (round trip at the chunk and xattr edges, metadata,
  killed process and Ctrl-C in the middle, a file changing underneath, out of space mid-file on a small APFS disk
  image, a FAT disk image refused, refusal cases). Exit codes: 0 done, 1 some files failed (unchanged), 2 the folder cannot
  be used, 3 NOT DONE YET (files changed in the last minute were left; run it again in a minute).

## v1.2 (2026-11-20)

Everything in v1.1.2. The game now runs at real speed, Kyty tiles less render-target memory back and forth, and the shipped
pipeline list is larger. **Update:** nativeps5-recomp and nativeps5-kyty move to `v1.2` (anyps5 stays at v1.1.1): rebuild
the recompiler (`scripts/build.sh recomp`) and **translate the title again** (`nps5 build`, about 11 minutes: the fix is in
the runtime that is linked into the translated program), rebuild Kyty (`scripts/build.sh kyty`), then run
`nps5 cache prepare` once: the cache is keyed by the component commits and the list, so v1.2 prepares a new one (about
6 minutes on an M4 Pro; the Metal library store is reused, so almost nothing compiles from source).

- **Game speed = real time** (ps5recomp `nps5_framerate_logic.h`). ASTRO BOT advances a fixed step of game time per frame,
  read from a block that the runtime rewrites from the measured frame rate. The old estimate was an exponential average of
  per-frame rates 1/dt: with uneven frames (pairs of ~16 ms frames, then 80-105 ms gaps) that mean reads 15-23 fps above the
  real rate, so the game ran slow. And the file-read load freeze (+2 s per busy second, no limit) held the block at 60 for
  30-50 s while a slow Sky Garden streamed in. Now the average is over the frame PERIOD (one interval counts at most
  max(3 periods, 125 ms), so a compile stall does not cause a rewrite), and the file-read freeze lasts at most
  `NPS5_FRAMERATE_LOAD_MAX_MS` (default 8000; 0 = the old unlimited freeze) per run of busy seconds, after which streaming
  is ignored until 5 quiet seconds. The clamp, hysteresis, warm-up and the 5 s level-open freeze are unchanged. Sky Garden
  route (same stack, A/B): game speed 47-54 % -> 98 % of real time (first 60 s 30-33 % -> 92 %); frame time mean
  52 -> 42 ms, p95 76 -> 67 ms. The `[framerate]` line ends `frozen -|video|phase|vfs[ streaming]`. Unit test
  `tests/framerate/framerate_unit.c` (flip intervals from recorded sessions).
- **Partial render-target rebuild** (Kyty `KYTY_ALIAS_REBUILD_PARTIAL=1`, on in the ASTRO BOT profile; `=0` turns it off): a
  render target that is partly owned by another image and modified through a buffer was tiled out in full and detiled
  back in full (Sky Garden: a 2432x1368 target, about 1 GB/s of the 2.4 GB/s tiler traffic). Kyty now refreshes only the
  blocks the target does not own and skips blocks whose bytes already match (exact: segments aligned to the tile layout's
  row/column periods). Sky Garden tiler traffic 2.4 -> 1.8-2.0 GB/s; frame time the same to slightly better (A/B n=3:
  p50 18.1 -> 17.5 ms), memory the same, no picture differences. Unit test `owned_rebuild_plan_tests`. Opt-in diagnostics
  that came with it: `KYTY_TILER_TRACE=N` (tiler pass trace), `KYTY_FAULT_PROCESS_VEC=1` (vectorised fault parser, off).
- **Pipeline list refreshed** from the play-test and route sessions since v1.1.2: 920 -> 949 shader permutations,
  1,604 -> 1,608 pipelines (886 shaders). Keys and hashes only, with its no-game-code record.
- **Our Metal shaders:** the 68 compute kernels and 32 graphics pairs (36 rows) of v1.1.2 keep their texts (the lists now
  name the v1.2 Kyty). Five G-buffer pairs that differed from KosmicKrisp by 1 f16 ulp on 1-3 of 8192 words under a newer
  real-input profile are recorded in `metal-gfx-pairs.tsv.verified` under a stated near-exact rule (stored precision,
  <= 1 f16 ulp; everything else bit-exact).
- Clean-room check (public flow: `nps5 build` with the v1.2 recompiler, Kyty v1.2, `nps5 cache prepare`, then title -> hub ->
  Sky Garden on a recorded pad route, 24 GB M4 Pro): prepare 949/949 shaders, Metal 68 of 68 kernels and 36 of 36 graphics
  rows; game speed 89 % of real time over the run (82 % in the first minute, 100 % in the last 30 s); 0 live shader
  compiles at the peak; no GPU watchdog, no RT budget-guard trip, no crash; footprint peak 17.0 GB (limit 18.9 GB).
- Known issues: two long frames in that run (9.6 s while the world map loaded, 6.7 s in Sky Garden while the system was
  swapping about 9.8 GB; the test machine was shared). Sky Garden on a 24 GB Mac still runs close to the memory limit.
  Our faster shader set (lighting kernels, faster G-buffer/prepass/cloud pairs) is planned for v1.2.1.

## v1.1.2 (2026-11-19)

Everything in v1.1.1, with new Kyty features and memory settings on by default in the ASTRO BOT profile (each has an off switch, README
"Options on by default"). Needs a fresh shader-cache prepare (`nps5 cache prepare`): the GPU accuracy tier changes the
shader cache keys. The 68 compute kernels and the 31 graphics pairs of v1.1.1 keep their texts; their `emitter` line names the v1.1.2 Kyty.

- **One more Metal graphics pair: 32 (36 rows).** The cloud pair (KosmicKrisp keys 1548c37d / 604b473f, about 20 ms of
  GPU time per second where it draws) passed the same GPU differential test on both of its pipelines with the v1.1.2
  texts, on the game's own captured inputs (core seeds, mutant caught, out-of-bounds profile MATCH, NaN profile matched
  within the loop cap; its real-vertex draw was not testable, as for most pairs). `nps5 cache prepare` prints
  "Metal graphics: N of 36"; the cloud pair needs KosmicKrisp's vertex text of that pipeline in the library cache, so it
  can appear only after a session that reached the scene.

- **Ray-tracing load hold + budget guard** (Kyty, `KYTY_RT_LOAD_HOLD`, `KYTY_RT_BUDGET_GUARD`, default on): Kyty's software
  ray-tracing kernel ran a burst over a BVH that was not built yet at level entry (Sky Garden: up to 784k lanes running to
  the 8192-test node budget, a 0.6-1.2 s GPU stall and, by correlation, the GPU watchdog stops seen at level entry). The
  hold skips those dispatches for 5 s after a level opens (the runtime's level phase, so also on a direct level boot) and
  while the game reads files at >= 48 MB/s (+1.5 s), at most 60 s counted from the last level open (a 30 s budget
  that started with the hub load ran out during the next level's load in play and the GPU watchdog ended the session) (`KYTY_RT_LOAD_HOLD_PHASE=0`: file reads
  only); the guard skips them for 0.5-8 s after a dispatch exhausted at least 1024 lanes. In play (file-read trigger):
  0 budget exhaustions, 0 guard trips, level-entry command-buffer time shifts 99-246 ms instead of 632 ms; the lighting the kernel feeds catches up a moment later. Unit test `rt_budget_guard_tests`.
- **Quiet cache saves during level loads** (Kyty `KYTY_SAVE_LOAD_QUIET_S=20`; KosmicKrisp `KK_PIPELINE_ARCHIVE_FLUSH_N=4096`
  `_S=1800`): periodic pipeline/program cache saves (54-360 ms each, plus a ~285 MB transient) no longer land in a level
  transition, and KosmicKrisp's pipeline archive is written at exit instead of a few seconds into a level (a 454 ms archive
  serialize had coincided with a 426 ms frame). Caveat: a crash loses that session's new archive entries (they compile
  again next time; Kyty's caches and the Metal library cache are still saved). `nps5 cache prepare` keeps the old archive
  timing.
- **Display-aware frame cap** (Kyty `KYTY_FPS_LIMIT_MILLI=auto`, new fractional `KYTY_FPS_LIMIT_MILLI=<fps>`): on a fixed
  refresh display of R Hz the cap is R/n (n >= 2, from the frame rate the game holds: steps down after 2 s, probes up
  after 5 s with back-off, headroom judged from the frames' GPU work time), never below 30 fps (`KYTY_FPS_AUTOCAP_MIN`;
  below it the game runs uncapped: a 75 Hz monitor had stepped down to 15 fps), none on adaptive (ProMotion) displays; presents stay immediate. Logged as `[autocap] ...`.
  Unit test `tests/AutoCapTests.cpp`.
- **Learned fault classes** (Kyty `KYTY_FAULT_CLASS=1`, `KYTY_CLEAN_PAGE=1`): a guest page the CPU read-faults in 3 guest
  frames becomes read-open (no fault, no burst wait; bytes up to ~3 frames old, as served loads already returned); a page
  whose stores keep waiting for GPU bytes is closed again for 600+ frames. A store to a page whose GPU bytes are already
  published skips the drain. Sky Garden: fault handler 57 -> 21 ms per frame, burst waits 566 -> 2 per 10 s (fps change
  inside run noise). Brings the read-open page mechanism, the faster fault path (shared protect lock, lock-free dirty
  queries) and the 15-bit write-watcher count with it (all other switches of those stay off). Unit tests
  `tests/FaultClassTests.cpp`, `page_manager_tests --many-watchers`.
- **GPU accuracy low** (Kyty `KYTY_GPU_ACCURACY=high|normal|low`, `KYTY_FAST_MATH_DENY`, `KYTY_FAST_MATH_ALLOW`): `low` gives
  pixel and compute shaders fast math except the guest shaders in `games/PPSA21564/fast-math-deny.txt` (new profile file,
  64-bit guest shader hashes only; `scripts/check.sh` accepts nothing else in it): the 66 compute and 20 fragment shaders
  our Metal translations replace keep exact math, so KosmicKrisp's keys for them and our verified texts are those of the
  high tier. `normal` is selective precision (fast outside an Inf/NaN-sensitive set). About -0.9 ms per frame (n=1);
  a very slight flicker on a few close rocks was seen in play. `nps5 run` passes the deny list on the kyty back end.
  `nps5 cache prepare` prepares the tier the profile sets.
- **Less memory on every Mac** (profile): `KYTY_TEX_MIP_SKIP=2` (was 16 GB Macs only) and `KYTY_BDA_PAGETABLE_MB=64` (was
  opt-in). On a 24 GB Mac Sky Garden peaked at 17.9-19.1 GB with v1.1.1 and with the v1.1.2 defaults alike (footprint,
  mostly compressed memory and swap), at the 18.9 GB self memory limit `nps5 run` sets; runs ended with exit code 86.
  Mip skip saves about 0.8-1.3 GB there, the smaller GPU address table about 0.45 GB. Off: `KYTY_TEX_MIP_SKIP=0`,
  `KYTY_BDA_PAGETABLE_MB=0`.
- `nps5 run --until scene:<name>+N` (and `log:`/`open:`/`marker:`) no longer kills a healthy run as EARLY_STALL at about
  50 s. The watcher counted only present counters as progress, and the Kyty back end has none (only frame dumps), so a run
  with a pending scene marker stalled 45 s after its first frame. A new frame dump is now progress, and while a marker
  target is pending and no present counter exists the default stall limit is 150 s. An explicit `--until
  ...,stall:N,black:N` (or a profile `stall_fail_s`) is still used as written; a frozen present counter still stalls at 45 s.
- Kyty: flight recorder monitor gap no longer wraps when a heartbeat stamp is newer than the monitor's clock read (false
  `mainhang` dumps); the recorder stays off by default. KYTY_MEMTRIM_BIG_WIDTH stays opt-in.
- Known issues: an occasional hitch at Sky Garden level entry, where the software ray tracing briefly runs before its
  BVH is valid; the RT budget guard stops it within 0.5-1 s (no GPU watchdog in testing). A rare crash of the game's
  asset loader shortly after entering Sky Garden (2 of 13 test runs) is under investigation.

## v1.1.1 (2026-11-19)

Everything in v1.1, plus our own Metal translation for 31 graphics (vertex + fragment) shader pairs of ASTRO BOT. Needs
a fresh shader-cache prepare (`nps5 cache prepare`). Every component is pinned by release tag and commit.

- **Our Metal shaders (graphics).** `games/PPSA21564/metal-gfx-pairs.tsv` now lists 31 verified vertex + fragment pairs
  (35 rows: some pairs serve several pipelines). As with the compute kernels, nothing derived from the game is shipped:
  the list holds hashes and small layout numbers, `nps5 cache prepare` generates both stages on your Mac from your dump
  ("Metal graphics: N of 35" in the terminal), keeps a pair only when both texts are byte-identical to the verified ones,
  and compiles them under the progress card in pass 2. KosmicKrisp swaps a pipeline by the keys of its own vertex and
  fragment shader, so one pair runs on every pipeline that has those keys: a pair is listed only when it passed a GPU
  differential test against KosmicKrisp's own pair on EVERY such pipeline (two input seeds, a deliberately broken variant
  must be caught, determinism, a NaN/inf/denormal input profile, shrunk guest buffers for out-of-bounds reads, unforced
  vertex positions). 22 more candidate pairs are left out: 2 differ on some of their pipelines, 2 were not testable, and
  18 differ only on the NaN/inf input profile. 10 of the 31 have the exact texts of two full play sessions with no visual
  issue (title, ship, world map, save cards, Sky Garden); the other 21 differ from those only by the out-of-bounds fix
  below. KosmicKrisp keeps its own pipeline when a replacement fails to compile. Opt out with `NPS5_METAL_SHADERS=0`.
  A later `nps5 cache prepare` keeps the pairs: KosmicKrisp's vertex texts they link to are kept next to the metallib
  store (`<cache>.kk-vs-keep`), because a prepare that loads stored metallibs no longer writes them.
- **Kyty MSL back end (graphics):** the emitter changes these texts depend on: raw-vertex pixel reads unpacked as on the
  host path, KosmicKrisp's float model for pixel shaders, KosmicKrisp's in-shader blend and write mask, dword-aligned
  buffer base offsets, graphics permutations at their stored push-data cursor, IMAGE_SAMPLE_D with the descriptor LOD bias,
  and a single-lane vertex stage (KosmicKrisp has no vertex-stage subgroups; real cross-lane ops there could loop
  forever). A raw 32-bit x2/x3/x4 buffer access whose whole vector is out of range now checks bounds per dword (the
  in-range dwords load and store, as on the GPU and in KosmicKrisp) instead of returning zeros / dropping the store.
  The 68 compute kernels are byte-identical to v1.1. New `msl_core_tests` target (65 checks), and
  `kyty_msl_dump` now builds on its own (`--target kyty_msl_dump` on a fresh build directory failed in v1.1).
- **Pairs list format 2:** a blend column and an optional push-data cursor after a spec key (`<spec>:<cursor>`; one
  program and specialization can be stored several times with different cursors). Format 1 lists still load. A list
  with pair rows needs its `metal-gfx-pairs.tsv.verified` record (`scripts/check.sh`).
- **Lists tied to the generator:** the `emitter` line of both Metal lists names the Kyty commit and release tag the
  hashes were made with. When a prepare cannot reproduce the verified texts it says which Kyty it found and which one
  the list needs, and exits with code 3 (the cache still works; the skipped shaders stay KosmicKrisp's).
- **Recompiler (directory listings):** the v1.1 symlink-type cache scanned its entries linearly, so listing a very large
  symlinked folder took seconds (46k entries: 3.0 s, under a lock that blocked other listings) and a dangling link stayed
  hidden after its target appeared. It is now hash-indexed (53 ms for the same folder), failed lookups are not cached,
  and folders changed within the file-time granularity are not cached. Real dumps were not affected.
- **Fixed a rare freeze (spinning wheel, controller dead) when a gamepad connects at startup or reconnects.** Kyty's
  pad relay thread held SDL's joystick lock while waiting for the controller lock, and the main thread did the reverse
  when a pad was added. The relay now reads the controller first, and setting up a newly connected pad no longer holds
  the controller lock across SDL calls (with a deadlock test).
- **Kyty fixes from review:** the pipeline-cache saves at window close and SIGTERM run at normal priority, and a
  periodic save skipped as unchanged still writes the known-pipeline list; `KYTY_MAD_MODE=fused` with the relaxed pixel
  prelude no longer aborts; the MSL binding model is built per emission; in-shader blending reads the destination only for
  render targets the shader declares (none of these changes a listed shader text); the per-dword bounds fallback
  computes each dword's offset in 64 bits (it could wrap near 4 GiB; 21 of the 31 pairs' texts change, all re-verified).
- **`nps5 run` / `nps5 cache prepare` no longer refuse a binary from recompiler v1.1 (rc 78).** The ASTRO BOT profile asks
  for the `dr nt` patches, but recompiler v1.1 builds `nt` (and `lowres`) in as runtime patch points (`fast_lighting`,
  `upscaling`), so the old site check saw an unknown word and refused. `games/<id>/patches.py` now names those points
  (`SETTINGS`); a binary that carries one reports the cut as `setting` (provided at runtime, nothing written) in
  `nps5 patch --check`, `nps5 patch` and `nps5 run`. Binaries without the patch points are checked as before.
- **Fixes from review:** `scripts/fetch-components.sh` verifies a tag before the checkout exists (a refused clone
  no longer stays behind to pass a second run); the 1800 s run ceiling applies only to the prepare passes.
- **Pins:** components.lock pins `v1.1.1` in all three component repositories (AnyPS5 unchanged from v1.1, recomp with
  the listing fix, Kyty with the commits above); KosmicKrisp unchanged (same pin and patches). `kosmickrisp/EXPECTED_TREE` now holds the
  tree that the BUILDING.md command prints (without the stamp file; the v1.1 value included the stamp that patch 0002
  creates, so the documented comparison could not match).
- **Opt-in memory and GPU switches (Kyty, all off by default):** `KYTY_MEMTRIM_BIG_WIDTH=<n>` (dedicated Metal heaps
  for render targets at least n pixels wide, so retiring one returns its memory; use 2400 with
  `KYTY_BDA_PAGETABLE_MB=64`), `KYTY_DEPTH_FEEDBACK_USAGE=0` (depth images without the feedback-loop usage, so
  KosmicKrisp keeps lossless depth compression, about -2 ms per frame), and experimental `KYTY_MEMTRIM_STALE_FRAMES`,
  `KYTY_MEMTRIM_ALIAS_FRAMES`, `KYTY_VMA_BLOCK_MB`. `KYTY_TEX_MIP_SKIP` (in Kyty since v1.0.3; the ASTRO BOT profile
  uses 2 on 16 GB Macs) is now documented. README: "Memory and GPU options".
- `docs/env_switches.tsv`: the new emitter switches (`KYTY_MSL_KK_BLEND`, `KYTY_MSL_GFX_MATH`, `KYTY_MSL_GFX_FTZ`,
  `KYTY_MSL_VS_SINGLE_LANE`, `KYTY_MSL_PERM_CURSOR`) and the missing `KYTY_FLIGHTREC_DIR` row for `nps5 run`.

## v1.1 (2026-11-18)

Everything in v1.0.3, plus our own Metal compute kernels and the selective buffer-collector settle on by default. Needs a
fresh shader-cache prepare (`nps5 cache prepare`). Fast math stays off, as in v1.0.3.

- **Our Metal shaders (compute).** For the compute kernels listed in `games/<title id>/metal-shaders.tsv`, KosmicKrisp
  runs a kernel translated straight from the PS5 shader to Metal by Kyty's new MSL back end instead of its own
  SPIR-V -> NIR -> MSL kernel. Nothing derived from a game is shipped: the list holds keys only (hashes), and
  `nps5 cache prepare` generates the kernels on your Mac from your own dump between its two passes ("Metal shaders:
  N/T" in the terminal), keeps a kernel only when it is byte-identical to the one that was verified (GPU differential
  test against KosmicKrisp's kernel on the same inputs, benchmark, in-game smoke and play test), and compiles them
  once under the progress card in pass 2. Normal starts load them as prebuilt Metal libraries in the background;
  KosmicKrisp's own kernel runs until a replacement is ready and whenever one fails. ASTRO BOT: 68 compute kernels;
  Sky Garden about +11 % (16.2 against 14.4-14.7 fps, p50 62.3 against 66.1-67.3 ms, frames over 100 ms 5-6 -> 0,
  A-B-A on v1.0.3). Opt out with `NPS5_METAL_SHADERS=0`. `nps5 cache status` shows how many are in use;
  `nps5 cache metal <id>` regenerates them. KosmicKrisp patches 0023-0025 (`KK_MSL_OVERRIDE_DIR`,
  `KK_MSL_OVERRIDE_ASYNC`, compile counts for the progress card); new tool `kyty_msl_dump` in the Kyty fork.
- **Faster wave64 votes in the Metal kernels.** The MSL back end now takes one subgroup vote over both halves of a
  wave64 (`any(a) || any(b)` = `any(a || b)`; `KYTY_MSL_VOTE_MERGE=0` restores the old text), which makes 4 more kernels
  faster than KosmicKrisp's (68 in all) and 16 others faster than before.
- **Buffer collector, selective settle on by default** (`KYTY_GC_SETTLE_SELECTIVE`, default 1; `=0` restores the v1.0.3
  behaviour). A collection pass no longer waits for the GPU to finish every pending readback; it skips the buffers those
  readbacks cover and looks at them again later. In Sky Garden the command-processor thread's settle waits drop from
  about 20 to about 6 ms per frame (about -4 ms per frame, +1 fps). v1.0.3 kept it off because of a flicker on Astro's
  helmet; that case was a stale per-frame constant buffer, which the buffer snapshots below now copy, and with both on
  the crash-site flicker checks (300 consecutive frames: sky, ridges, rocks, visor) and the play test are clean.
  `KYTY_GC_SIDE_SETTLE_LAZY`/`_LAZY_CRITICAL` have no effect while it is on.
- **Buffer snapshots.** Small read-only buffer bindings that the GPU has not written are copied at bind time, like those
  the CPU changed (`KYTY_SNAPSHOT_CLEAN_READS`, default on; `=0` restores the v1.0.3 behaviour). Aimed at the
  intermittent visor flicker in the crash-landing close-up.
- **Gentler shader prepare.** The shader precompile workers run at utility priority, and the replay workers and the
  compute prewarm share one fan-out of driver pipeline builds (`NPS5_COMPILE_GATE=0` lifts it): a prepare took 285
  instead of 333 s and the load average peaked at about 27 instead of 84 (one measurement), so the Mac stays usable.
- **Our Metal shaders (graphics): mechanism only, no pairs yet.** The same path for render pipelines exists
  (`games/<title id>/metal-gfx-pairs.tsv`, KosmicKrisp patch 0026: a pipeline is swapped only when BOTH of its stage keys
  match a listed vertex+fragment pair; generation keeps a pair only when both texts are byte-identical to the verified
  ones), but the ASTRO BOT list is **empty** in v1.1: no graphics pair has passed verification yet, so every render
  pipeline is KosmicKrisp's own, as in v1.0.3. The Kyty MSL back end gets the graphics-stage pieces (per-invocation LDS,
  integer f32 to f16 round-toward-zero).
- **Faster `nps5 cache prepare`.** Compiled Metal libraries are kept in a content-addressed store (`NPS5_METALLIB_STORE`),
  so the first pass only compiles shaders that are new; the library builder no longer shells out per file (biggest-first,
  `NPS5_BUILD_QOS` to pick the QoS); `nps5 cache metal` reuses unchanged MSL texts and the vertex-text lookup hashes
  each file once; the second pass is skipped
  when the first pass loaded everything from libraries and there is nothing new to generate (`NPS5_PREPARE_KEEP_PASS1=0`
  restores it). A second prepare on an unchanged cache is much shorter. `nps5 cache prepare` also works again for the
  1800 s ceiling (it was refused by the 180 s run cap, rc 78, in v1.0.3).
- **Fewer periodic stalls from the pipeline-cache saver.** The saver skips a rewrite when nothing changed, backs off,
  defers while frames are slow and runs at background I/O priority (`KYTY_PIPELINE_CACHE_SAVE_LEGACY=1` restores the old
  behaviour). `KYTY_MEMLOG=1` prints a 1 Hz `[mem]` line (footprint, resident, swap) and `[slowframe]` lines.
- **Flight recorder (opt-in).** `KYTY_FLIGHTREC=1` turns on a light, bounded recorder (about 13 MB of rings, nothing on the hot
  path but a ring write) that keeps the last seconds of submissions, compile and file events and counters and writes a dump
  when something goes wrong (GPU watchdog, a frame or present stall over 2 s, the memory limit, a crash, SIGTERM). A dump
  holds ids, sizes, hashes and timings only, no game bytes. `nps5 run` puts it in `<run dir>/flightrec`; `=2` records every
  draw. Off by default; attach a dump (`<run dir>/flightrec`) and the `nps5 bug-report` zip to an issue, we decode them locally (README, Flight recorder).
- **Symlinked dump folders.** `getdents`/`getdirentries` report a symlink's target type (file or folder) and hide dangling
  links, so a dump folder that is a tree of symlinks lists correctly (nps5's own translation does not build one; it
  matters for hand-assembled dumps).
- **Recompiler lowering fixes** (found by a differential fuzzer of the lifted instructions against Rosetta): `VPHMINPOSUW`
  with the destination equal to the source returned index 0, `VPERMILPD ymm, imm` selected the wrong upper lane, and
  `VRCPSS` read a clobbered source. Takes effect after the title is translated again (a fresh `scripts/run-title.sh` translation).
- `KYTY_BDA_PAGETABLE_MB=<n>` (off by default) sizes the dense BDA page table; 64 saves up to about 450 MiB of footprint on
  ASTRO BOT when the dense table is in use (its GPU addresses end at 67 GiB).
- **Pinned builds.** `components.lock` pins each component by annotated tag (`v1.1` in all three repositories) and the commit that tag must point at; `scripts/fetch-components.sh` fetches the tag and refuses it if it points anywhere else, so a moved tag cannot change what you build.
- Performance (MacBook Pro M4 Pro, MetalFX 720p default): Sky Garden (`underwater_aerial_garden`) about 17 fps (frame
  time about 59-60 ms; v1.0.3: 14.6 fps, p50 65.7 ms, one run). v1.0.3, one run each: world map 29.9 fps,
  `hoover_beach` 27.0 fps (p50 32.9 ms).
- MetalFX 720p upscaling stays the default (720p render, upscaled to the window); `NPS5_ASTRO_UPSCALING=off` gives
  native 1080p.
- Sky Garden flower-pod switch and pull bar: the "switch does not pop up / pull bar already out" report came from a
  test setup whose game folder was a tree of symlinks, so the game found no level joint animations in its directory
  listings; the directory-listing fix above resolves it, and a dump folder of real files was never affected.
- Known issue: the level-title font draws K, Y and N with flat tops, slightly different from the console; under
  investigation.

## v1.0.3 (2026-11-18)

Needs a fresh shader-cache prepare (`nps5 cache prepare`) if you prepared with a v1.0.3 candidate that had fast math on.

- Fast math is **off** (`KYTY_FAST_MATH` default 0, the v1 shaders). It is opt-in with `KYTY_FAST_MATH=1`
  (pixel and compute shaders drop the IEEE signed-zero/Inf/NaN preservation and contraction limits, so KosmicKrisp
  compiles them with Metal fast math; vertex shaders and the position math stay exact), but it gives a faint 1-frame-in-3 brightness flicker on the sky, far ridges, rocks and Astro's visor at
  the crash site, so it is not the default. A shader cache prepared without it is the normal one; with `=1` the
  shaders compile live. Making it safe per shader is planned for a later release.
- Buffer collector, selective settle (`KYTY_GC_SETTLE_SELECTIVE=1`): under memory pressure it skips buffers that still
  have readbacks in flight instead of waiting for the GPU (Sky Garden with the budget forced low: 73-75 -> 62 ms per
  frame). **Off by default in v1.0.3:** with the video memory budget forced to 4096 MB it let a flicker through at the
  top left of Astro's helmet after the crash landing (it can reuse a buffer whose readback or GPU write is still in
  flight). Known issue until the collector is reworked.
- MetalFX 720p upscaling is now the default (user decision after a playtest). Opt out with `NPS5_ASTRO_UPSCALING=off` (native 1080p) or pick `metalfx900`. The blocky squares on dust, glass and particles are gone. The game takes the
  light-tile grid of its forward-lit transparents from a 1080p table while the light culling pass sizes its grid
  from the real target; the `metalfx720`/`metalfx900` options now set `KYTY_ASTRO_TILE_GRID=auto` (grid =
  ceil(MetalFX input / 16 px)), which corrects the table. Checked at 720p on the intro cutscene dumps (logos, title
  screen, warp tunnel, ship, asteroid field): no 16x16 block pattern. `NPS5_ASTRO_UPSCALING` defaults to `metalfx720`.
  Frame rates: see "Performance" below.
- Gentler rumble on controllers that are not a DualSense (the game's haptics audio drives the two motors): the envelope
  now has a deadband, a curve and a smooth release and is scaled to half strength, where it used to reach full strength
  at half the signal (`NPS5_RUMBLE_SCALE=0.5`, `NPS5_RUMBLE_FLOOR=0.08`, `NPS5_RUMBLE_GAMMA=1.6`, `NPS5_RUMBLE_DECAY=0.8`;
  `NPS5_RUMBLE_SCALE=0` turns it off). DualSense HD haptics are unchanged.
- Tooling: a scripted pad no longer also relays the real pad's input in the Kyty host (`KYTY_PAD_RELAY_WITH_SCRIPT=1`
  restores that), and a pad script accepts `shake=<seconds>` (10 Hz accelerometer/gyro shake, at most 30 s) for motion tests.
- Fixes from the v1.0.3 review: the last-scene memory (`shader_prepare=scene`) is also written when the window is
  closed, so it no longer goes stale on a warm cache; an explicit `KYTY_ASTRO_TILE_GRID` is bounded (at most 240x135,
  the game's 2160p entry; bad values are refused) and `auto` no longer polls forever on an input above 3840 px;
  `KYTY_PAD_RELAY_WITH_SCRIPT` takes effect only with `=1`; a pad-script `shake=` at the end of a script still plays
  and ends instead of leaving its first motion sample applied.
- Performance (MacBook Pro M4 Pro, MetalFX 720p default): world map 29.9 fps (p50 33.5 ms, one 60 s run), about
  38 fps at the crash site after the landing (median of the game's own frame-rate readings over a playtest). v1.0 at native 1080p on the same Mac: world map 25.6 fps,
  `hoover_beach` 20.1 fps, Sky Garden about 13-16 fps. `NPS5_ASTRO_UPSCALING=off` gives native 1080p.
- Known issue: Astro's visor cracks can flicker now and then in the crash-landing close-up. It was there before
  v1.0.3 and is not the fast-math flicker; a fix is planned for v1.1.
- Carried over from v1.0.2 (no new change): file reads into guest memory (`readv`, `fread`) repeat when the page was
  protected again before the kernel copied (EFAULT), as `read`/`pread` already did; the world-map bus error is closed.
- Fault handling switches, off by default: `KYTY_HOSTED_RETRIED_WRITES=1` (guest write faults on GPU-owned pages take
  the side path instead of draining the command processor) and `KYTY_READ_RELAX=<n>` (served read-watched pages are not
  re-watched until the next GPU write). Together `hoover_beach` p50 45.9 -> 37.9 ms, 20.1 -> 22.9 fps (two runs each, ABBA);
  not yet validated on every scene.
- No compiles at run time on a prepared cache: a launch phase behind the loading card creates every known pipeline
  before the game starts (`KYTY_PIPELINE_REPLAY_ALL=1`, on in the preset) and builds the renderer's tile/detile
  helper pipelines (`KYTY_HELPER_PREWARM=1`); a prepare now records those helpers and waits for KosmicKrisp's
  archive writer before it ends (it used to lose the last ~30 pipelines it compiled); closing the window saves the
  driver pipeline cache first. Compile workers = logical cores - 4 (min 2, `NPS5_COMPILE_THREADS`) at utility QoS.
  The launch phase holds the game's first draw, not the window, so the card counts to X == T
  (`KYTY_PIPELINE_REPLAY_ALL_HOLD=0`: in the background). Setting **Shader preparation at launch**: all (default) or
  next scene first (`shader_prepare=all|scene`, `NPS5_SHADER_PREPARE`); recordings tag each pipeline with its scene
  and the list carries the tags (`nps5 cache merge` prints them).
  A prepare-only start shows the same card for the whole pass (`KYTY_PIPELINE_LIST_PREPARE_CARD=0`: no card), and
  `nps5 cache prepare` prints the count in the terminal; `nps5 run` uses the prepared cache of the stack by itself and,
  without one, builds the list in the launch phase behind the card (`NPS5_RUN_SHADER_CACHE=0` turns that off).
  `nps5 cache prepare` ends with two short normal starts that build the window's own helper pipelines (present /
  overlay blits, two kernels: in no list), so the player's first starts compile none of them (`--no-warm` skips them).

## Unreleased

## v1.0.2 (2026-11-18)

- Runtime: `readv` and `fread` into guest memory are repeated after an EFAULT from a page the back end protected again
  (the savedata and libc `fread` paths and the `readv` system call), as `read`, `pread` and `preadv` already were; the
  file or stream position is put back first. Unit-tested (`TestHostAccessHooks`). Runtime only: no retranslate, no
  shader-cache re-prepare.
- ASTRO BOT known issue closed: the world-map bus error (SIGBUS, about 9 % of world-map runs during development) was
  that EFAULT read race, already fixed by the read retry in v1.0.0; 0 of 50 title-to-world-map runs since.
- `docs/learnings.md`: the 2026-11-18 ASTRO BOT optimisation experiments that did not win, with reasons and leads.

## v1.0.1 (2026-11-18)

- ASTRO BOT shipped pipeline list refreshed from play testing: 1,596 pipelines (was 1,544), 893 shader permutations (was 878). References and keys only, no game code; proof record regenerated.
- v1.0.1 hotfix: loading a save no longer crashes the game depending on its content. `sceSaveDataTransferringMount` opened the game's own save memory, which the title then parsed as the other title's save (XML parser, wrong offset); it now opens only `<save root>/transfer/<titleId>/user_<id>/<dir>` read-only and returns NOT_FOUND when absent, like the console (a title id that is not letters and digits is a parameter error; read-only mounts no longer take a save icon). `APS5_SAVEDATA_TRANSFER_FALLBACK=self` restores the old behaviour. A new game still creates its save. Runtime only: no retranslate, no shader-cache re-prepare.
- In-game UI text renders again (menu captions, "PRESS ANY BUTTON", copyright): the libSceFont glyph API the game uses
  is implemented instead of returning an error.
- ASTRO BOT `upscaling` setting (`off` default, `metalfx900`, `metalfx720`): renders the scene at 900p/720p and scales
  it with Apple MetalFX (spatial) inside KosmicKrisp (patches 0021-0022). Experimental: both lower sizes showed block
  artefacts on moving objects (fixed in v1.0.3, see above), so the default stays native 1080p.
- ASTRO BOT profile: `KYTY_READ_FAULT_PUBLISHED_FRAME_BURST=48` (removes the ~340 ms `hoover_beach` stalls),
  `KYTY_OCCLUSION_QUERY_DRAW_SKIP=1` and `NPS5_VFS_DIRCACHE=1` are on.
- Flower/turtle flicker fixed: early depth/stencil tests for instrumented `GET_LOD_STATS` pixel shaders
  (`KYTY_LOD_STATS_EARLY_TESTS`, default on; needs a fresh shader-cache prepare).
- Controller: haptics (DualSense HD vibration through its audio device, rumble on other pads; `NPS5_HAPTICS=0` off)
  and motion sensors (gyro/accelerometer reach the game); the video player loops without the old flush race;
  shared log line convention (`NPS5_LOG=subsys:level`).
- `nps5 bug-report`: one zip of redacted text (trimmed log, doctor, commits, settings, versions, crash report) for an issue, with an allow-list, a printed file list and `--dry-run`. `nps5 log` reads a noisy log (condensed, rate limited, by level) and `nps5 run` prints and saves a SUMMARY block. The `[subsystem] LEVEL` line convention is in `docs/reference/logging.md`. The issue form asks for the zip.

## First public release (2026-11-17)

First publication. History of the forks: upstream history as is, then this project's work as a few squashed
commits, then the changes below as separate commits.

### Kyty back end (`nativeps5-kyty`)
- Loading card: a full-screen card ("PREPARING SHADERS X / T", "LOADING... N s") covers the opening load only: it
  stops for good at the first frame that is not fully black and never shows over a playing video (studio logo).
  Later loads show just the small bottom-left "compiling" badge; `KYTY_LOADCARD_MIDGAME=1` (off by default)
  brings the full card back after a stall of `KYTY_LOADCARD_GAP_S` (4 s). Frame dumps never change the screen.
- Two hitch switches, both off by default: `KYTY_READ_FAULT_PUBLISHED_FRAME_BURST=<n>` (per-page, per-frame
  limit for served read faults) and `KYTY_OCCLUSION_QUERY_DRAW_SKIP=1` (skip query-only draws when occlusion
  results are synthetic).
- From KytyPS5 upstream: descriptor sets are allocated one per call after a failed batch allocation (7eded28c);
  an attachment-less render area is bounded by the draw's scissors (pull request #108); fewer optional submission
  boundaries inside rendering instances and WAIT_FLIP_DONE submits only when the queue suspends (pull request #107,
  `KYTY_PASS_SUBMIT_DEFER`, default on: world map p50 37.0 -> 36.0 ms, a level 42.1 -> 41.1 ms in paired runs).

### Runtime and translator (`nativeps5-recomp`)
- Lifter: 32-bit SHLD/SHRD by a CL count of 0 zero-extends the destination (PS4Recomp 27e12b0).
- VFS: optional per-directory listing cache for case-insensitive lookups (`NPS5_VFS_DIRCACHE=1`, default off).
- Crash reports always finish: a second thread that fails while a crash is being reported (typically an abort
  during library teardown) waits for the report instead of ending the process as a "recursive crash"; the run
  bundle's summary and manifest are written before teardown starts and a failure during teardown afterwards is
  a plain exit 1; the alternate signal stacks are guard-paged mappings (256 KiB per thread, 512 KiB main) so a
  crash on top of a running fault handler no longer overflows them; the pc map dump has its own time bound.
- Frame-rate block (`NPS5_FRAMERATE_BLOCK`): frozen while a video plays and while a level loads, longer average
  and a 5 % / 1 s hysteresis (`NPS5_FRAMERATE_LEGACY=1` = the old behaviour).
- Video (sceAvPlayer): frames are shown by their timestamps in every sync mode (a title that sets "no sync" played
  its clip as fast as it decoded), late frames are skipped, the last fetched buffers are kept away from the decoder
  while the game still copies them, 4 decode threads, a looping clip does not wait for its old timestamps
  (`NPS5_AVPLAYER_SYNC_LEGACY=1` = the old behaviour).
- Review fixes: only the thread that reports a crash arms the process alarm (a second failing thread cut the pc
  map dump's own bound short); the frame-rate tuning switches (`NPS5_FRAMERATE_EMA`, `_HYST_PCT`, `_HYST_MS`,
  `_WARM`) are range-checked; the directory listing cache frees an oversized listing.
- The check list also runs the host access hook test (a file read into guest memory is repeated when a watched
  page was closed again before the kernel copied; without it ASTRO BOT's first hub crashed while loading).
- Review fixes (APR command buffers, raw host writes refused, crash reports without home paths, patch points bound
  to the build they name, seam fences) and the pak scan without a stat per file, already in the base commits.

### Host libraries (`nativeps5-anyps5`)
- From AnyPS5 upstream: six macOS host fixes (errno across the first runtime_error, FreeType symbols hidden,
  terminate handler, pipes without pipe2, compact unwind cursor info, no reconnect after a dropped connection).
- `sceAudioPropagationSourceCalculateAudioPaths` succeeds with zero paths (a game stopped on 0x8A700001).

### This repository
- `nps5 run --play`: a session for a person at the keyboard (sound on, no early stop by the watcher, up to two
  hours); every other safety rule stays. Plain `nps5 run` remains the short, silent test run.
- KosmicKrisp patch series 0001-0020 (review fixes 0016-0019, persistent library cache 0020); `nps5 cache
  prepare` is two-pass so the pipeline archive is keyed on the offline-built libraries.
- `scripts/check.sh` reads git objects, checks each commit of a range, closes the evasions a review found.
- Offline tool READMEs use the public paths; local tool data lives in the git-ignored `work/`.
