// Quality-of-life tuning: faster fast-forward and bigger social relationship gains.
//
// Both are settings in settings.toml (registered in src/common/game_info.cpp), both have an
// environment kill switch for an A/B against the stock behaviour without a rebuild, and neither
// changes anything at its default-off value.
//
// 1) Game speed (fast_speed, sleep_speed)
//
// The simulation clock object at [0x222864] (created by sub_00113400, vtable 0x1F7CF8) keeps a
// speed index as the int16 at this+0x34: SetSpeed is vfunc +0x14 (0x112C00), GetSpeed vfunc +0x18
// (0x112C30). The game uses four indices, mapped to a multiplier by the pure function
// sub_0004D430 (arg on the stack, result in st0, plain ret):
//     0 -> 1.0 [0x1EE9D4]   normal play
//    -1 -> 0.5 [0x1EEA20]   slow (unused in play as far as seen)
//    -2 -> 4.0 [0x1EF660]   the fast-forward button (the button handler at 0xBBA6B sets the
//                           held-button id 0x26 and calls SetSpeed(-2); release SetSpeed(0))
//    -3 -> 10.0 [0x1EF3B4]  the game's own auto fast-forward (set at 0xBBAA6/0xBBAE8 when the
//                           household state allows it, e.g. everyone asleep or away)
//  other -> 0.0 [0x1EE9D8]
//
// Every consumer goes through this one function (7 call sites, all `GetSpeed; push; call
// 0x4D430`): the per-frame clock tick sub_00113270, which accumulates delta_ms x multiplier at
// clock+0x88 and runs one simulation step (sub_00113030) per 42 units with a cap of 20 steps a
// frame (the 840.0 at [0x1F7D8C]), and the animation/motion scalers at 0x4DDA6, 0x4DF89,
// 0x65128, 0x6CB83, 0xA7CF7, 0xA8CA7. Replacing the mapping therefore speeds the whole fast
// mode coherently - simulation, animation and motion together - and touches nothing at speed 0.
//
// The multipliers are clamped to [1, 40]: the tick cap allows ~50x at 60 fps (16.7 ms x 50 / 42
// < 20 steps), so 40 stays under it with margin; past that, steps would be dropped and game time
// would fall behind the multiplier. SIMS1_NO_FASTSPEED=1 runs the image's own table.
//
// 2) Social relationship gains (social_gain, in percent)
//
// Relationship scores live in a per-Sim manager at [person+0xC] (vtable 0x1F766C): a vector of
// entries keyed by the other Sim's id ([entry+0xC]), each entry a vector of int32 variables
// ([entry+0] points at them) - variable 0 is the relationship score the UI shows as -100..100.
//   GetVar  vfunc +0x10 = sub_0010EAC0 (id, index)
//   SetVar  vfunc +0x14 = sub_0010EAF0 (id, index, value)
//
// Social interactions change the score from their SimAntics scripts through the VM's
// Relationship primitive (opcode 0x18, dispatched at 0x10E749, handler at 0x1072E0 - a label
// inside the dispatcher's function, not a hookable function). Its one write path loads the new
// value from a script variable (movsx ecx, [esi] at 0x1076A2), pushes (value, index, id) and
// calls SetVar at 0x1076AC with the manager in edi. The [[hook]] in config/game.toml runs
// Sims1SocialGain just before that call instruction: for variable 0 with a positive delta it
// rescales the pushed value to old + delta x social_gain / 100, capped at 100 (or at the
// script's own value when that is higher, so nothing vanilla-reachable becomes unreachable).
//
// Hooking this call site and not SetVar itself keeps every other writer exact: loading a saved
// household, negative deltas (fights, the daily decay) and the primitive's non-score variables
// (index > 0) all store exactly what they always stored. SIMS1_NO_SOCIALGAIN=1 disables it.
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <cstring>

#include "core/log.h"
#include "cpu/x86_ops.h"

namespace sims1 {
// settings.toml, registered in src/common/game_info.cpp
uint32_t g_fast_speed = 10;   // fast-forward button multiplier; the stock game's is 4
uint32_t g_sleep_speed = 20;  // auto fast-forward multiplier; the stock game's is 10
uint32_t g_social_gain = 200;  // percent on positive social relationship deltas; 100 = stock
}  // namespace sims1

namespace {
bool HookOff(const char* name) {
    const char* v = std::getenv(name);
    return v && v[0] && std::strcmp(v, "0") != 0;
}
bool FastSpeedOff() {
    static const bool off = HookOff("SIMS1_NO_FASTSPEED");
    return off;
}
bool SocialGainOff() {
    static const bool off = HookOff("SIMS1_NO_SOCIALGAIN");
    return off;
}
}  // namespace

// The speed-index-to-multiplier table, sub_0004D430 (int on the stack, float in st0, plain ret).
// The stock mapping with the two fast indices replaced by the settings' values.
X86_FUNC(__imp__sub_0004D430);
X86_FUNC(sub_0004D430) {
    if (FastSpeedOff()) {
        __imp__sub_0004D430(ctx, base);
        return;
    }
    // SIMS1_DIAG_MULT=<file>: normal speed runs at the multiplier written in that file (re-read
    // every second), to measure the tick's real capacity at several speeds in one session
    static const char* diag_path = std::getenv("SIMS1_DIAG_MULT");
    static double diag_mult = 0.0;
    if (diag_path && diag_path[0]) {
        static auto last = std::chrono::steady_clock::time_point{};
        const auto now = std::chrono::steady_clock::now();
        if (now - last > std::chrono::seconds(1)) {
            last = now;
            if (FILE* f = std::fopen(diag_path, "r")) {
                char buf[16] = {};
                if (std::fgets(buf, sizeof buf, f)) diag_mult = std::atof(buf);
                std::fclose(f);
            }
        }
    }
    double v;
    switch (int32_t(X86_MEM32(ctx.esp + 0x4u))) {
        case 0: v = diag_mult > 0.0 ? diag_mult : 1.0; break;
        case -1: v = 0.5; break;
        case -2: v = double(std::clamp(sims1::g_fast_speed, 1u, 40u)); break;
        case -3: v = double(std::clamp(sims1::g_sleep_speed, 1u, 40u)); break;
        default: v = 0.0; break;
    }
    x87_push(ctx, v);
    ctx.esp += 4;  // plain ret
}

// [[hook]] at 0x1076AC (config/game.toml), before `call [eax+0x14]` - the Relationship
// primitive's only SetVar(id, index, value) call. Pushed arguments: [esp] = the other Sim's id,
// [esp+4] = variable index, [esp+8] = the value the script computed; edi = the acting Sim's
// relationship manager. Rescales a positive change of variable 0; anything else is left exact.
void Sims1SocialGain(X86Context& ctx, uint8_t* base) {
    if (SocialGainOff()) return;
    const uint32_t percent = std::clamp(sims1::g_social_gain, 100u, 1000u);
    if (percent == 100) return;
    if (X86_MEM32(ctx.esp + 0x4u) != 0) return;  // only variable 0, the relationship score
    const uint32_t id = X86_MEM32(ctx.esp);
    // the manager's entries: [edi+4]..[edi+8] are pointers to entries keyed by [entry+0xC]
    const uint32_t begin = X86_MEM32(ctx.edi + 0x4u), end = X86_MEM32(ctx.edi + 0x8u);
    if (end < begin || end - begin > 0x4000) return;  // not a plausible vector: leave it alone
    uint32_t entry = 0;
    for (uint32_t p = begin; p != end; p += 4) {
        const uint32_t e = X86_MEM32(p);
        if (e != 0 && X86_MEM32(e + 0xCu) == id) {
            entry = e;
            break;
        }
    }
    if (entry == 0) return;  // no entry yet: the primitive grows it first, the next write scales
    const uint32_t vars = X86_MEM32(entry);
    if (vars == 0) return;
    const int32_t old_score = int32_t(X86_MEM32(vars));
    const int32_t new_score = int32_t(X86_MEM32(ctx.esp + 0x8u));
    const int32_t delta = new_score - old_score;
    if (delta <= 0) return;  // losses and the daily decay stay exactly the game's
    int64_t scaled = int64_t(old_score) + (int64_t(delta) * percent + 50) / 100;
    const int64_t cap = std::max<int64_t>(new_score, 100);  // never past 100 on our account
    if (scaled > cap) scaled = cap;
    if (scaled == new_score) return;
    static int logged = 0;
    if (logged < 8) {
        ++logged;
        LOGI("social: +%d -> +%d with sim %u (score %d -> %lld, social_gain %u%%)", delta,
             int(scaled - old_score), id, old_score, static_cast<long long>(scaled), percent);
    }
    X86_MEM32(ctx.esp + 0x8u) = uint32_t(int32_t(scaled));
}

// ---- diagnostics (SIMS1_QOL_DIAG=1; temporary, while the two QoL hooks are re-verified) ----
// sub_00113030 is one simulation step of the clock (thiscall, ecx = clock); counting it against
// the host clock gives the real game speed. sub_0010EAF0 is SetVar of a relationship manager;
// logging its caller shows which code path writes relationship scores.
#include <chrono>
namespace {
bool QolDiag() {
    static const bool on = HookOff("SIMS1_QOL_DIAG");
    return on;
}
}  // namespace

X86_FUNC(__imp__sub_00113030);
X86_FUNC(sub_00113030) {
    if (!QolDiag()) {
        __imp__sub_00113030(ctx, base);
        return;
    }
    const uint32_t clock = ctx.ecx;
    __imp__sub_00113030(ctx, base);
    using namespace std::chrono;
    static int64_t t0 = 0;
    static uint32_t steps = 0, breaks = 0;
    ++steps;
    if (X86_MEM16(clock + 0x2au) != 0) ++breaks;
    const int64_t now = duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
    if (t0 == 0) t0 = now;
    if (now - t0 >= 2000) {
        const int16_t idx = int16_t(X86_MEM16(clock + 0x34u));
        static int lines = 0;
        if (lines++ < 400)
            LOGI("qol diag: speed %d, %.1f steps/s, %u of %u steps asked to stop the frame's loop", idx,
                 steps * 1000.0 / double(now - t0), breaks, steps);
        t0 = now;
        steps = breaks = 0;
    }
}

X86_FUNC(__imp__sub_0010EAF0);
X86_FUNC(sub_0010EAF0) {
    if (QolDiag()) {
        static int lines = 0;
        const uint32_t ret = X86_MEM32(ctx.esp), id = X86_MEM32(ctx.esp + 4u),
                       index = X86_MEM32(ctx.esp + 8u), value = X86_MEM32(ctx.esp + 12u);
        if (lines < 300) {
            ++lines;
            LOGI("qol diag: SetVar from %08X mgr %08X sim %u var %u = %d", ret, ctx.ecx, id, index,
                 int32_t(value));
        }
    }
    __imp__sub_0010EAF0(ctx, base);
}
