# Rayman Legends Retold (`PPSA34056`)

Game note. No game data is here and none is accepted; you need your own dump ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
**Status (v1.5.1): preview (bring-up).** The intro movies, the warning and logo screens, the title, the menus, saves and the levels
run with the Kyty back end; not every level has been played through, and the known issues below are open.

- **Version:** 01.000.000. Every dump form of that version works the same: its folder or its `.pkg`, with a SELF, fake-signed SELF or
  ELF eboot ([titles/README.md](../../titles/README.md)).
- **Back end:** `kyty` (KytyPS5's renderer on KosmicKrisp). Snowdrop engine, AGC graphics.
- **Picture:** the profile starts the game with two of its own options: `-noraytracing` (no ray tracing: the BVH build and the
  ray-traced lighting and shadow passes are not run; the profile fills the GI and fog inputs those passes would write) and `-1080p`
  (1920x1080 output, the game's own internal resolution for it). Fog (v1.5.1): without ray tracing the game leaves its fog injection
  pass out of the scattering request; the runtime puts it back (`NPS5_RY_FOG_INJECT`, a rule of four define names that is checked
  against this build before it applies), so each level gets the game's own fog colour; level 1 costs about 2.5 ms per frame of GPU
  time and about 1 ms per frame of wall time (inside run-to-run noise; the 30 fps pacer keeps 30 fps there).
- **Frame pacing:** a 30 fps frame pacer is on by default (`KYTY_PACER=30`): on an M4 Pro 96-98 % of the frames land on 33.3 +-2 ms
  and the game runs at real time (speed 1.00). `--env KYTY_PACER=0` runs uncapped.
- **Game speed:** the game's tick scheduler runs fixed 1/60 s ticks but clamps the frame time to 2/60 s, so below 30 fps it ran slower
  than real time; the profile raises the clamp to 4/60 s (`NPS5_TICK_MAXDT`, applied only after the scheduler object's vtable and mode
  match this build; the tick itself stays 1/60 s).
- **Shader list:** [pipelines.kyplst](pipelines.kyplst) (hashes and keys only, no game code): 3,153 shaders, 3,737 permutations,
  2,492 pipelines from automated starts of 78 levels and play sessions. Run `scripts/nps5 cache prepare PPSA34056` once after
  `nps5 build` (and after every update of nativeps5 that changes the Kyty code generation). The driver cache cap is 3072 MiB with a
  replay limit of 2688 MiB (the list's cache is about 1.75 GB).
- **Movies and audio:** the movies (VP9) decode in the VideoToolbox hardware decoder (`NPS5_RY_VP9_HOST=vt`), their Opus audio through
  libopus (`NPS5_AJM_OPUS=1`). Audio in a played session is not checked yet.
- **Memory:** the profile keeps the footprint guard at 18432 MiB on 24 GB Macs and up (raised once by the owner from 17408; never
  raised further); a 16 GB Mac is untested.
- **Profile files:** [game.tsv](game.tsv) (every word with its reason and evidence), [promotions.tsv](promotions.tsv) (the register:
  each word's verdict, evidence and state).

## Measured (M4 Pro 20-core GPU, 24 GB)

| What | Result | Setup |
|---|---|---|
| Level 1, walking, uncapped (`KYTY_PACER=0`) | 27.1-27.2 ms per frame (about 37 fps), p99 40.7-42.6 ms, game speed 1.000, 0 shaders compiled while playing, footprint 13.8 GB | test rig = the profile's words with its own prepared cache (v1.5.1 RC check T4, 2026-12-09, one run, two 45 s windows) |
| Level 1 with the fog injection (v1.5.1 default), uncapped | A-B-A: 28.90 / 29.03 and 28.04 / 27.87 ms per frame without, 29.51 / 29.43 with (GPU +2.4-2.6 ms per frame), game speed 1.00 | test rig, 2026-12-09, one run each, two windows |
| Level 1 at the 30 fps pacer | 96-98 % of frames on 33.3 +-2 ms, frame-time judder RMS 2.5 / 1.2 ms (11 / 7.8 ms without the pacer), game speed 1.000 | test rig, 2026-12-09 |

## Set it up

1. `scripts/nps5 build "<your dump: its folder or its .pkg>" -o "$NPS5_SCRATCH/apps" -j 4`
2. `cp titles/example.env titles/PPSA34056.env` and set `BIN` (the program `nps5 build` printed), `GAME` (your dump) and `GPU=kyty`.
3. `scripts/nps5 cache prepare PPSA34056`
4. `scripts/nps5 run PPSA34056 --play`, or start the `.app` `nps5 build` made.

## Known issues

- Level 1: a mushroom in the background can flicker between bright and dark (partly fixed: `KYTY_STENCIL_WRITE_PARTIAL`; the full fix
  costs too much frame time so far).
- On the first load of some levels a character's geometry can stretch for one frame (gone after a respawn).
- One level shows the far background clouds missing for two frames now and then; it looks like the game's own event, not proven.
- Some levels are 20-35 % darker than on the console: the ambient light the ray-traced passes would add is missing (`-noraytracing`).
- No ray tracing (see Picture).
- A crash (a guest write the host protection refused) was seen once in one level; under investigation
  (`--env NPS5_KYTY_WATCH_REPAIR=1` repairs and reports that state; off by default).
- Measured on an M4 Pro only; other Macs untested.
