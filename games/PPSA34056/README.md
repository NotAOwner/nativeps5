# Rayman Legends Retold (`PPSA34056`)

Game note. No game data is here and none is accepted; you need your own dump ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
**Status (v1.5.2): preview (bring-up).** The intro movies, the warning and logo screens, the title, the menus, saves and the levels
run with the Kyty back end; not every level has been played through, and the known issues below are open.

- **Version:** 01.000.000. Every dump form of that version works the same: its folder or its `.pkg`, with a SELF, fake-signed SELF or
  ELF eboot ([titles/README.md](../../titles/README.md)).
  Two builds of 01.000.000 are known and both are supported: the release package (build `d12f8848fdbf6210`, canonical
  `1df437974d0217fa`) and a re-packaged package whose eboot the packager patched for older firmware (build `d3600f63105125bb`,
  canonical `f0e0a60e91124d7c`). The two have the same code layout and the same data files, so every setting below applies to both.
- **Back end:** `kyty` (KytyPS5's renderer on KosmicKrisp). Snowdrop engine, AGC graphics.
- **Picture:** the profile starts the game with two of its own options: `-noraytracing` (no ray tracing: the BVH build and the
  ray-traced lighting and shadow passes are not run; the profile fills the GI and fog inputs those passes would write) and `-1080p`
  (1920x1080 output, the game's own internal resolution for it). Fog (v1.5.1): without ray tracing the game leaves its fog injection
  pass out of the scattering request; the runtime puts it back (`NPS5_RY_FOG_INJECT`, a rule of four define names that is checked
  against this build before it applies), so each level gets the game's own fog colour; level 1 costs about 2.5 ms per frame of GPU
  time and about 1 ms per frame of wall time (inside run-to-run noise; the 30 fps pacer keeps 30 fps there).
- **Upscaling and sharpening (v1.5.1 default):** the game's own FSR 3.0 pass is replaced by MetalFX temporal (`KYTY_METALFX=temporal`,
  `KYTY_METALFX_UE=fsr30`, the pass's slots are named in `KYTY_METALFX_UE_ROLES`) followed by a contrast-adaptive sharpen
  (`KYTY_SHARPEN=cas:0.4`); in a USER look at level 1 it looked good, and rymfxcas measured about 2.8 ms less GPU time per frame than
  FSR 3.0 at the same picture (one arm). Off: `--env KYTY_METALFX=off --env KYTY_METALFX_UE=off --env KYTY_SHARPEN=0`.
  v1.5.2: when the pass also writes its picture into a second image (the invaded Enchanted Forest), MetalFX fills both; before, that
  level was black.
- **Two picture fixes (v1.5.1):** `KYTY_TEXCACHE_FORMAT_SEPARATE=1` (an image written in another numeric format than the cached one at
  the same address gets its own image: the church level strobe is greatly reduced; before, every frame of one of two per-frame colour sets was black) and
  `KYTY_STENCIL_SAME_PLANE=1` (a stencil plane's second record follows its holder: the level-1 mushrooms and the character no longer
  flicker; a playtest of the release candidate: "mushrooms look fixed, Rayman fine too, the enemy fine").
- **Landing dust and puffs (v1.5.2):** without ray tracing the particle programs read their light from the engine's black placeholder
  texture, so dust and puffs came out black; `KYTY_PS_INPUT_STANDIN` gives 24 listed bindings a neutral light value instead, only where
  that placeholder is bound (`KYTY_PS_INPUT_STANDIN_ONLY`; the address was recorded on one Mac, an M4 Pro with 24 GB: if dust is still
  black on yours, please report it). Off: `--env KYTY_PS_INPUT_STANDIN=`.
- **Frame pacing:** a 30 fps frame pacer is on by default (`KYTY_PACER=30`): on an M4 Pro 96-98 % of the frames land on 33.3 +-2 ms
  and the game runs at real time (speed 1.00). `--env KYTY_PACER=0` runs uncapped.
- **Game speed:** the game's tick scheduler runs fixed 1/60 s ticks but clamps the frame time to 2/60 s, so below 30 fps it ran slower
  than real time; the profile raises the clamp to 4/60 s (`NPS5_TICK_MAXDT`, applied only after the scheduler object's vtable and mode
  match this build; the tick itself stays 1/60 s).
- **Shader list:** [pipelines.kyplst](pipelines.kyplst) (hashes and keys only, no game code): 3,207 shaders, 3,812 permutations,
  2,771 pipelines from automated starts of 78 levels and play sessions (v1.5.2: 1 permutation and 4 pipelines of the invaded Enchanted Forest, drawn since its fix; 2 shaders, 3 permutations and 27 pipelines of the depth targets bound by the light-bar fix and of a shader kept in a data file). Run `scripts/nps5 cache prepare PPSA34056` once after
  `nps5 build` (and after every update of nativeps5 that changes the Kyty code generation). The driver cache cap is 3072 MiB with a
  replay limit of 2688 MiB (the list's cache is about 1.75 GB).
- **Movies and audio:** the movies (VP9) decode in the VideoToolbox hardware decoder (`NPS5_RY_VP9_HOST=vt`), their Opus audio through
  libopus (`NPS5_AJM_OPUS=1`). Audio in a played session is not checked yet.
- **Memory:** the profile keeps the footprint guard at 18432 MiB on 24 GB Macs and up (raised once by the owner from 17408; never
  raised further); a 16 GB Mac is untested.
- **Profile files:** [game.tsv](game.tsv) (every word with its reason and evidence), [promotions.tsv](promotions.tsv) (the register:
  each word's verdict, evidence and state).

## Measured (M4 Pro 20-core GPU, 24 GB; the player path = `nps5 build` app + `nps5 cache prepare` + the profile, 2026-12-09)

| What | Result | Setup |
|---|---|---|
| Level 1 walk at the default 30 fps pacer (release candidate with MetalFX + CAS) | 70-115 s: 33.62 ms per frame, p50 33.3, p99 42.1, GPU 23.6 ms per frame, game speed 0.997; 115-160 s: 33.46 ms, p99 37.1, GPU 23.5 ms, game speed 0.999; 0 shaders, Metal libraries or pipelines compiled while playing; footprint 16.2 GB | v1.5.1 final library, 170 s run, one run; the first 30 s of a run hold the level load (12 of 4672 frames over 100 ms, longest 2.3 s) |
| The same, before MetalFX + CAS (earlier library of the release candidate) | 70-115 s: 33.81 ms per frame, p99 34.7, GPU 27.9 ms per frame, game speed 0.944 | one run; GPU time per frame fell by 4.3 ms between the two builds (the later one adds MetalFX + CAS and the two picture fixes) |
| Clouds level (FLM9), default pacer, earlier library | 33.53 / 33.33 ms per frame (windows 70-115 / 115-160 s), p99 36.9 / 33.4, GPU 22.5 / 21.6 ms | one run each; before MetalFX + CAS |
| Fog level (OMX1 Shields up and down), default pacer, earlier library | 34.41 / 33.85 ms per frame, GPU 33.7 / 33.4 ms (the 30 fps budget is 33.3), game speed 0.999 / 1.000 | one run, before MetalFX + CAS; GPU-bound at the limit |
| Cold `nps5 cache prepare` | 965 s (16 min), peak footprint 17.0 GB of the 18.4 GB guard, cache 3.04 GB (0.62 GB after compression) | first prepare of the release candidate on the 3,116-shader list |
| Warm re-prepare on the 3,205-shader list | 3,808 of 3,808 shaders, 2,727 graphics pipelines built, 0 failed | same Mac |

The level runs with a stack-sampling hook inside the run showed hitches while the hook ran; those windows are not quoted.

## Set it up

1. `scripts/nps5 build "<your dump: its folder or its .pkg>" -o "$NPS5_SCRATCH/apps" -j 4`
2. `cp titles/example.env titles/PPSA34056.env` and set `BIN` (the program `nps5 build` printed), `GAME` (your dump) and `GPU=kyty`.
3. `scripts/nps5 cache prepare PPSA34056`
4. `scripts/nps5 run PPSA34056 --play`, or start the `.app` `nps5 build` made.

## Known issues

- On the first load of some levels a character's geometry can stretch for one frame (gone after a respawn); a fix (first touch of the
  vertex heap, `KYTY_DMA_PREFAULT_*`) is in progress and stays off in this release.
- The church level may still strobe at times: greatly reduced since v1.5.1, not proven gone. Skip that level if flashing lights are a problem for you.
- The pink and white flash of a defeated enemy is missing (for the black landing dust and puffs of v1.5.1 see Landing dust above).
- Two short hitches in the intro movies on the first start after a cache build.
- Some levels are 20-35 % darker than on the console: the ambient light the ray-traced passes would add is missing (`-noraytracing`).
- Fog levels such as OMX1 (Shields up and down) run at about 30 fps or just below on an M4 Pro (GPU-bound, see Measured).
- One level shows the far background clouds missing for two frames now and then; it looks like the game's own event, not proven.
- No ray tracing (see Picture).
- A crash (a guest write the host protection refused) was seen once in one level; under investigation
  (`--env NPS5_KYTY_WATCH_REPAIR=1` repairs and reports that state; off by default).
- Measured on an M4 Pro only; other Macs untested.
