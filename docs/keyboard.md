# Keyboard and mouse

You can play without a pad. The keyboard works as a pad, and the mouse can act as the right stick
or as the touch pad. A connected pad keeps working alongside them.

## Default keys

| Pad | Key |
|---|---|
| Left stick | W A S D |
| Right stick | T (up), F (left), G (down), H (right) |
| Cross / Circle / Square / Triangle | J / L / K / I |
| D-pad | arrow keys |
| L1 / R1 | Q / E |
| L2 / R2 | Z / C (a key press counts as a full trigger pull) |
| L3 / R3 (stick click) | Left Shift / Left Ctrl |
| Options | Return |
| Touch pad click | Backspace |
| Touch pad, right side | Tab |

To change the keys: Kyty reads a keymap from its configuration, which the Kyty launcher's input-mapping
dialog writes. `nps5 run` has no keymap option yet, so without the launcher the keys above apply.

## Extra keys

| Key | What it does |
|---|---|
| F7 | Mouse as right stick, on or off. |
| F8 | Moves the keyboard to the next player. By default the keyboard and player 1's pad share player 1. |
| F6 | Emulated touch-pad mode, on or off. |
| 1 / 2 / 3 | Cycle speaker volume, vibration strength and trigger-effect strength. |

The window keys (F11 fullscreen, F2 performance overlay, Cmd+Q quit and more) are listed in
[the ASTRO BOT EU 01.019 note](astrobot-eu-01019.md#keys); they work the same for every title.

## Opt-in number keys (all off by default)

These keys only exist when you turn them on. Off, the keys reach the game as before.

| Key | What it does | Turn it on with |
|---|---|---|
| 4 | Help panel: lists the keys below and their state. | `nps5 run <id> --scenery-keys on` |
| 5 / 6 / 7 / 8 / 9 | Scenery: preset cycle, flowers, grass, small moss, other decoration. | `--scenery-keys on` |
| 0 | Cheat: infinite jumps, on or off. | `--env KYTY_SCENE_KEYS=1 --env NPS5_CHEAT_KEYS=1` |
| - (minus) | Cheat: invincible, on or off. | `--env KYTY_SCENE_KEYS=1 --env NPS5_CHEAT_KEYS=1` |
| Shift+6 | ASTRO BOT EU 01.019: GI probes on or off (the message shows "GI: ON / OFF"). The launch state is off (`NPS5_ASTRO_GI_PROBES_OFF=1` in the profile). | on by default for EU 01.019 (profile words `NPS5_PATCH_LIVE_KEY=gi_probes`) |
| Shift+7 | ASTRO BOT EU 01.019: foliage wind level, next one: 1 (no feedback store, the launch state) > 2 (acts only while STILL is on; else as 1) > 0 (the game's own wind) > 1. | `--scenery-keys on` (the profile's foliage table) |
| Shift+8 | ASTRO BOT EU 01.019: foliage STILL (wind stopped) on or off. | `--scenery-keys on` (the profile's foliage table) |
| Shift+9 | Physics mode, next one (a playtest aid); the message and the help panel show the mode. | `--env NPS5_PHYS_LIVE_KEY=1` |

The number row and the numpad both work. The cheat keys need `KYTY_SCENE_KEYS=1` (it hosts the help
panel and the short message after each press; `--scenery-keys on` sets it too on a title with scenery rows). They work on titles whose profile has the
cheat patches (ASTRO BOT 01.007 and EU 01.019, Astro's Playroom), single player only.
Invincible refuses hits; falls and other kill volumes still send you back to the checkpoint.

Invincible can also stop some enemies and bosses from taking damage, so a fight never ends (for example a boss that will not die).
If the game does not move on, press - to switch invincible off and try again.

Every foliage and GI state is built by `nps5 cache prepare` (the foliage prewarm builds each state of every listed wind pipeline), so a key press
does not compile shaders in play. Without the foliage table (other titles) Shift+7 and Shift+8 stay the grass and moss keys; on a title
without the `gi_probes` patch Shift+6 does nothing.

**No key is shared:** the physics key is Shift+9 only. Plain 9 is always the scenery key 9 (other
decoration) with the scenery keys on, and reaches the game with them off; Shift+9 never changes the
scenery while `NPS5_PHYS_LIVE_KEY=1` is set. Keys 4 to 8 keep their scenery meaning, and 0 and minus
stay the cheat keys.

You can also start with a cheat already on, without the keys: `--env NPS5_ASTRO_CHEAT_JUMP=1` or
`NPS5_ASTRO_GODMODE=1` (ASTRO BOT), `NPS5_PLAYROOM_CHEAT_JUMP=1` or `NPS5_PLAYROOM_GODMODE=1`
(Astro's Playroom). The full list of words is [env_switches.tsv](env_switches.tsv).

## Mouse as touch pad

Hold the left mouse button and drag in the game window: that is one finger on the touch pad. A short
click is a short touch, not a touch-pad click; the touch-pad click stays on Backspace.

The setting is `NPS5_MOUSE_TOUCHPAD`. Unset or `1`: on, unless your pad has its own touch pad (the
pad's touch pad then wins). `0`: off. `force`: on even with a touch-pad pad.

## Limits

- **Motion controls** (gyro, tilt) have no default key. Gyro emulation can be toggled from a key
  or pad button that you map in the Kyty launcher (the "Gyro emulation toggle" row); on a pad it
  defaults to the Back / Share button.
- **Pressure:** sticks and triggers from keys are all-or-nothing, with no half tilt or half pull.
- **Window focus:** keys only reach the game while its window has focus. Click into the window once
  if keys do nothing.
