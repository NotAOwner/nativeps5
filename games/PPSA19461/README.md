# SHINOBI: Art of Vengeance (`PPSA19461`)

Game note. No game data is here and none is accepted; you need your own dump ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
**Status (v1.5.2): preview (bring-up).** The game boots, saves and plays its stages with a controller; not every stage has been
played through, and the known issues below are open.

- **Version:** 01.200.000 (eboot Build ID `168c43855e1eb1df`, canonical `de245a0a0346bf93`). Every dump form of that version works
  the same: its folder or its `.pkg`, with a SELF, fake-signed SELF or ELF eboot ([titles/README.md](../../titles/README.md)).
- **Back end:** `kyty` (KytyPS5's renderer on KosmicKrisp). Unity PS5 player with IL2CPP (the C# game code is a translated companion
  module) and Wwise audio; the same engine family as [PPSA28997](../PPSA28997/README.md).
- **Frame pacing:** a 60 fps frame pacer is on by default (`KYTY_PACER=60`: 59.4 fps average, p99 19.5 ms). Uncapped
  (`--env KYTY_PACER=0`) the game runs at about 150 fps on an M5 Pro, but then the run between levels and the loading animations are too fast.
- **Shader list:** [pipelines.kyplst](pipelines.kyplst) (hashes and keys only, no game code): 194 shaders, 198 permutations, 177
  pipelines, from automated starts of every stage in the package and a play session. The shaders themselves live in the game's compressed Unity
  bundles; `nps5 build` unpacks the listed ones from your own files into a local store (seconds; it never leaves your Mac; off:
  `NPS5_UNITY_CODESTORE=0`). Run `scripts/nps5 cache prepare PPSA19461` once after `nps5 build`.
- **Add-ons:** the game's add-on packages work when they are in a `DLC` folder beside the game at `nps5 build` (see the main
  [README](../../README.md)); the one checked is an unlock (bonus coins), its content is already in the game.
- **Memory:** peak footprint 6.5-7.7 GB; the guard stays at 17408 MiB on 24 GB Macs, smaller Macs keep their own limit. Not run on a 16 GB Mac.
- **Profile files:** [game.tsv](game.tsv) (every word with its reason), [promotions.tsv](promotions.tsv) (the register),
  [scenes.tsv](scenes.tsv) and [pad/](pad) (scripted test routes: input timings only).

## Measured (M5 Pro 16-core GPU, 24 GB, 2026-12-10)

| What | Result | Setup |
|---|---|---|
| First stage, uncapped | 150 fps average, p50 7.2 ms, p99 10.6 ms; peak footprint 6.5 GB | scripted route, 13 runs without a fault |
| First stage at the 60 fps pacer | 59.4 fps average, p50 16.66 ms, p99 19.5 ms | one run |
| `nps5 cache prepare`, empty cache | 362 s; 347 pipelines built (177 of the list and their 170 second forms), 0 failed | shader texts mostly reused from earlier sessions on that Mac |
| Stage starts 2, 3, 5, 8, 9, 12 after that prepare | 0 shaders, Metal libraries or pipelines compiled while playing | one run each |

## Set it up

1. `scripts/nps5 build "<your dump: its folder or its .pkg>" -o "$NPS5_SCRATCH/apps" -j 4`
2. `cp titles/example.env titles/PPSA19461.env` and set `BIN` (the program `nps5 build` printed), `GAME` (your dump) and `GPU=kyty`.
3. `scripts/nps5 cache prepare PPSA19461`
4. `scripts/nps5 run PPSA19461 --play`, or start the `.app` `nps5 build` made.

The start has a warm-up window that closes by itself: it is not a crash.

## What the profile needs and why

All of these are **off for every other title** unless its own profile names them.

| Setting | Why |
|---|---|
| Unity engine words (`NPS5_VQ_RESERVED_UNCOMMITTED`, `NPS5_PRX_ENTRY_ARGS`, `NPS5_UMTX_OP`, `NPS5_PTHREAD_ATTR_REAL`, `NPS5_AVPLAYER_UNITY`, `NPS5_ACM_CONTEXT_OK`, `NPS5_NET_SOCKOPT_MAP`, `NPS5_SAVEDATA_PREPARE_RW`, `NPS5_KYTY_PROGRESS_VERDICT`, `NPS5_VFS_DEVLOG`, `NPS5_UNRESOLVED_RET0`) | as [PPSA28997](../PPSA28997/README.md#what-the-profile-needs-and-why) |
| `NPS5_NP_WEBAPI_INIT_OK=1` | the offline `CppWebApi::Common::initialize` stub returned NOT_SIGNED_IN and the boot stayed on a black loop |
| `NPS5_AJM_INIT_ANY_RESERVED=1`, `NPS5_AJM_OPUS=1`, `NPS5_HLE2612=1` | the sound engine decodes its Opus banks through AJM; without these words it shut AJM down at the start |
| `NPS5_AO2_PUSH_ROOM=1` | the sound engine renders only after an audio push returns; without it the music advanced only while a button was pressed |
| `NPS5_ULT=1` | the game's user-level-thread mutexes lock (before, the calls answered 0 without locking) |
| `KYTY_PIPELINE_LIST_TWINS=1`, `KYTY_JOURNAL_GENERATED_STAGES=1`, `KYTY_PIPELINE_JOURNAL_STAGES=4` | the prepare builds every form a listed pipeline takes in play |

## Known issues

- Later parts of the stages may compile a few pipelines on a first visit (short stutters); `nps5 cache heal` after a session keeps the next start clean.
- One of 33 automated runs ended with a fault at 62 s (stage 3) and did not repeat; the mutex fix above is newer than that run.
- The boss rush, the arcade mode and the rifts were not reached. Add-ons that bring their own stages are not supported.
- Online features answer "nothing here".
- Checked on an M5 Pro and an M4 Pro; other Macs untested.
