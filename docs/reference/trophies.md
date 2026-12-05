# Trophies

A title run with `NPS5_TROPHIES=1` (and `NPS5_GPU=kyty`) keeps its trophies: the unlock toast appears in the picture, the
unlocks are saved, and the **Trophies Viewer** item of the game's menu bar shows the whole list in a SwiftUI window.
Off by default: without the switch the NpTrophy2 and NpUniversalDataSystem calls answer as the offline stubs do
(unlock events dropped, zero trophies listed).

## How it works

- The runtime's shims (`ps5recomp/pkg/runtime/modules/libSceNpOnlineStubs/nps5_trophy.c`, 37 of them) pass each call, with
  guest pointers translated, to Kyty's own trophy library (`kyty/src/libs/libTrophy.cpp`) through the `KytyGpuTrophy*`
  exports of `kyty_gpu`. Kyty reads the title's unencrypted `sce_sys/trophy2/trophy00.ucp`, applies the title's
  UniversalDataSystem unlock rules to the events the game posts, and shows the toast through its ImGui overlay.
- Kyty's own file system is not running in this stack, so the runtime tells it the title id, the `/app0` folder, the
  `/data` folder and the console language (`KytyGpuTrophyConfigure`).
- Unlocks are saved in `<root>/_Trophies/<title>/trophies_<user>_<service>.json`; the same folder gets
  `list_<user>_<service>.json` (every trophy, its state and progress) and `icons_<service>/<id>.png`. The list is written when
  the title loads its trophy context and again at each unlock. `<root>` is the folder above the title's `/data` folder, so
  the game itself cannot reach these files: `$NPS5_USERDATA_DIR`, else `~/Library/Application Support/nativeps5/<title id>`
  for a title started by hand; `nps5 run` keeps it under `$NPS5_SCRATCH/userdata/<title id>/<save>/`.
- Toast length and on/off follow Kyty's trophy settings (`Config::TrophyEnabled`, `GetTrophyDurationSeconds`).

## The viewer

In the game, with `NPS5_TROPHIES=1`, the app-name menu in the menu bar has **Trophies Viewer** (Cmd+T): it opens the viewer
on the title's trophy folder (without the switch the item is not there). A `.app` made by `tools/pack_standalone_app.py` carries the viewer (`Contents/Resources/NPS5Trophies`, built from
`tools/trophies` and signed with the bundle) and `launch.env` points `NPS5_TROPHY_VIEWER` at it. A run from `nps5 run` finds it
at `$NPS5_ROOT/nativeps5/tools/trophies/.build/release/NPS5Trophies` once it has been built (`cd tools/trophies && swift build
-c release`), or wherever `NPS5_TROPHY_VIEWER` points. If it is missing, or the title has not set up its trophies, the item says
so in a dialog. One viewer at a time.

It reads only `list_*.json` and the icons beside it, refreshes every second while the title runs, and shows a progress
ring, the count per grade, and the trophies earned first (newest on top), then the locked ones. A locked trophy does not
show its name, its real icon or, by default, its description (they can give it away): its row reads "Locked Trophy" (or
"Hidden Trophy" when the trophy is hidden) and "Description hidden". The eye button on a row reveals that one description;
the "Reveal" switch reveals every locked one. The name and icon stay hidden until the trophy is earned. The rules live in
`tools/trophies/Sources/TrophyModel` and are tested (`cd tools/trophies && swift test`).

## Checks

`NPS5_TROPHY_SELFTEST=1` (with `NPS5_TROPHIES=1`) loads the title's trophy file 30 s after start, logs
`[Trophy] self test: ...` and toasts the first trophy, without needing the game to unlock anything.
`ps5recomp/tools/online_unit.sh` covers the forwarding (pointer translation, integer masking, bool, float setters,
seventh argument from the guest stack, no host, host declining).

## Known limits

- Only titles with an unencrypted `.ucp` (Astro Bot has one) and unlock rules Kyty's engine understands (integer property
  rules) unlock; a title that unlocks through a rule outside that set shows no unlocks.
- Platinum is awarded automatically when every other trophy is earned.
- `sceNpTrophy2GetTrophyIcon` is not served; icons reach the viewer through the list folder.
- With the switch on, the game gets the real NpTrophy2 / UniversalDataSystem results instead of the offline stubs' 0: a
  title whose trophy package cannot be read gets `0x8055391e` (TITLE_CONF_NOT_INSTALLED) from `sceNpTrophy2RegisterContext`.
