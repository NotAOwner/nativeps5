# Astro's Playroom (`PPSA01325`)

Game note. No game data is here and none is accepted; you need your own dump ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
**Status (v1.4.7; level start v1.4.8): preview.** Contributed by AsynchronousAI (nativeps5 pull requests #5 and #8, nativeps5-recomp #3 and #6,
nativeps5-kyty #3), reviewed and folded into v1.4.7.

- **Version:** 01.905.000. Every dump form of that version works the same: its folder or its `.pkg`, with a SELF, fake-signed SELF or
  ELF eboot ([titles/README.md](../../titles/README.md)).
- **Back end:** `kyty` (KytyPS5's renderer on KosmicKrisp).
- **What runs:** the opening, the DualSense tour (touch pad included) and the hub (CPU Plaza). A level starts directly with
  `nps5 run PPSA01325 --scene level:<name>` (for example `level:jetpack_mini_12_main`; the profile's `levelargs/args.txt` is the game's
  debug launch line: `-room pri` and `-lvl`, no `-sequence`). Use a copy of your save: the run writes it back. The start shows the
  start area only; the shaders of that part are in the warm list (v1.4.8).
- **Render size:** the macOS Graphics menu (and the recomp profile) offers native 4K, 1440p, 1080p and 720p, and three MetalFX
  options that draw the scene at 1440p, 1080p or 720p and upscale it to 4K with the MetalFX spatial scaler. The game's own final
  colour pass and the HUD stay at full size. Since v1.5.1 the default is MetalFX from 1440p (was native 4K): with ray tracing on,
  PlayStation Labo took 44.0 ms per frame at native 4K (75 % game speed) and takes 25.3 ms at the new default (100 %); M5 Pro,
  one run each, 2026-12-09.
- **Touch pad:** a DualSense touch pad works. Without one, a left-button drag in the game window is one finger on the touch pad and a
  click is a short touch (`NPS5_MOUSE_TOUCHPAD=0` turns it off).
- **Shader list:** [pipelines.kyplst](pipelines.kyplst) (hashes and keys only, no game code). It is KytyPS5's upstream pipeline list
  for this title (by Jetsku), converted to our bindings, merged with what a session to the hub compiled. Run
  `scripts/nps5 cache prepare PPSA01325` once after `nps5 build`.
- **Memory:** the profile keeps the 17408 MiB footprint guard on 24 GB Macs and up; a 16 GB Mac is untested.
- **Frame rate:** not measured; no claim.
- **Level names:** the name after `level:` is one level folder name (letters, digits, `_ . -`); anything else is refused. The game
  does not check it: a name it does not know leaves you in the hub.
- **Cheats (v1.4.8, opt-in, off by default):** `--env KYTY_SCENE_KEYS=1 --env NPS5_CHEAT_KEYS=1`, then 0 = infinite jumps (always the
  double jump, so holding Cross climbs) and - = invincible, or start with `NPS5_PLAYROOM_CHEAT_JUMP=1` / `NPS5_PLAYROOM_GODMODE=1`
  (if a fight or the game does not move on, switch invincible off with - and try again; see docs/keyboard.md)
  ([keyboard.md](../../docs/keyboard.md#opt-in-number-keys-all-off-by-default)). Single player; falls may still send you back.
- **Physics (v1.4.8):** the profile clamps three per-frame object updates (a plant, the grass mover, the fan lift) to 1/60 s.
  `--env NPS5_PHYS_LIVE_KEY=1` makes Shift+9 switch these clamps on and off in game (the message shows the state), for comparing.
- **Ray tracing (PlayStation Labo; contributed by AsynchronousAI, nativeps5 #10 and nativeps5-kyty #5):** Labo's lighting
  comes from a ray tracing compute kernel (a software BVH walk). Run as the game's own loop it spins up to the loop cap, so
  `KYTY_RT_BUDGET_GUARD` skips those dispatches: the lighting is black and about once in 10 s a frame takes 0.7-0.9 s. The
  profile sets `KYTY_RT_HW=1`: the kernel traces with Metal ray queries (KosmicKrisp patch 0052, M3 and later). It needs a
  Kyty with nativeps5-kyty #5 (the matcher for Playroom's wave32 traversal, and the TLAS pages made resident before the
  page table is built: without a cached buffer they read as zeros and every lane fell back to the spinning loop). Measured
  on an M5 Pro (box 3, Labo started with the script below, one run per side, 2026-12-06 and 2026-12-09): with it the
  lighting and shadows are correct and the hitches are gone (no frame over 100 ms), but a frame takes 44-45 ms (22.4-22.6
  fps), so the game runs at 74-75 % of its speed (frames over 33.3 ms slow the game clock); without it 27.9-32.7 fps, black,
  90-92 % game speed. On by default (decided 2026-12-09: the correct picture is worth the speed). The ray tracing pipelines
  are built at start-up (Kyty `KYTY_RT_HW_PREWARM`), so after `nps5 cache prepare` the first Labo frame compiles nothing
  (box 3, 2026-12-09, fresh prepare then Labo: 0 shaders, 0 Metal libraries, 0 pipelines in play, against 6 libraries and 6
  pipelines, about 0.5 s, before; 22.7 fps, lit). On M1/M2, or with `KK_RAYTRACING=0`, `KYTY_RT_HW` turns itself off and the
  guard runs as before (the word still re-keys the shader cache: prepare again after changing it). Start in Labo without a save:
  `scripts/playroom-start-level.sh ps_labo_00`.
- **Profile files:** [game.tsv](game.tsv), [scenes.tsv](scenes.tsv), [promotions.tsv](promotions.tsv).

## Set it up

1. `scripts/nps5 build "<your dump: its folder or its .pkg>" -o "$NPS5_SCRATCH/apps" -j 4`
2. `cp titles/example.env titles/PPSA01325.env` and set `BIN` (the program `nps5 build` printed), `GAME` (your dump) and `GPU=kyty`.
3. `scripts/nps5 cache prepare PPSA01325`
4. `scripts/nps5 run PPSA01325 --play`, or start the `.app` `nps5 build` made.

## Known issues

- Only the start area of each level was walked for the warm list: expect short stutters later in a level on a first visit.
- The picture has not been compared with the console beyond the hub; report anything that looks wrong with `nps5 bug-report`.
