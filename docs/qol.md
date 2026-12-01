# Quality-of-life tuning: game speed and social gains

Recorded 2026-11-15. Static evidence is from `out/game.exe` (the flat image of this port's USA
`default.xbe`, sha1 `9e0526fc...`, guest addresses 1:1); the implementation is `src/game/qol.cpp`,
the settings are registered in `src/common/game_info.cpp`, and the social hook's attachment point
is the `[[hook]]` at `0x1076AC` in `config/game.toml`.

## Settings (settings.toml)

| Key | Default | Stock | What it scales |
| --- | ---: | ---: | --- |
| `fast_speed` | 10 | 4 | the fast-forward button's speed multiplier (clamped 1..40) |
| `sleep_speed` | 20 | 10 | the game's own auto fast-forward (everyone asleep/away; clamped 1..40) |
| `social_gain` | 200 | 100 | percent applied to a positive social relationship change (clamped 100..1000) |

Setting the stock values restores the stock behaviour exactly. Kill switches without a rebuild:
`SIMS1_NO_FASTSPEED=1`, `SIMS1_NO_SOCIALGAIN=1`.

## The game-speed mechanism

The simulation clock is the object at `[0x222864]` (factory `sub_00113400`, 0x160 bytes, final
vtable `0x1F7CF8`). Its speed index is the int16 at `this+0x34`: vfunc +0x14 `SetSpeed(short)`
(`0x112C00`, also zeroes the accumulator at `+0x88`), +0x18 `GetSpeed` (`0x112C30`); pause is the
int16 at `+0x36` (+0x1C pause, +0x20 unpause, +0x24 is-paused).

The index becomes a multiplier in exactly one place, `sub_0004D430` - a pure leaf (int arg on the
stack, float in st0, jump table at `0x4D468`):

| index | multiplier | float |
| ---: | ---: | --- |
| 0 | 1.0 | `[0x1EE9D4]` |
| -1 | 0.5 | `[0x1EEA20]` |
| -2 | 4.0 | `[0x1EF660]` - the fast-forward button |
| -3 | 10.0 | `[0x1EF3B4]` - the auto fast-forward |
| other | 0.0 | `[0x1EE9D8]` |

The button handler (around `0xBBA3D`): pressing the speed button sets the held-button word
`[this+0x34] = 0x26` and calls `SetSpeed(-2)` (`push -2` at `0xBBA78`); releasing it calls
`SetSpeed(0)` (`0xBBAE1`), or `SetSpeed(-3)` (`0xBBAE8`/`0xBBAA6`) when the household state the
byte from `[0x222880]` vfunc +0x54 reports allows the fast auto mode.

All seven callers of `sub_0004D430` fetch `GetSpeed` from the clock first - the per-frame tick
`sub_00113270` (vtable +0x8) and six animation/motion scalers (`0x4DDA6`, `0x4DF89`, `0x65128`,
`0x6CB83` which stores the global at `[0x20C054]`, `0xA7CF7`, `0xA8CA7`) - so replacing the one
mapping speeds the whole fast mode coherently.

**The tick's ceiling bounds the useful range.** `sub_00113270` accumulates
`frame_ms x multiplier` at `clock+0x88` and runs one simulation step (`sub_00113030`) per 42.0
units (`[0x1F1C54]`), at most 840.0 a frame (`[0x1F7D8C]` = 20 steps). At the 60 fps cap a frame
contributes `16.7 x m` units, so multipliers to ~50 fit under the ceiling; the settings clamp at
40 to keep margin. Past the ceiling, extra speed would be dropped, not simulated.

## The social-relationship mechanism

Relationship scores live in a per-Sim manager at `[person+0xC]` (vtable `0x1F766C`): a vector of
entries (`[mgr+4]`..`[mgr+8]`, pointers) keyed by the other Sim's id at `[entry+0xC]`, each entry
holding a vector of int32 variables (`[entry+0]` points at them). Variable 0 is the relationship
score the UI shows as -100..100.

| vfunc | address | signature |
| --- | --- | --- |
| +0x04 | `sub_0010EB30` | `GetCount(id)` |
| +0x08 | `sub_0010F030` | `Ensure(id, n)` - creates/grows the entry |
| +0x10 | `sub_0010EAC0` | `GetVar(id, index)` |
| +0x14 | `sub_0010EAF0` | `SetVar(id, index, value)` - a raw store, no clamp |

Scripts reach it through the SimAntics **Relationship primitive** (opcode 0x18 of the VM's
dispatch at `0x10E749`, table `0x10E9B8`; the handler at `0x1072E0` is a label inside the
dispatcher's recompiled function, not separately hookable). The handler resolves both Sims
through the person manager `[0x222890]` (vfunc +0x64 by id), picks the acting Sim's manager from
`[person+0xC]` (`0x107426`), grows the entry if the operand allows (`0x107663`), and has exactly
one write path: the new value comes from a script variable (`movsx ecx, word [esi]` at
`0x1076A2`), is pushed with the index and id, and `SetVar` is called at `0x1076AC`. The read
path (`0x1076C4`) and the UI notification (vfunc +0xC4 of `[thread+0xB8]` = `0xD4B00`, which
only marks both Sims' panels dirty) write nothing.

`Sims1SocialGain` runs just before that one call instruction: for variable 0 with a positive
delta it rescales the pushed value to `old + delta x social_gain / 100`, capped at 100 (or at
the script's own value when that is already higher, so nothing vanilla-reachable becomes
unreachable). Hooking the call site and not `SetVar` keeps every other writer exact: loading a
saved household, negative changes (fights, the daily decay) and the primitive's non-score
variables all store exactly what they always stored. The first eight rescales are logged
(`social: +3 -> +6 with sim N ...`) so a play session shows the hook firing.

Scopes 14/15/17 of the VM's variable resolver (`sub_0010A6E0`, table `0x10BB4C`) are the motive
stores (the float clamp to +-100.0 at `0x10E49A` in the Expression primitive applies to them,
not to relationships); relationship writes do not go through the Expression primitive.

## Verified

- Release build with both hooks and the `[[hook]]` emitted (`generated/game/x86_recomp.11.cpp`
  places `Sims1SocialGain(ctx, base)` between `push ebx / mov ecx, edi` and the
  `call [eax+0x14]` of `0x1076AC`, exactly the window the hook assumes).
- Boot smoke run 2026-11-15 (`out/build/release/logs/sims1_017.log`): boots to the intro movies
  in Spanish, D3D12 up, audio mixing, no errors in 45 s.
- Not yet exercised in play: the faster fast-forward and a rescaled social in live mode need a
  session on the owner's saved household.
