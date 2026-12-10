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
- **Profile files:** [game.tsv](game.tsv), [scenes.tsv](scenes.tsv), [pad/cross3s.vpad](pad/cross3s.vpad). The translator profile is
  `profiles/PPSA19461.json` of `nativeps5-recomp` (`"base": "unity-ps5"`; `-allow-unsupported -cet-nop -mwaitx-pause`); `nps5 run` starts the
  program directly, so `game.tsv` repeats the engine profile's words.
- **Status (2026-12-10, M5 Pro 24 GB, v1.5.1 stack + the bring-up branch):** boots; the photosensitivity warning, the publisher and studio logos,
  the title screen ("Press any button") and the main menu (Play / Settings / Extras) render correctly; the save-slot screen works and a save is
  created; Play loads the first stage. See work/bringup/ppsa19461.md (local) for the run log.

## Set it up (bring-up)

1. `nps5 build <your .pkg> -o <apps dir>` (about 4 minutes on an M5 Pro; about 215,000 functions). A translator older than the
   PSADBW/PEXTRW MMX lowering (recomp `nps5-one-recomp-ppsa19461`) stops the game on the first stage load (unsupported instruction).
2. `titles/PPSA19461.env` from `titles/example.env`: `BIN`, `GAME` (your `.pkg` or folder), `GPU=kyty`.
3. `nps5 run PPSA19461 --scene play` (Cross taps: press-start screens and menus).

## What the profile needs and why

All of these are **off for every other title** (the gating rule: a game- or engine-specific runtime change is behind a profile or env switch,
default off).

| Setting | Why |
|---|---|
| Unity engine words (`NPS5_VQ_RESERVED_UNCOMMITTED`, `NPS5_PRX_ENTRY_ARGS`, `NPS5_UMTX_OP`, `NPS5_PTHREAD_ATTR_REAL`, `NPS5_AVPLAYER_UNITY`, `NPS5_ACM_CONTEXT_OK`, `NPS5_NET_SOCKOPT_MAP`, `NPS5_SAVEDATA_PREPARE_RW`, `NPS5_KYTY_PROGRESS_VERDICT`, `NPS5_VFS_DEVLOG`, `NPS5_UNRESOLVED_RET0`) | as [PPSA28997](../PPSA28997/README.md#what-the-profile-needs-and-why) |
| `NPS5_NP_WEBAPI_INIT_OK=1` | the offline `CppWebApi::Common::initialize` stub returned NOT_SIGNED_IN (0x80552907) and the boot stayed on a black loop; with it the warning, logos, title and menu come up |
| `NPS5_SELF_MEM_LIMIT_MB=17408` | the footprint guard at the project default; never raised |

## Translator fix found on this game

- `PSADBW mm, mm/m64` and `PEXTRW r32, mm, imm8` (SSE instructions on MMX registers): lowered as unsupported stubs before; the eboot has 48 + 1
  such sites and reaches one on the first stage load. Generic lifter fix with an execution test against the x86 reference.

## Known issues / open

- Audio: not checked (runs are muted); `sceAjmInitialize` gets a nonzero first argument (as PPSA34056).
- Online features: about 1,500 unresolved `sce::Np::CppWebApi` imports from `PSN.prx` (`NPS5_UNRESOLVED_RET0`).
- Shader cache: no shipped list; the first start compiles while it plays.
