# SHINOBI: Art of Vengeance (`PPSA19461`)

Game note. No game data is here and none is accepted; you need your own dump ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
**Bring-up, experimental: not a supported title.** DRAFT (2026-12-10, pass 1): every statement below is from bring-up runs on one
machine and may change.

- **Version:** 01.200.000, eboot Build ID `168c43855e1eb1df` (canonical `de245a0a0346bf93`); the package is about 9.6 GB. Every dump form of
  that version works the same: its folder or its `.pkg` ([titles/README.md](../../titles/README.md)); `nps5 build <your .pkg>` makes the
  game folder once and reads the rest of the package in place.
- **Engine and graphics:** Unity PS5 player with IL2CPP: `eboot.bin` is the player, the C# game code is the companion module
  `Il2CppUserAssemblies.prx`, with `PS5Util.prx` and plugin modules (PSN, CommonDialog, SaveData, AkSoundEngine (Wwise), MasteringSuite,
  Burst). Content is in Addressables asset bundles. AGC graphics through the Kyty route. Same engine family as
  [PPSA28997](../PPSA28997/README.md); the Unity engine profile applies.
- **Back end:** `kyty`. No `patches.py`, no pipeline list yet (shaders compile while you play; a per-player journal cache warms later starts).
- **Profile files:** [game.tsv](game.tsv), [scenes.tsv](scenes.tsv) and the pad scripts in [pad/](pad) (input timings only). The translator profile is
  `profiles/PPSA19461.json` of `nativeps5-recomp` (`"base": "unity-ps5"`; `-allow-unsupported -cet-nop -mwaitx-pause`); `nps5 run` starts the
  program directly, so `game.tsv` repeats the engine profile's words.
- **Status (2026-12-10, M5 Pro 24 GB, v1.5.1 stack + the bring-up branches):** boots and plays. The photosensitivity warning, the
  publisher and studio logos, the title screen, the main menu, the save-slot screen, a new game, the story cinematic and the first stage
  (Oboro village: running, sword attacks, jumps, dialogue boxes, the double-jump tutorial) render correctly in the frame dumps. Seven
  170 s runs in a row without a fault. Uncapped: **150 fps average, p50 7.2 ms, p99 10.6 ms** in the first stage (the GPU is the limit);
  **peak footprint 6.5 GB**. With a saved game the start reaches gameplay in about 45 s. Audio: the Wwise engine decodes its Opus banks
  through AJM and the mixed output carries sound throughout a run (checked from a WAV dump of the output, not by ear). Not verified: a
  real-controller session, anything after the first part of stage 1.

## Set it up (bring-up)

1. `nps5 build <your .pkg> -o <apps dir>` (about 4 minutes on an M5 Pro; about 215,000 functions). A translator older than the
   PSADBW/PEXTRW MMX lowering (recomp `nps5-one-recomp-ppsa19461`) stops the game on the first stage load (unsupported instruction).
2. `titles/PPSA19461.env` from `titles/example.env`: `BIN`, `GAME` (your `.pkg` or folder), `GPU=kyty`.
3. `nps5 run PPSA19461 --play` to play; unattended routes: `--scene play` (Cross taps through the start screens and menus) and
   `--scene ingame2` (menus, the save slot, then run right with jumps and attacks).

## What the profile needs and why

All of these are **off for every other title** (the gating rule: a game- or engine-specific runtime change is behind a profile or env switch,
default off).

| Setting | Why |
|---|---|
| Unity engine words (`NPS5_VQ_RESERVED_UNCOMMITTED`, `NPS5_PRX_ENTRY_ARGS`, `NPS5_UMTX_OP`, `NPS5_PTHREAD_ATTR_REAL`, `NPS5_AVPLAYER_UNITY`, `NPS5_ACM_CONTEXT_OK`, `NPS5_NET_SOCKOPT_MAP`, `NPS5_SAVEDATA_PREPARE_RW`, `NPS5_KYTY_PROGRESS_VERDICT`, `NPS5_VFS_DEVLOG`, `NPS5_UNRESOLVED_RET0`) | as [PPSA28997](../PPSA28997/README.md#what-the-profile-needs-and-why) |
| `NPS5_NP_WEBAPI_INIT_OK=1` | the offline `CppWebApi::Common::initialize` stub returned NOT_SIGNED_IN (0x80552907) and the boot stayed on a black loop; with it the warning, logos, title and menu come up |
| `NPS5_AJM_INIT_ANY_RESERVED=1`, `NPS5_AJM_OPUS=1`, `NPS5_HLE2612=1` | Wwise calls `sceAjmInitialize` with a nonzero first argument, registers AJM codec 24 (Opus) and builds its decode batches with the PS5 batch builders; without them the sound engine finalized AJM at start. With them: codecs 1/24/14, the AudioOut2 context and an 8-channel port, Opus decodes with 0 errors (the [PPSA34056](../PPSA34056/README.md) audio set) |
| `NPS5_SELF_MEM_LIMIT_MB=17408` | the footprint guard at the project default; never raised (the title peaks at about 6.5 GB) |

## Translator fix found on this game

- `PSADBW mm, mm/m64` and `PEXTRW r32, mm, imm8` (SSE instructions on MMX registers): lowered as unsupported stubs before; the eboot has 48 + 1
  such sites and reaches one on the first stage load. Generic lifter fix with an execution test against the x86 reference.

## Frame rate

Uncapped by default (as PPSA28997): about 150 fps on an M5 Pro with the GPU busy all the time. `--env KYTY_PACER=60` holds an even
60 fps (59.4 fps average, p99 19.5 ms, frame interval deviation 0.14 ms, no missed frames) at the same game speed, unlike `KYTY_FPS_LIMIT` on
PPSA28997 (which collapsed to 19 fps). Not the default yet.

## Shader cache

`cache kind=journal` (as PPSA28997): one per-player cache folder that every start replays; the second start of a route compiles nothing
live. There is no shipped list: the shaders live inside the game's asset bundles, which are block-compressed, so the list's static scan
cannot locate their code in the game files.

## Known issues / open

- Online features: about 1,500 unresolved `sce::Np::CppWebApi` imports from `PSN.prx` (`NPS5_UNRESOLVED_RET0`); a few `sceUlt` (user-level
  thread) mutex and runtime calls also answer 0 (about ten calls per start).
- The story cinematic before the first stage is not skipped by Cross or Options (dialogue says "Hold Circle to skip").
- Scripted play: `--scene ingame5` gets past the stage-1 double-jump tutorial (the jump needs the button held about 450-600 ms, "Hold X to
  jump higher", then a second press in the air), through the combo-tutorial card and into the next scene (a short cutscene with
  dialogue), 150 s into the run. Input scripts must keep presses over about 150 ms (the game polls its input, as the menus do).
- Not checked: a real controller, audio by ear, anything after the stage-1 cutscene.

## Play it (laptop)

`nps5 build <your .pkg> -o <apps dir>` once, `titles/PPSA19461.env` (BIN, GAME, GPU=kyty, KK, LIBS, KYTY_LIB, PKGFSD, WORKDIR, USERDATA), then
`nps5 run PPSA19461 --play` (sound and rumble on; add `NPS5_WINDOW_SCREEN=main` to pick the main display). The game's start has a warm-up
window that closes by itself: it is not a crash. A first start compiles shaders live for a short while; the per-player cache makes later starts warm.
