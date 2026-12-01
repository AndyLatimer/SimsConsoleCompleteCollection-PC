// Frame-rate / game-speed decoupling for the Europe (PAL) xbe, SHA-1 68d7eabd...
//
// The same two hooks as the USA port (src/game/hooks.cpp, docs/analysis-frame-step.md), at the PAL
// addresses. Each was found by its code, not by an offset from USA (docs/REGIONS.md):
//
//   USA        PAL        what
//   0x1C2400   0x1C3BC0   frame-step quantiser: `mov cl,[eax+5]`, two paths each doing
//                         fld elapsed / fdiv [tick] / fadd 0.5 / _ftol / clamp 1..15, retn 4.
//                         Only caller 0x1C3D5F (USA 0x1C259F), in the frame tick.
//   0x3526D4   0x3540D4   seconds per tick, written once by the app ctor at 0x1C389A
//   0x339F40   0x33B930   n15, the frame's tick count
//   0x3B810C   0x3B9B0C   running tick total
//   0x1BCA50   0x1BE240   pad auto-repeat, pad in eax; callers 0x1BE235 (tail of 0x1BE200, which first
//                         snapshots the tick total 0x3B9B0C) and 0x1C2EA7. Delay/rate bytes at
//                         pad+0x1D8/+0x1D9, set to 10/3 by the pad ctor at 0x1BE06D/0x1BE074.
//
// The PAL difference that matters: the ctor copies 0.02 s (0x317C40), not 1/60 s, into the tick. The
// engine rounds each frame to whole 20 ms ticks, so at 60 fps every 16.7 ms frame is stepped as 20 ms
// and the whole game runs 1.2x fast; uncapped it runs faster still. As in the USA port, the step is
// replaced by a 1 ms quantiser that advances by the time that really passed.
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include "core/input.h"
#include "core/log.h"
#include "kernel/crypto.h"
#include "kernel/kernel.h"
#include "kernel/memory.h"
#include "cpu/x86_ops.h"
#include "xdk/hle.h"

namespace {
constexpr double kConsoleRate = 50.0;  // polls per second the PAL engine was paced for (its 20 ms tick)
std::atomic<double> g_dt{1.0 / kConsoleRate};

bool HookOff(const char* name) {
    const char* v = std::getenv(name);
    return v && v[0] && std::strcmp(v, "0") != 0;
}
}  // namespace

// sub_001C3BC0(this in eax, float elapsed) -> ticks, retn 4. Writes the tick size, n15 and the tick
// total exactly as the original does, with ticks of 1 ms instead of 20 ms, so ticks * tick size is the
// real elapsed time and the frame tick derives the engine delta from it as before.
X86_FUNC(__imp__sub_001C3BC0);
X86_FUNC(sub_001C3BC0) {
    if (HookOff("SIMS2_NO_STEP")) { __imp__sub_001C3BC0(ctx, base); return; }
    constexpr double kTick = 0.001;  // seconds per tick, 0.02 before this
    constexpr int kMaxTicks = 300;   // 0.3 s, the engine's own ceiling of 15 ticks of 20 ms
    const float elapsed = X86_MEMF32(ctx.esp + 0x4u);
    // not (elapsed > 0): a NaN or a negative reading takes the smallest step, as the clamp did
    const double dt = elapsed > 0.0f ? std::min(double(elapsed), kMaxTicks * kTick) : kTick;
    const int ticks = std::clamp(int(dt / kTick + 0.5), 1, kMaxTicks);
    X86_MEMF32(0x3540D4u) = float(dt / ticks);  // ticks * this == the time that really passed
    X86_MEM32(0x33B930u) = uint32_t(ticks);     // n15
    X86_MEM32(0x3B9B0Cu) = X86_MEM32(0x3B9B0Cu) + uint32_t(ticks);
    ctx.eax = uint32_t(ticks);
    g_dt.store(dt, std::memory_order_relaxed);
    LOG_FIRST(3, "frame step: elapsed %.4f s -> %d ticks of %.6f s (console tick was %.4f s)", double(elapsed), ticks, dt / ticks, 0.02);
    ctx.esp += 8;  // ret 4
}

// sub_001BE240(pad in eax): button auto-repeat counted in calls, one poll per frame. The console made
// 50 per second, so the delay/rate bytes are rescaled to the frame that really passed for the call and
// restored after, as in the USA port (which scales against 60).
X86_FUNC(__imp__sub_001BE240);
X86_FUNC(sub_001BE240) {
    if (HookOff("SIMS2_NO_REPEAT")) { __imp__sub_001BE240(ctx, base); return; }
    const uint32_t pad = ctx.eax;
    if (pad < 0x10000u) { __imp__sub_001BE240(ctx, base); return; }
    const double scale = 1.0 / (kConsoleRate * g_dt.load(std::memory_order_relaxed));
    const uint8_t delay = X86_MEM8(pad + 0x1D8u), rate = X86_MEM8(pad + 0x1D9u);
    X86_MEM8(pad + 0x1D8u) = uint8_t(std::clamp(int(delay * scale + 0.5), 1, 255));
    X86_MEM8(pad + 0x1D9u) = uint8_t(std::clamp(int(rate * scale + 0.5), 1, 255));
    __imp__sub_001BE240(ctx, base);
    X86_MEM8(pad + 0x1D8u) = delay;
    X86_MEM8(pad + 0x1D9u) = rate;
}

// Diagnostic, off unless SIMS2_HASHLOG=1 (docs/estudio-port-objetos.md, object animations).
// sub_001DBEB0(ecx = hash to continue or 0, edx = string) -> eax: the engine's resource-name hash,
// crc32 of the name with a-z upper-cased and other non-alphanumerics as '_'. A non-zero ecx goes on
// from an earlier hash, which is how names are composed from parts that never appear whole in the
// data. Logs each distinct (ecx, string) once when the call continues a hash or the string looks like
// an object or bed name, to see which object animations the behaviour asks for.

// Level/travel name watch (SIMS2_LEVELLOG=1): the engine resolves resources by this hash, and story
// lots, their house presets, the world map and the travel portals have known names. Logging each time
// one of those hashes is resolved (even when the name is composed from parts, since the final hash is
// the crc32 of the whole upper-cased name) reveals, during a taxi trip, which lot each destination
// loads -- the one thing not visible in the data. Groundwork for adding a new lot reachable by taxi.
namespace {
uint32_t Crc32Upper(const char* s) {
    uint32_t c = 0xFFFFFFFFu;
    for (; *s; ++s) {
        char ch = (*s >= 'a' && *s <= 'z') ? char(*s - 32) : *s;
        c ^= uint8_t(ch);
        for (int k = 0; k < 8; ++k) c = (c >> 1) ^ (0xEDB88320u & uint32_t(-(int32_t)(c & 1u)));
    }
    return c ^ 0xFFFFFFFFu;
}

const std::map<uint32_t, std::string>& LevelNames() {
    static const std::map<uint32_t, std::string> m = [] {
        std::map<uint32_t, std::string> r;
        auto add = [&](const std::string& n) { r[Crc32Upper(n.c_str())] = n; };
        add("worldmap"); add("casroom_01"); add("casmovie");
        add("outer_lot_125th_street"); add("outer_lot_freeplay_03");
        add("portal_taxi"); add("portal_car"); add("portal_pedestrian");
        char b[32];
        for (int i = 1; i <= 17; ++i) { std::snprintf(b, sizeof b, "lot_%02d", i); add(b); }
        add("lot_30");
        for (int i = 1; i <= 16; ++i) {
            std::snprintf(b, sizeof b, "housepre%02d", i); add(b);
            std::snprintf(b, sizeof b, "housepre%02db", i); add(b);
            std::snprintf(b, sizeof b, "housepre%02dc", i); add(b);
        }
        return r;
    }();
    return m;
}
}  // namespace

X86_FUNC(__imp__sub_001DBEB0);
X86_FUNC(sub_001DBEB0) {
    static const bool hashlog = HookOff("SIMS2_HASHLOG");  // object/anim name compositions
    // lot/world/portal resolutions: on by default for this diagnostic build, silence with =0
    static const bool levellog = [] { const char* v = std::getenv("SIMS2_LEVELLOG"); return v && std::strcmp(v, "0") != 0; }();
    if (!hashlog && !levellog) { __imp__sub_001DBEB0(ctx, base); return; }
    const uint32_t init = ctx.ecx, str = ctx.edx;
    std::string s;
    for (uint32_t i = 0; i < 96 && str; ++i) {
        const char c = char(X86_MEM8(str + i));
        if (!c) break;
        s += c;
    }
    __imp__sub_001DBEB0(ctx, base);
    std::string low = s;
    for (char& c : low) c = char(c >= 'A' && c <= 'Z' ? c + 32 : c);
    if (hashlog && (init != 0 || low.rfind("o_", 0) == 0 || low.find("bed") != std::string::npos)) {
        static std::mutex m;
        static std::set<std::pair<uint32_t, std::string>> seen;
        std::lock_guard<std::mutex> lk(m);
        if (seen.emplace(init, s).second)
            LOGI("hashlog: init %08X + \"%s\" -> %08X", init, s.c_str(), ctx.eax);
    }
    if (levellog) {
        const auto& names = LevelNames();
        const auto it = names.find(ctx.eax);
        if (it != names.end())
            LOGI("levellog: %-22s %08X  (frag \"%s\", init %08X)", it->second.c_str(), ctx.eax, s.c_str(), init);
    }
}

// --- Floor catalog table: 72 -> 256 entries (docs/estudio-port-objetos.md, suelos y paredes) ---
// The engine keeps one 16-byte entry per floor of the Build catalog (FloorSet, SimsTiles in
// quickdat.arc) in a static array at 0x3BF000 of 0x48 entries (constructed by 0x26E770 with
// ctor 0x4A160 / dtor 0x4A180, destroyed by 0x271110). Filling (0x4A271) and reading it (0x4C4A8,
// lot load; 0x4ACC4, 0x4ADA1; 0x4BD7F, cleanup) go as far as the catalog's floor count, so a 73rd
// floor ran into the next table at 0x3BF480 and closed the game on entering a house (null read in
// sub_0004C250). These [[hook]]s in config/game_pal.toml move the array to system memory with room
// for 256 floors, the most a floor index (a byte, 0x4AD9D) can name.
namespace {
constexpr uint32_t kFloorTableOld = 0x3BF000u, kFloorTableEntries = 256;
uint32_t g_floor_table = 0;

uint32_t FloorTable() {
    if (!g_floor_table) {
        g_floor_table = mem::AllocSystem(kFloorTableEntries * 0x10u, 16);
        LOGI("floor table: %u entries at %08X (was 72 at %08X)", kFloorTableEntries, g_floor_table, kFloorTableOld);
    }
    return g_floor_table;
}
}  // namespace

// after "push 0x3BF000" in the static constructor / destructor: the vector iterator's arguments
// are [esp] array, [esp+4] element size 0x10, [esp+8] count 0x48
void FloorTableVector(X86Context& ctx, uint8_t* base) {
    X86_MEM32(ctx.esp) = FloorTable();
    X86_MEM32(ctx.esp + 8u) = kFloorTableEntries;
}

// before "mov [ecx+0x3BF000], eax" (ecx = index * 16): store into the new array, then skip it
bool FloorTableStore(X86Context& ctx, uint8_t* base) {
    X86_MEM32(FloorTable() + ctx.ecx) = ctx.eax;
    return true;
}

// after "add reg, 0x3BF000/0x3BF004" or "mov esi, 0x3BF000": rebase the register
void FloorTableEdx(X86Context& ctx, uint8_t*) { ctx.edx += FloorTable() - kFloorTableOld; }
void FloorTableEax(X86Context& ctx, uint8_t*) { ctx.eax += FloorTable() - kFloorTableOld; }
void FloorTableEdi(X86Context& ctx, uint8_t*) { ctx.edi += FloorTable() - kFloorTableOld; }
void FloorTableEsi(X86Context& ctx, uint8_t*) { ctx.esi = FloorTable(); }

// --- Fire code meter off (SIMS2_FIRECODE=1 keeps it) ---
// sub_00059A60(esi = meter, 0x3BC1EC) computes the Build/Buy "fire code" meter: the largest of three
// weighted usages of the lot (one is heap bytes in use, [[0x3BC448]+0x14]+0x10), clamped to [0, 1]
// at +8 (raw at +0xC). Everything that warns (0x154407: the firecode_text_* dialogs) or refuses a
// placement reads the clamped value at 0x3BC1F4. The console needed it to stay inside 64 MB; the
// original still runs, and only the reading the game acts on is zeroed.
X86_FUNC(__imp__sub_00059A60);
X86_FUNC(sub_00059A60) {
    __imp__sub_00059A60(ctx, base);
    if (HookOff("SIMS2_FIRECODE")) return;
    X86_MEMF32(ctx.esi + 0x8u) = 0.0f;
    X86_MEMF32(ctx.esi + 0xCu) = 0.0f;
    LOG_FIRST(1, "fire code meter: off (SIMS2_FIRECODE=1 keeps it)");
}

// Enable Build/Buy globally without making catalog items free.
void EnableBuildBuy(X86Context&, uint8_t* base) {
    X86_MEM8(0x3BC380u + 0x35Cu) = 1u;
}

// --- Diagnostic: which code builds the taxi destination list (docs/estudio-solar-nuevo.md) ---
// Logs only, never changes a value. Each distinct (site, key, caller) once. Off unless
// SIMS2_TRAVELLOG=1.
//  - sub_0009B790 / sub_000B6020 / sub_000E95A0: the three this-adjusting thunks of one listener
//    method (the code at 0xCA8A0). Type 5 stores arg1 as the lot to load, [0x3BC380+0x398] =
//    [0x3BC718]: the "travel to lot N" event. The caller is whatever menu sends it.
//  - sub_000451E0/45240/452A0/45300: HouseData field accessors (+0 name, +0xC, +0x24 level hash,
//    +0x28), key string in edi ("house NN").
//  - sub_0002E810 (lot number in eax -> "house NN"), sub_00135090 (lot number -> name).
//  - sub_001091A0 / sub_00109410: text token resolvers, string "x:Type:key:field" at [esp+4].
//  - sub_001BAC10: database type lookup by name (eax), only the story/lot tables.
namespace {
bool TravelLogOn() {
    static const bool on = [] { const char* v = std::getenv("SIMS2_TRAVELLOG"); return v && std::strcmp(v, "0") != 0; }();
    return on;
}

std::string GuestStr(uint8_t* base, uint32_t p, uint32_t max = 80) {
    std::string s;
    if (p < 0x10000u || p >= 0x08000000u) return s;
    for (uint32_t i = 0; i < max; ++i) {
        const char c = char(X86_MEM8(p + i));
        if (!c) break;
        s += (c >= 32 && c < 127) ? c : '?';
    }
    return s;
}

void TravelLogOnce(const char* site, const std::string& key, uint32_t ret, const char* fmt_extra = "", uint32_t a = 0, uint32_t b = 0, uint32_t c = 0) {
    static std::mutex m;
    static std::set<std::string> seen;
    char line[320];
    std::snprintf(line, sizeof line, "%s|%s|%08X", site, key.c_str(), ret);
    {
        std::lock_guard<std::mutex> lk(m);
        if (seen.size() > 600 || !seen.emplace(line).second) return;
    }
    char extra[96] = "";
    if (fmt_extra[0]) std::snprintf(extra, sizeof extra, fmt_extra, a, b, c);
    LOGI("travellog: %-14s %-34s caller %08X %s", site, key.c_str(), ret, extra);
}
}  // namespace

#define TRAVEL_LISTENER_HOOK(fn)                                                                      \
    X86_FUNC(__imp__##fn);                                                                              \
    X86_FUNC(fn) {                                                                                      \
        static std::atomic<int> n{0};                                                                   \
        if (TravelLogOn() && n.fetch_add(1) < 300) {                                                    \
            const uint32_t ret = X86_MEM32(ctx.esp), a1 = X86_MEM32(ctx.esp + 4u);                      \
            const uint32_t a2 = X86_MEM16(ctx.esp + 8u), a3 = X86_MEM32(ctx.esp + 12u);                 \
            LOGI("travellog: %s event type %u arg1 %u arg3 %08X caller %08X lot now %u", #fn, a2, a1,   \
                 a3, ret, X86_MEM32(0x3BC718u));                                                        \
        }                                                                                               \
        __imp__##fn(ctx, base);                                                                         \
    }
TRAVEL_LISTENER_HOOK(sub_0009B790)
TRAVEL_LISTENER_HOOK(sub_000B6020)
TRAVEL_LISTENER_HOOK(sub_000E95A0)

#define TRAVEL_HOUSE_ACCESSOR_HOOK(fn, field)                                                          \
    X86_FUNC(__imp__##fn);                                                                              \
    X86_FUNC(fn) {                                                                                      \
        if (TravelLogOn()) TravelLogOnce(field, GuestStr(base, ctx.edi), X86_MEM32(ctx.esp));          \
        __imp__##fn(ctx, base);                                                                         \
    }
TRAVEL_HOUSE_ACCESSOR_HOOK(sub_000451E0, "HD.name")
TRAVEL_HOUSE_ACCESSOR_HOOK(sub_00045240, "HD.+0C")
TRAVEL_HOUSE_ACCESSOR_HOOK(sub_00045300, "HD.+28")

// HouseData +0x24 (level hash, picks the lot geometry)
X86_FUNC(__imp__sub_000452A0);
X86_FUNC(sub_000452A0) {
    if (TravelLogOn()) TravelLogOnce("HD.level", GuestStr(base, ctx.edi), X86_MEM32(ctx.esp));
    __imp__sub_000452A0(ctx, base);
}

// --- "house NN" keys for lots 17-28 (docs/estudio-urbz-mapas.md, milestone 1 part 2) -------------
// 0x324440 holds 16 pointers to "house 01".."house 16", the key of a lot's HouseData record and of
// its other per-lot strings. Every reader clamps the lot to 16: sub_0002E810 (eax = lot), sub_0002E830
// (lot in [eax+0x48]) and the same cmp reg,0x0F / jle / mov eax,0x0F / mov dst,[eax*4+0x324440] inline
// at 9 sites (config/game_pal.toml: the cmp gets the flags of cmp reg,27 and the load reads here).
// Lots 17-28 get "house 17".."house 28" from a 28-entry table in system memory (0..15 = the game's).
namespace housekeys {
constexpr uint32_t kGameTable = 0x324440u, kGameLots = 16, kLots = 28;

uint32_t Key(uint8_t* base, int32_t idx) {  // idx = lot - 1; the game clamps it to 0..15, this to 0..27
    static std::once_flag once;
    static uint32_t table = 0;
    std::call_once(once, [&] {
        table = mem::AllocSystem(kLots * 4u, 16);
        const uint32_t strs = mem::AllocSystem((kLots - kGameLots) * 12u, 16);
        for (uint32_t i = 0; i < kLots; ++i) {
            if (i < kGameLots) { X86_MEM32(table + 4u * i) = X86_MEM32(kGameTable + 4u * i); continue; }
            char k[12];
            std::snprintf(k, sizeof k, "house %02u", i + 1u);
            const uint32_t p = strs + (i - kGameLots) * 12u;
            for (uint32_t j = 0; j < sizeof k; ++j) X86_MEM8(p + j) = uint8_t(k[j]);
            X86_MEM32(table + 4u * i) = p;
        }
        std::string k16, k17, k28;  // GuestStr skips system memory, read them here
        for (uint32_t j = 0; j < 11; ++j) {
            if (const char c = char(X86_MEM8(X86_MEM32(table + 4u * 15u) + j))) k16 += c; else break;
        }
        for (uint32_t j = 0; j < 11; ++j) {
            if (const char c = char(X86_MEM8(strs + j))) k17 += c; else break;
        }
        for (uint32_t j = 0; j < 11; ++j) {
            if (const char c = char(X86_MEM8(X86_MEM32(table + 4u * 27u) + j))) k28 += c; else break;
        }
        LOGI("housekeys: %u lot keys at %08X (lot 16 \"%s\", lot 17 \"%s\" at %08X, lot 28 \"%s\")", kLots, table,
             k16.c_str(), k17.c_str(), strs, k28.c_str());
    });
    if (idx < 0) idx = 0;
    if (idx >= int32_t(kLots)) idx = int32_t(kLots) - 1;
    return X86_MEM32(table + 4u * uint32_t(idx));
}
}  // namespace housekeys

// sub_0002E810: eax = lot 1..N -> eax = its "house NN" key (plain ret)
X86_FUNC(sub_0002E810) {
    if (TravelLogOn()) {
        char k[16];
        std::snprintf(k, sizeof k, "lot %u", ctx.eax);
        TravelLogOnce("lot->house", k, X86_MEM32(ctx.esp));
    }
    ctx.eax = housekeys::Key(base, int32_t(ctx.eax) - 1);
    ctx.esp += 4;
}

// sub_0002E830: eax = object with its lot in +0x48 -> eax = the lot's key (plain ret)
X86_FUNC(sub_0002E830) {
    ctx.eax = housekeys::Key(base, int32_t(X86_MEM32(ctx.eax + 0x48u)) - 1);
    ctx.esp += 4;
}

// the 9 inline copies: the load of [eax*4+0x324440], eax = lot - 1 (see the cmp hooks below)
bool HouseKeyEdi(X86Context& ctx, uint8_t* base) { ctx.edi = housekeys::Key(base, int32_t(ctx.eax)); return true; }
bool HouseKeyEax(X86Context& ctx, uint8_t* base) { ctx.eax = housekeys::Key(base, int32_t(ctx.eax)); return true; }

X86_FUNC(__imp__sub_00135090);
X86_FUNC(sub_00135090) {
    if (TravelLogOn()) {
        char k[16];
        std::snprintf(k, sizeof k, "lot %u", ctx.eax);
        TravelLogOnce("lot->name", k, X86_MEM32(ctx.esp));
    }
    __imp__sub_00135090(ctx, base);
}

X86_FUNC(__imp__sub_001091A0);
X86_FUNC(sub_001091A0) {
    if (TravelLogOn()) TravelLogOnce("token", GuestStr(base, X86_MEM32(ctx.esp + 4u)), X86_MEM32(ctx.esp));
    __imp__sub_001091A0(ctx, base);
}

X86_FUNC(__imp__sub_00109410);
X86_FUNC(sub_00109410) {
    if (TravelLogOn()) TravelLogOnce("token2", GuestStr(base, X86_MEM32(ctx.esp + 4u)), X86_MEM32(ctx.esp));
    __imp__sub_00109410(ctx, base);
}

namespace {
// Candidate return addresses on the guest stack (values that fall in .text), nearest first. A
// heuristic call chain: it can include stale values, but the first ones are the real callers.
std::string StackChain(X86Context& ctx, uint8_t* base, int want) {
    std::string s;
    int got = 0;
    for (uint32_t o = 0; o < 0x400u && got < want; o += 4u) {
        const uint32_t a = ctx.esp + o;
        if ((o == 0 || (a & 0xFFFu) == 0) && !mem::IsCommitted(a)) break;
        const uint32_t v = X86_MEM32(a);
        if (v >= 0x11000u && v < 0x272014u) {
            char b[12];
            std::snprintf(b, sizeof b, " %X", v);
            s += b;
            ++got;
        }
    }
    return s;
}
}  // namespace

X86_FUNC(__imp__sub_001BAC10);
X86_FUNC(sub_001BAC10) {
    if (TravelLogOn()) {
        const std::string t = GuestStr(base, ctx.eax, 24);
        if (t == "HouseData" || t == "HouseGoal" || t == "GoalsLegend" || t == "Unlockables" || t == "GoalReward")
            TravelLogOnce("dbtype", t, X86_MEM32(ctx.esp));
        else if (t.rfind("house ", 0) == 0)  // key lookup inside HouseData: which houses, asked by whom
            TravelLogOnce("housekey", t + " |" + StackChain(ctx, base, 6), X86_MEM32(ctx.esp));
    }
    __imp__sub_001BAC10(ctx, base);
}

// sub_000C8F50: behaviour-primitive dispatcher, 50 sub-operations (eax -> 16-bit op, ecx = this).
// Op 22 sends the "travel to lot N" event with this+0x16 = lot, +0x18 = type, +0x1A = arg3. Dump
// the operands and the call chain to learn who prepared the lot number (menu -> script -> here).
X86_FUNC(__imp__sub_000C8F50);
X86_FUNC(sub_000C8F50) {
    if (TravelLogOn() && int16_t(X86_MEM16(ctx.eax)) == 22) {
        char line[400];
        int n = std::snprintf(line, sizeof line, "op22 this=%08X op@%08X arg=%08X this+10:", ctx.ecx, ctx.eax,
                              X86_MEM32(ctx.esp + 4u));
        for (uint32_t i = 0; i < 10 && n < int(sizeof line) - 8; ++i)
            n += std::snprintf(line + n, sizeof line - n, " %04X", X86_MEM16(ctx.ecx + 0x10u + 2u * i));
        n += std::snprintf(line + n, sizeof line - n, " | op@:");
        for (uint32_t i = 0; i < 8 && n < int(sizeof line) - 8; ++i)
            n += std::snprintf(line + n, sizeof line - n, " %04X", X86_MEM16(ctx.eax + 2u * i));
        LOGI("travellog: %s chain:%s", line, StackChain(ctx, base, 8).c_str());
    }
    __imp__sub_000C8F50(ctx, base);
}

// sub_00094040: unlock collection "is unlocked?" (vtable 0x2FA9A4 +0x10). ecx = collection,
// [esp+4] = category, [esp+8] = index (16-bit), ret 8, al = result. Category 2 = lots, 24 slots
// (sub_00093DF0). Logs which lots are asked and by whom (travellog); never changes the answer.

X86_FUNC(__imp__sub_00094040);
X86_FUNC(sub_00094040) {
    const uint32_t cat = X86_MEM32(ctx.esp + 4u);
    const int idx = int16_t(X86_MEM16(ctx.esp + 8u));
    const uint32_t ret = X86_MEM32(ctx.esp);
    __imp__sub_00094040(ctx, base);
    if (cat == 2u && TravelLogOn()) {
        const bool was = (ctx.eax & 0xFFu) != 0;
        char k[40];
        std::snprintf(k, sizeof k, "lot %d %s", idx, was ? "UNLOCKED" : "locked");
        TravelLogOnce("unlocked?", k, ret);
    }
}

// Family house (docs/estudio-solar-nuevo.md, "Avance del 22-nov"). Family class vtable 0x2FD1A0:
// +8 = family id, +0xC = house (lot the family lives on). The player's family (0x4001) carries the
// lot it is on, so travel moves it. sub_00092650 (get, vtable +0x50) and sub_0021C000 (set, +0x54)
// are shared by other classes (identical code folded), so only family objects are logged: who asks
// and who sets the house while a lot loads, once per (caller, family, value).
namespace {
constexpr uint32_t kFamilyVtable = 0x2FD1A0u;

void FamilyLog(const char* what, X86Context& ctx, uint8_t* base, uint32_t fam, uint32_t ret, int32_t v) {
    static std::mutex m;
    static std::set<std::string> seen;
    char key[64];
    std::snprintf(key, sizeof key, "%s|%X|%X|%d", what, ret, X86_MEM32(fam + 8u), v);
    {
        std::lock_guard<std::mutex> lk(m);
        if (seen.size() > 3000 || !seen.emplace(key).second) return;
    }
    LOGI("travellog: fam %s id %04X house %d caller %08X lot %d chain:%s", what, X86_MEM32(fam + 8u), v, ret,
         int32_t(X86_MEM32(0x3BC718u)), StackChain(ctx, base, 6).c_str());
}
}  // namespace

X86_FUNC(__imp__sub_00092650);
X86_FUNC(sub_00092650) {
    const uint32_t fam = ctx.ecx, ret = X86_MEM32(ctx.esp);
    __imp__sub_00092650(ctx, base);
    if (TravelLogOn() && fam >= 0x10000u && X86_MEM32(fam) == kFamilyVtable)
        FamilyLog("get", ctx, base, fam, ret, int32_t(ctx.eax));
}

X86_FUNC(__imp__sub_0021C000);
X86_FUNC(sub_0021C000) {
    if (TravelLogOn() && ctx.ecx >= 0x10000u && X86_MEM32(ctx.ecx) == kFamilyVtable)
        FamilyLog("SET", ctx, base, ctx.ecx, X86_MEM32(ctx.esp), int32_t(X86_MEM32(ctx.esp + 4u)));
    __imp__sub_0021C000(ctx, base);
}

// sub_000A1BD0: family manager (vtable +0x90) "family living on lot N", thiscall, [esp+4] = lot,
// ret 4. Lots 1-12 return the story family of the lot (never the player's, id 1) and the player
// comes in as a traveller; lots 13-16 return whichever family has house == N. In story mode nobody
// lives on lots 15 and 16, so they load with no family and the player's Sim never appears (log 091).
// On such an empty free-play lot the player's own family becomes the one living there, with its
// house set to the lot, as when a family lives on a free-play lot: the Sim loads, and the lot is theirs
// to build on and save. The family list is [this+0x58, this+0x5C); [0x3BC294] = player family id.
namespace {
// The family other than the player's that lives on a lot (house == lot), or 0: an Urbz district's locals
// (docs/estudio-urbz-mapas.md, hito 4). The manager [0x34A500] keeps its families in [mgr+0x58, mgr+0x5C).
uint32_t ResidentFamily(uint8_t* base, uint32_t lot) {
    const uint32_t mgr = X86_MEM32(0x34A500u), player = X86_MEM32(0x3BC294u);
    if (!mgr) return 0;
    for (uint32_t p = X86_MEM32(mgr + 0x58u), e = X86_MEM32(mgr + 0x5Cu); p < e; p += 4u) {
        const uint32_t fam = X86_MEM32(p);
        if (fam && X86_MEM32(fam) == kFamilyVtable && X86_MEM32(fam + 8u) != player &&
            X86_MEM32(fam + 0xCu) == lot)
            return fam;
    }
    return 0;
}

// The player's family object ([0x3BC294] = its id), or 0
uint32_t PlayerFamily(uint8_t* base) {
    const uint32_t mgr = X86_MEM32(0x34A500u), player = X86_MEM32(0x3BC294u);
    if (!mgr) return 0;
    for (uint32_t p = X86_MEM32(mgr + 0x58u), e = X86_MEM32(mgr + 0x5Cu); p < e; p += 4u) {
        const uint32_t fam = X86_MEM32(p);
        if (fam && X86_MEM32(fam) == kFamilyVtable && X86_MEM32(fam + 8u) == player) return fam;
    }
    return 0;
}

// sub_000929F0 (family vtable +0x24): is the GUID in the family's member list [fam+0x24, fam+0x28)
bool FamilyHasMember(uint8_t* base, uint32_t fam, uint32_t guid) {
    for (uint32_t p = X86_MEM32(fam + 0x24u), e = X86_MEM32(fam + 0x28u); p < e; p += 4u)
        if (X86_MEM32(p) == guid) return true;
    return false;
}
}  // namespace

X86_FUNC(__imp__sub_000A1BD0);
X86_FUNC(sub_000A1BD0) {
    const uint32_t mgr = ctx.ecx, lot = X86_MEM32(ctx.esp + 4u);
    __imp__sub_000A1BD0(ctx, base);
    const uint32_t player = X86_MEM32(0x3BC294u);
    if (lot < 13u || lot > 28u) return;
    // An Urbz district (17-28) with a family of its own: theirs is the lot's family and the player's comes in
    // as a traveller, as on the story lots 1-12 (UrbzStoryLot sends the player's family there).
    if (lot >= 17u && (ctx.eax == 0 || X86_MEM32(ctx.eax + 8u) == player)) {
        if (const uint32_t fam = ResidentFamily(base, lot)) {
            LOG_FIRST(16, "urbzlot: lot %u is family %X's; the player's family %X comes as a traveller", lot,
                      X86_MEM32(fam + 8u), player);
            ctx.eax = fam;
            return;
        }
    }
    if (ctx.eax != 0) return;  // free-play lots with nobody living there (15-28)
    for (uint32_t p = X86_MEM32(mgr + 0x58u), e = X86_MEM32(mgr + 0x5Cu); p < e; p += 4u) {
        const uint32_t fam = X86_MEM32(p);
        if (!fam || X86_MEM32(fam) != kFamilyVtable || X86_MEM32(fam + 8u) != player) continue;
        LOGI("newlot: lot %u has no family; the player's family %X (house %d) moves in", lot, player,
             int32_t(X86_MEM32(fam + 0xCu)));
        X86_MEM32(fam + 0xCu) = lot;
        ctx.eax = fam;
        return;
    }
    LOGI("newlot: lot %u has no family and the player's family %X was not found", lot, player);
}

// --- 28 lots instead of 16 (docs/estudio-urbz-mapas.md, milestone 1) ------------------------------
// The save is described by the static table 0x324DF0 (entries of 0x18: count, size, offset, total,
// two tags, ended by a zero count). sub_000A4650, run by the static constructor sub_0026F690, fills
// in the offsets and the descriptor 0x3CF0A0 (+0xC blocks, +0x10 total size), and the save image (an
// array of one buffer per block, sub_000A48F0), the size check of a save (0x180539) and every reader
// and writer follow it. Entry 0x324E68 is the lots, 16 x 0x10000 at 0x24000: with 28 the save grows
// from 0x126000 to 0x1E6000 bytes. tools/ports/savegame.py grow converts a save or .NGH once.
//
// The save manager ([0x3B98E4], 0x218 bytes, vtable 0x2FB900, sub_000A5550) keeps the loaded chunks
// of each lot in a table of 6 pointers (SIMI HOUS Arry objt ObjM DUMP, tags at 0x324DD0). The 16
// table pointers sit inline at +0x138, with +0x134 the global table just before them (1-based code
// reads +0x134 + lot*4) and other fields right after. The 28 pointers live here instead, in system
// memory, and every access goes there:
//   loads, skipped and done here: 0xA5C93 0xA5CA3 0xA5EDC 0xA637B 0xA649C 0xA7E01 0xA8128, and
//     sub_000A8470 (edi = manager, esi = lot) runs with edi rebased onto the table;
//   pointer loops (after the lea and the count): free 0xA57CD/0xA57D7, create 0xA5FC0/0xA5FC6,
//     clear 0xA6217/0xA621D, write the dirty lots 0xA8E43.
// Loops over the lots that compare with 16 (0x11 for 1..16 with jb) get the flags of the compare
// with 28 (a hook sees the guest flags and may change them): 0xA5F0A 0xA84F0 0xA8777 0xA8E88 0xA8E95
// 0xA984D 0x6F05A 0x7AEE4 (save and free every lot), 0xA71B4 0xA72B9 (sub_000A70F0 writes the lot
// info section at 0x6000: TATT, then SIMI + HOUS of every lot), 0xA6C3F (its reader sub_000A6A80,
// which takes the pairs in order without checking the count), 0xA654C (sub_000A64C0 frees them) and
// 0xA2B15 (sub_000A2B10, lot info for lots 1..N).
// The first 16 table pointers are also copied inline once the manager creates them, so a reader
// missed here still finds lots 1-16 where it used to.
namespace lots28 {
constexpr uint32_t kLots = 28, kOldLots = 16;
constexpr uint32_t kLayoutLots = 0x324E68u, kLayoutBlocks = 0x3CF0ACu, kLayoutTotal = 0x3CF0B0u;
std::mutex g_m;
std::map<uint32_t, uint32_t> g_tables;  // manager -> its 28 lot table pointers, in system memory

uint32_t Table(uint32_t mgr) {
    std::lock_guard<std::mutex> lk(g_m);
    uint32_t& t = g_tables[mgr];
    if (!t) {
        t = mem::AllocSystem(kLots * 4u, 16);
        LOGI("lots28: manager %08X keeps its %u lot tables at %08X", mgr, kLots, t);
    }
    return t;
}

// [mgr + idx*4 + disp]: disp 0x138 with a 0-based lot, 0x134 with a 1-based one (0 = global table)
uint32_t Load(uint8_t* base, uint32_t mgr, uint32_t idx, uint32_t disp) {
    const int64_t slot = int64_t(int32_t(idx)) + (int64_t(disp) - 0x138) / 4;
    if (slot < 0 || slot >= int64_t(kLots)) {
        if (slot >= int64_t(kLots)) LOG_FIRST(8, "lots28: lot table index %lld out of range (manager %08X)", (long long)slot, mgr);
        return X86_MEM32(mgr + idx * 4u + disp);
    }
    return X86_MEM32(Table(mgr) + uint32_t(slot) * 4u);
}

void Cmp(X86Context& ctx, uint32_t a, uint32_t b) {  // the flags of cmp a, b
    const uint32_t r = a - b;
    ctx.cf = a < b;
    ctx.zf = r == 0;
    ctx.sf = r >> 31;
    ctx.of = ((a ^ b) & (a ^ r)) >> 31;
    ctx.pf = X86_PARITY(r);
}
}  // namespace lots28

X86_FUNC(__imp__sub_0026F690);
X86_FUNC(sub_0026F690) {
    X86_MEM32(lots28::kLayoutLots) = lots28::kLots;
    __imp__sub_0026F690(ctx, base);
    LOGI("lots28: save layout with %u lots: %u blocks, %#x bytes", X86_MEM32(lots28::kLayoutLots),
         X86_MEM32(lots28::kLayoutBlocks), X86_MEM32(lots28::kLayoutTotal));
}

// sub_000A5F20([esp+4] = manager, ret 4) creates the global, lot and user tables
X86_FUNC(__imp__sub_000A5F20);
X86_FUNC(sub_000A5F20) {
    const uint32_t mgr = X86_MEM32(ctx.esp + 4u);
    __imp__sub_000A5F20(ctx, base);
    const uint32_t t = lots28::Table(mgr);
    for (uint32_t i = 0; i < lots28::kOldLots; ++i) X86_MEM32(mgr + 0x138u + 4u * i) = X86_MEM32(t + 4u * i);
    LOG_FIRST(40, "lots28: manager %08X creates its tables (lot 1 %08X, lot 28 %08X)", mgr, X86_MEM32(t),
              X86_MEM32(t + 4u * (lots28::kLots - 1u)));
}

// sub_000A56E0 (ecx = manager): the save manager's destructor (sub_001136F0 keeps one on a thread's
// stack, so the same address comes back). Logged for test 120 only.
X86_FUNC(__imp__sub_000A56E0);
X86_FUNC(sub_000A56E0) {
    LOG_FIRST(40, "lots28: manager %08X destroyed", ctx.ecx);
    __imp__sub_000A56E0(ctx, base);
}

// sub_000A8470(edi = manager, esi = lot 1..N) frees the lot's Arry/objt/ObjM/DUMP chunks; edi is
// only its table base ([edi+esi*4+0x134], 8 times)
X86_FUNC(__imp__sub_000A8470);
X86_FUNC(sub_000A8470) {
    const uint32_t mgr = ctx.edi, lot = ctx.esi;
    if (lot < 1u || lot > lots28::kLots) { __imp__sub_000A8470(ctx, base); return; }
    ctx.edi = lots28::Table(mgr) - 0x138u;  // + lot*4 + 0x134 = table[lot - 1]
    __imp__sub_000A8470(ctx, base);
    ctx.edi = mgr;
}

#define LOTS28_LOAD(fn, dst, mgr, idx, disp) \
    bool fn(X86Context& ctx, uint8_t* base) { ctx.dst = lots28::Load(base, ctx.mgr, ctx.idx, disp); return true; }
LOTS28_LOAD(Lots28LoadA5C93, eax, ebx, edi, 0x134u)
LOTS28_LOAD(Lots28LoadA5CA3, edx, ebx, edi, 0x134u)
LOTS28_LOAD(Lots28LoadA5EDC, ecx, edi, eax, 0x138u)
LOTS28_LOAD(Lots28LoadA637B, eax, esi, edx, 0x138u)
LOTS28_LOAD(Lots28LoadA649C, ecx, ecx, eax, 0x138u)
LOTS28_LOAD(Lots28LoadA7E01, eax, edi, eax, 0x134u)
LOTS28_LOAD(Lots28LoadA8128, eax, esi, ecx, 0x134u)
#undef LOTS28_LOAD

void Lots28FreeBase(X86Context& ctx, uint8_t*) { ctx.eax = lots28::Table(ctx.ebx); }     // 0xA57CD lea eax, [ebx+0x138]
void Lots28FreeCount(X86Context& ctx, uint8_t* base) { X86_MEM32(ctx.esp + 0x14u) = lots28::kLots; }  // 0xA57D7
void Lots28CreateBase(X86Context& ctx, uint8_t*) { ctx.edi = lots28::Table(ctx.esi); }   // 0xA5FC0 lea edi, [esi+0x138]
void Lots28CreateCount(X86Context& ctx, uint8_t* base) { X86_MEM32(ctx.esp + 0xCu) = lots28::kLots; }  // 0xA5FC6
void Lots28ClearBase(X86Context& ctx, uint8_t*) { ctx.edi = lots28::Table(ctx.ebx); }    // 0xA6217 lea edi, [ebx+0x138]
void Lots28ClearCount(X86Context& ctx, uint8_t*) { ctx.ebp = lots28::kLots; }            // 0xA621D mov ebp, 0x10
void Lots28DirtyBase(X86Context& ctx, uint8_t*) { ctx.eax = lots28::Table(ctx.ebp); }    // 0xA8E43 lea eax, [ebp+0x138]

void Lots28CmpEax(X86Context& ctx, uint8_t*) { lots28::Cmp(ctx, ctx.eax, lots28::kLots); }
void Lots28CmpEbx(X86Context& ctx, uint8_t*) { lots28::Cmp(ctx, ctx.ebx, lots28::kLots); }
void Lots28CmpEsi(X86Context& ctx, uint8_t*) { lots28::Cmp(ctx, ctx.esi, lots28::kLots); }
void Lots28CmpEdi(X86Context& ctx, uint8_t*) { lots28::Cmp(ctx, ctx.edi, lots28::kLots); }

// 0x7AA53 (loading a save) and 0x7B90D (travelling), cmp eax, 0xD with eax = the destination lot: below 13
// [0x34A500]->+0xC4 (sub_000D9330, returns the manager) and sub_000A2400(lot) give the player's family that
// house, and it comes in as a traveller to the lot's own family. An Urbz district (17-28) with a family of
// its own (its locals) takes that path too; without one it stays the player's own lot (sub_000A1BD0).
void UrbzStoryLot(X86Context& ctx, uint8_t* base) {
    const uint32_t lot = ctx.eax;
    if (lot < 17u || lot > 28u) return;
    const uint32_t resident = ResidentFamily(base, lot);
    if (TravelLogOn())
        LOGI("urbzlot: story-lot lot %u resident %X player %X", lot,
             resident ? X86_MEM32(resident + 8u) : 0u, X86_MEM32(0x3BC294u));
    if (resident) lots28::Cmp(ctx, 0u, 1u);  // "less"
}

// sub_000A1980 case 1 (person data 1 of a neighbour, "member of the lot's family"), at 0xA1A57: eax = the
// lot's family ([0x34A508]->+0x18), ecx = the neighbour's GUID, and family->+0x24 (sub_000929F0) answers.
// The tree scenario_sg 0x2032 "Create and Place Players" creates on free-play lots (> 12) only the members of
// the lot's family, next to the object 0xCED26913. On an Urbz district with locals of its own the player's
// family came as travellers (UrbzStoryLot), so its members count as the lot's too and are created as well.
void UrbzTraveller(X86Context& ctx, uint8_t* base) {
    const uint32_t fam = ctx.eax, guid = ctx.ecx;
    if (!fam || X86_MEM32(fam) != kFamilyVtable) return;
    const uint32_t lot = X86_MEM32(fam + 0xCu), family_id = X86_MEM32(fam + 8u);
    if (lot < 17u || lot > 28u || family_id == X86_MEM32(0x3BC294u)) return;
    const bool resident_member = FamilyHasMember(base, fam, guid);
    const uint32_t pf = PlayerFamily(base);
    const bool player_member = pf && FamilyHasMember(base, pf, guid);
    if (TravelLogOn()) {
        static std::atomic<int> n{0};
        if (n.fetch_add(1) < 100)
            LOGI("urbzlot: traveller-check lot %u family %X guid %08X player-family %X resident-member %u player-member %u",
                 lot, family_id, guid, pf ? X86_MEM32(pf + 8u) : 0u, resident_member ? 1u : 0u,
                 player_member ? 1u : 0u);
    }
    if (resident_member || !player_member) return;
    LOG_FIRST(16, "urbzlot: lot %u (family %X): the player's Sim %08X counts as one of the lot's", lot,
              family_id, guid);
    ctx.eax = pf;  // the lookup runs on the player's family
}
void Lots28CmpEsiPast(X86Context& ctx, uint8_t*) { lots28::Cmp(ctx, ctx.esi, lots28::kLots + 1u); }  // was 0x11
void Lots28CmpEsp14(X86Context& ctx, uint8_t* base) { lots28::Cmp(ctx, X86_MEM32(ctx.esp + 0x14u), lots28::kLots); }

// Part 2 (lot 17 reachable). The "house NN" clamps (cmp reg, 0x0F before a key load): flags of
// cmp reg, 27, so lots 17-28 keep their index for HouseKeyEdi/HouseKeyEax.
void HouseKeyCmpEax(X86Context& ctx, uint8_t*) { lots28::Cmp(ctx, ctx.eax, housekeys::kLots - 1u); }
void HouseKeyCmpEsi(X86Context& ctx, uint8_t*) { lots28::Cmp(ctx, ctx.esi, housekeys::kLots - 1u); }

// Free-play lots are 13..16 (cmp reg, 0x0D / jl, cmp reg, 0x10 / jg): lots 17-28 are free-play too.
// 0x47F62 (sub_00047EB0, run by sub_0006EF30 when leaving a lot; suspected for log 124, where the
// load of lot 17 never started: the trace below says), 0x92B88 (sub_00092B00), 0xA0F60 (sub_000A0E95, family
// loop). 0x484B2 stays: a 4-entry jump table follows ("#freeplay1-4"; 17+ already use "#house%02d").
void Lots28CmpEbp(X86Context& ctx, uint8_t*) { lots28::Cmp(ctx, ctx.ebp, lots28::kLots); }

// travellog: entry and exit of the travel path (first calls only), to see where a load stops
#define TRAVEL_TRACE_HOOK(fn)                                                                         \
    X86_FUNC(__imp__##fn);                                                                              \
    X86_FUNC(fn) {                                                                                      \
        static std::atomic<int> n{0};                                                                   \
        const bool log = TravelLogOn() && n.fetch_add(1) < 60;                                          \
        const uint32_t ret = X86_MEM32(ctx.esp);                                                        \
        if (log) LOGI("trace: > %s caller %08X eax %X ecx %X esi %X a1 %X a2 %X lot now %u", #fn, ret,  \
                      ctx.eax, ctx.ecx, ctx.esi, X86_MEM32(ctx.esp + 4u), X86_MEM32(ctx.esp + 8u),     \
                      X86_MEM32(0x3BC718u));                                                            \
        __imp__##fn(ctx, base);                                                                         \
        if (log) LOGI("trace: < %s eax %X", #fn, ctx.eax);                                              \
    }
TRAVEL_TRACE_HOOK(sub_0006EF30)
TRAVEL_TRACE_HOOK(sub_00047EB0)
TRAVEL_TRACE_HOOK(sub_000A8DB0)
TRAVEL_TRACE_HOOK(sub_000A7DE0)
TRAVEL_TRACE_HOOK(sub_00020B60)
TRAVEL_TRACE_HOOK(sub_0002E860)
TRAVEL_TRACE_HOOK(sub_0007FEB0)
#undef TRAVEL_TRACE_HOOK

// sub_000830E0([esp+4] = frame time): every frame, method +0x10 of each active game state in the
// vector at [0x34A4C8] (+0 begin, +4 end). travellog: the list (vtable, +0x1C substate, controller
// +0x0C with its +0x80/+0x84) whenever it changes, to see which state a load waits in.
X86_FUNC(__imp__sub_000830E0);
X86_FUNC(sub_000830E0) {
    if (TravelLogOn()) {
        static std::string last;
        static int changes = 0;
        std::string s;
        // image and game heap only: other addresses may not be mapped
        auto ok = [](uint32_t a) { return (a >= 0x10000u && a < 0x1000000u) || (a >= 0x80000000u && a < 0x84000000u); };
        if (const uint32_t v = X86_MEM32(0x34A4C8u); ok(v)) {
            for (uint32_t p = X86_MEM32(v), e = X86_MEM32(v + 4u), k = 0; p < e && k < 12; p += 4u, ++k) {
                const uint32_t st = X86_MEM32(p);
                char b[96];
                if (!ok(st)) { std::snprintf(b, sizeof b, " [%08X]", st); s += b; continue; }
                const uint32_t ctl = X86_MEM32(st + 0xCu);
                std::snprintf(b, sizeof b, " [vt %08X sub %u ctl %08X", X86_MEM32(st), X86_MEM32(st + 0x1Cu), ctl);
                s += b;
                if (ok(ctl)) {
                    std::snprintf(b, sizeof b, " 80=%u 84=%u 7C=%u", X86_MEM32(ctl + 0x80u), X86_MEM32(ctl + 0x84u), X86_MEM8(ctl + 0x7Cu));
                    s += b;
                }
                s += "]";
            }
        }
        if (s != last && changes < 400) {
            ++changes;
            last = s;
            LOGI("trace: states%s (lot now %u)", s.c_str(), X86_MEM32(0x3BC718u));
        }
    }
    __imp__sub_000830E0(ctx, base);
}

// 0x2F79D mov eax, [eax+0x48]: the lot indexes 0x324300 (16 x 12 bytes) with no clamp; lots 17-28
// use lot 16's entry, as the clamped copy at 0x2EB63 already does
void Lots28ClampLot16(X86Context& ctx, uint8_t*) { if (int32_t(ctx.eax) > int32_t(lots28::kOldLots)) ctx.eax = lots28::kOldLots; }

// 0x7DC14 mov eax, [eax*4+0x324A80]: intro camera name of the lot (0-based, 16 entries; 13-16 are
// null). Lots 17-28 have none either.
bool Lots28CamIntro(X86Context& ctx, uint8_t*) {
    if (ctx.eax < lots28::kOldLots) return false;
    ctx.eax = 0;
    return true;
}

// --- Diagnostic: blocks freed twice in the small-block allocator (test 120) ------------------------
// The allocator ([0x354044]: 8 zones of 0x28 bytes from +0x08; zone +4 first block, +8 free list
// head, +0xC block count, +0x10 block size, +0x18 lock) frees a block by tagging it 'FREE' and
// pushing it on its zone's list, inline in many functions and in sub_001B6C40, always holding the
// zone's lock. Log 119 closed with a cycle in the 16-byte zone's list (a block freed twice, then
// handed out twice). Before every tag write (sites listed by tools/poolcheck_gen.py in
// poolcheck_sites.inc and config/game_pal.toml) a block that is already on its list is logged with
// the site and the call chain, then taken off the list so the push that follows leaves it there
// once. SIMS2_POOLCHECK=0 turns the check off.
namespace poolcheck {
constexpr uint32_t kFree = 0x45455246u;  // 'FREE'

bool On() {
    static const bool on = [] { const char* v = std::getenv("SIMS2_POOLCHECK"); return !(v && std::strcmp(v, "0") == 0); }();
    return on;
}

void Check(X86Context& ctx, uint8_t* base, uint32_t node, uint32_t site) {
    if (node < 0x10000u || X86_MEM32(node) != kFree || !On()) return;
    const uint32_t mgr = X86_MEM32(0x354044u);
    if (!mgr) return;
    for (uint32_t k = 0; k < 8; ++k) {
        const uint32_t z = mgr + 0x08u + k * 0x28u;
        const uint32_t first = X86_MEM32(z + 4u), count = X86_MEM32(z + 0xCu), size = X86_MEM32(z + 0x10u);
        if (!size || node < first || node >= first + count * size) continue;
        const auto block = [&](uint32_t p) { return p >= first && p < first + count * size && (p - first) % size == 0; };
        uint32_t prev = 0, p = X86_MEM32(z + 8u), n = 0;
        while (p != node && block(p) && n++ < count) {
            prev = p;
            p = X86_MEM32(p + 4u);
        }
        static std::atomic<int> logged{0};
        const bool say = logged.fetch_add(1) < 40;
        if (p != node) {  // tagged but not reachable: the list is already damaged
            if (say)
                LOGE("poolcheck: block %08X (%u bytes) freed at %06X is tagged FREE but not on its list (head %08X, "
                     "walk stopped at %08X after %u), lot %d; chain:%s", node, size, site, X86_MEM32(z + 8u), p, n,
                     int32_t(X86_MEM32(0x3BC718u)), StackChain(ctx, base, 10).c_str());
            return;
        }
        if (say)
            LOGE("poolcheck: DOUBLE FREE of %08X (%u-byte zone %08X) at %06X, lot %d, words %08X %08X %08X %08X; chain:%s",
                 node, size, z, site, int32_t(X86_MEM32(0x3BC718u)), X86_MEM32(node), X86_MEM32(node + 4u),
                 X86_MEM32(node + 8u), X86_MEM32(node + 12u), StackChain(ctx, base, 10).c_str());
        X86_MEM32(prev ? prev + 4u : z + 8u) = X86_MEM32(node + 4u);  // off the list; the push adds it once
        return;
    }
}
}  // namespace poolcheck

#define POOLCHECK_SITE(addr, reg) \
    void PoolCheck_##addr(X86Context& ctx, uint8_t* base) { poolcheck::Check(ctx, base, ctx.reg, 0x##addr); }
#include "poolcheck_sites.inc"
#undef POOLCHECK_SITE

// --- First-person camera, toggled with R3 (Ctrl on the keyboard) in Live mode ---------------------
// Static map in docs/estudio-primera-persona.md. Camera of player 1 = [0x3BC2B0] (vtable 0x2F5D50):
// +4 params (0x3BB030 + p*0x19C: +0x64/+0x68 FOV min/max, +0xC0/+0xCC the base direction's two
// points), +0x418 eye, +0x43C target, +0x44C yaw (degrees), +0x3CC 1 = follows the Sim. Update
// sub_00022DE0 (ecx = cam) runs rotate sub_00022FD0 (eax = cam) and zoom sub_00023230, then builds
// the view in sub_00025450 (eax = cam, [esp+4] = view, ret 4), which the render pass calls again
// per viewport: LookAt sub_001C5CD0 (ecx = view+0xE0, edx = &eye, eax = &target, esi = &up),
// inverse sub_001C5340 (ecx = view+0xE0, edx = view+0xA0), finalise sub_001CF150 (eax = view).
// Z is up, 1 unit = 1 tile. The followed Sim is [0x3BC43C]; its model = sim->vf[0xC0](), and
// model->vf[0x6C](idx, &out) (ret 8) gives the position (idx 2) and an upper point (idx 1).
// While on, the view is rebuilt after every sub_00025450 from the Sim's head, the right stick looks
// (no orbit rotate/zoom), the orbit yaw is kept on the look heading (direct control walks relative
// to the camera), the near plane drops to 0.08 and the FOV is fixed. SIMS2_FPLOG=1 traces it.
X86_FUNC(sub_001C5CD0);
X86_FUNC(sub_001C5340);
X86_FUNC(sub_001CF150);
namespace fp {
constexpr uint32_t kCam = 0x3BC2B0u, kSim = 0x3BC43Cu, kScript = 0x3BC498u;
constexpr float kPi = 3.14159265f, kFov = 72.0f, kNear = 0.08f;
bool g_on = false, g_active = false, g_r3 = false, g_eye_ok = false, g_in_update = false;
float g_h = 0.0f, g_pitch = 0.0f, g_s = 1.0f, g_off = 0.0f;  // heading = base + s*yaw + off
float g_eye[3] = {}, g_fov[2] = {};
uint32_t g_frames = 0;

bool LogOn() {
    static const bool on = [] { const char* v = std::getenv("SIMS2_FPLOG"); return v && std::strcmp(v, "0") != 0; }();
    return on;
}
float Wrap(float a) {
    while (a > kPi) a -= 2.0f * kPi;
    while (a < -kPi) a += 2.0f * kPi;
    return a;
}
float Stick(int16_t v) {  // deadzone 0.15, then v*|v| for fine aim near the centre
    float f = std::clamp(float(v) / 32767.0f, -1.0f, 1.0f);
    const float a = std::fabs(f);
    if (a < 0.15f) return 0.0f;
    f = (a - 0.15f) / 0.85f * (f < 0 ? -1.0f : 1.0f);
    return f * std::fabs(f);
}
float BaseHeading(uint8_t* base, uint32_t cam) {
    const uint32_t p = X86_MEM32(cam + 4u);
    return std::atan2(X86_MEMF32(p + 0xD0u) - X86_MEMF32(p + 0xC4u), X86_MEMF32(p + 0xCCu) - X86_MEMF32(p + 0xC0u));
}
bool Eligible(uint8_t* base, uint32_t cam) {
    if (cam != X86_MEM32(kCam) || X86_MEM32(cam + 0x3CCu) != 1u) return false;  // Live, following the Sim
    const uint32_t shot = X86_MEM32(cam + 0x544u);
    if (shot >= 1u && shot <= 4u) return false;                                 // scripted shot
    const uint32_t s = X86_MEM32(kScript);
    if (s) {
        const uint32_t v = X86_MEM32(s + 0x160u);
        if (v != 0u && v != 8u) return false;                                   // transition camera
    }
    return true;
}

// sim->vf[0xC0]() -> model; model->vf[0x6C](idx, out) for idx 0..2 into out[idx]; false if no Sim
bool SimPoints(X86Context& ctx, uint8_t* base, float out[3][4]) {
    const uint32_t sim = X86_MEM32(kSim);
    if (!sim || !X86_MEM32(sim)) return false;
    const X86Context saved = ctx;
    ctx.esp = (ctx.esp - 0x100u) & ~0xFu;
    const uint32_t buf = ctx.esp + 0x40u;  // above every push below
    X86_PUSH32(0u);
    ctx.ecx = sim;
    x86_icall(ctx, base, X86_MEM32(X86_MEM32(sim) + 0xC0u));
    const uint32_t model = ctx.eax;
    const bool ok = model && X86_MEM32(model);
    for (uint32_t idx = 0; ok && idx < 3u; ++idx) {
        for (uint32_t k = 0; k < 4u; ++k) X86_MEM32(buf + idx * 16u + k * 4u) = 0x7FC00000u;  // NaN
        X86_PUSH32(buf + idx * 16u);
        X86_PUSH32(idx);
        X86_PUSH32(0u);
        ctx.ecx = model;
        x86_icall(ctx, base, X86_MEM32(X86_MEM32(model) + 0x6Cu));
    }
    ctx = saved;
    if (!ok) return false;
    for (uint32_t i = 0; i < 3u; ++i)
        for (uint32_t k = 0; k < 4u; ++k) out[i][k] = X86_MEMF32(buf + i * 16u + k * 4u);
    return std::isfinite(out[2][0]) && std::isfinite(out[2][1]) && std::isfinite(out[2][2]);
}

void Begin(uint8_t* base, uint32_t cam) {
    // heading of the current view; the orbit yaw field maps to it as base + s*yaw + off
    const float ex = X86_MEMF32(cam + 0x418u), ey = X86_MEMF32(cam + 0x41Cu);
    const float tx = X86_MEMF32(cam + 0x43Cu), ty = X86_MEMF32(cam + 0x440u);
    const float obs = std::atan2(ty - ey, tx - ex), hb = BaseHeading(base, cam);
    const float yaw = X86_MEMF32(cam + 0x44Cu) * kPi / 180.0f;
    float err[2][2];
    for (int si = 0; si < 2; ++si)
        for (int oi = 0; oi < 2; ++oi)
            err[si][oi] = std::fabs(Wrap(hb + (si ? -1.0f : 1.0f) * yaw + (oi ? kPi : 0.0f) - obs));
    const float best_p = std::min(err[0][0], err[0][1]), best_m = std::min(err[1][0], err[1][1]);
    const int si = best_m < best_p ? 1 : 0;
    g_s = si ? -1.0f : 1.0f;
    g_off = err[si][1] < err[si][0] ? kPi : 0.0f;
    g_h = obs;
    g_pitch = -0.08f;
    g_eye_ok = false;
    const uint32_t p = X86_MEM32(cam + 4u);
    g_fov[0] = X86_MEMF32(p + 0x64u);
    g_fov[1] = X86_MEMF32(p + 0x68u);
    LOGI("first person: on (view heading %.1f, yaw %.1f, base %.1f -> sign %+.0f offset %.0f; error + %.2f, - %.2f%s)",
         obs * 180.0f / kPi, yaw * 180.0f / kPi, hb * 180.0f / kPi, g_s, g_off * 180.0f / kPi, best_p, best_m,
         std::fabs(best_p - best_m) < 0.15f ? " AMBIGUOUS" : "");
}
void End(uint8_t* base, uint32_t cam) {
    const uint32_t p = X86_MEM32(cam + 4u);
    X86_MEMF32(p + 0x64u) = g_fov[0];
    X86_MEMF32(p + 0x68u) = g_fov[1];
    LOGI("first person: normal camera");
}

// once per Live update, before the camera update
void Frame(X86Context& ctx, uint8_t* base, uint32_t cam) {
    const input::Pad pad = input::Poll(0);
    const bool r3 = (pad.buttons & 0x80u) != 0;
    if (r3 && !g_r3) {
        g_on = !g_on;
        LOGI("first person: %s (R3)", g_on ? "requested" : "off");
    }
    g_r3 = r3;
    const bool want = g_on && Eligible(base, cam);
    if (want && !g_active) Begin(base, cam);
    if (!want && g_active) End(base, cam);
    g_active = want;
    if (!g_active) return;

    const float dt = std::clamp(float(g_dt.load(std::memory_order_relaxed)), 0.0f, 0.1f);
    g_h = Wrap(g_h - Stick(pad.rx) * 2.6f * dt);  // stick right turns right (clockwise from above)
    g_pitch = std::clamp(g_pitch + Stick(pad.ry) * 1.8f * dt, -1.35f, 1.35f);
    float yaw = std::fmod((g_h - BaseHeading(base, cam) - g_off) * g_s * 180.0f / kPi, 360.0f);
    if (yaw < 0.0f) yaw += 360.0f;
    X86_MEMF32(cam + 0x44Cu) = yaw;  // the orbit (and the walk direction) follows the look heading
    const uint32_t p = X86_MEM32(cam + 4u);
    X86_MEMF32(p + 0x64u) = kFov;
    X86_MEMF32(p + 0x68u) = kFov;
}

// the eye from the Sim's points, at every view build: the render pass builds after the Sim moved,
// so the eye never trails the head while walking (log 102: with the eye taken before the move and
// smoothed 60 ms the user saw the Sim's own head when walking). Only the height is smoothed.
void UpdateEye(X86Context& ctx, uint8_t* base) {
    const float dt = std::clamp(float(g_dt.load(std::memory_order_relaxed)), 0.0f, 0.1f);
    float pt[3][4];
    if (!SimPoints(ctx, base, pt)) return;
    const float* foot = pt[2];
    const float* top = pt[1];
    const bool top_ok = std::isfinite(top[0]) && std::isfinite(top[1]) && std::isfinite(top[2]) &&
                        top[2] - foot[2] > 0.4f && top[2] - foot[2] < 2.6f &&
                        std::hypot(top[0] - foot[0], top[1] - foot[1]) < 1.2f;
    const float raw_z = top_ok ? top[2] - 0.04f : foot[2] + 1.6f;
    g_eye[0] = (top_ok ? top[0] : foot[0]) + 0.28f * std::cos(g_h);  // ahead of the face: no head or hair in view
    g_eye[1] = (top_ok ? top[1] : foot[1]) + 0.28f * std::sin(g_h);
    // two view builds per frame (update and render): half the frame's time each
    const float k = g_eye_ok ? 1.0f - std::exp(-0.5f * dt / 0.05f) : 1.0f;
    g_eye[2] += (raw_z - g_eye[2]) * k;
    g_eye_ok = true;
    if (++g_frames % 120u == 1u && (LogOn() || g_frames == 1u))
        LOGI("first person: p0 %.2f %.2f %.2f | top %.2f %.2f %.2f | foot %.2f %.2f %.2f | %s | eye %.2f %.2f %.2f h %.1f pitch %.1f",
             pt[0][0], pt[0][1], pt[0][2], top[0], top[1], top[2], foot[0], foot[1], foot[2],
             top_ok ? "head" : "foot+1.55", g_eye[0], g_eye[1], g_eye[2], g_h * 180.0f / kPi, g_pitch * 180.0f / kPi);
}

void BuildView(X86Context& ctx, uint8_t* base, uint32_t view) {
    const X86Context saved = ctx;
    ctx.esp = (ctx.esp - 0x100u) & ~0xFu;
    const uint32_t buf = ctx.esp + 0x40u;
    const float c = std::cos(g_pitch);
    const float f[3] = {c * std::cos(g_h), c * std::sin(g_h), std::sin(g_pitch)};
    for (uint32_t i = 0; i < 3u; ++i) {
        X86_MEMF32(buf + 4u * i) = g_eye[i];
        X86_MEMF32(buf + 0x10u + 4u * i) = g_eye[i] + f[i];
        X86_MEMF32(buf + 0x20u + 4u * i) = i == 2u ? 1.0f : 0.0f;
    }
    X86_PUSH32(0u);
    ctx.ecx = view + 0xE0u;
    ctx.edx = buf;
    ctx.eax = buf + 0x10u;
    ctx.esi = buf + 0x20u;
    sub_001C5CD0(ctx, base);
    X86_PUSH32(0u);
    ctx.ecx = view + 0xE0u;
    ctx.edx = view + 0xA0u;
    sub_001C5340(ctx, base);
    X86_PUSH32(0u);
    ctx.eax = view;
    sub_001CF150(ctx, base);
    ctx = saved;
}
}  // namespace fp

X86_FUNC(__imp__sub_00022DE0);
X86_FUNC(sub_00022DE0) {
    const uint32_t cam = ctx.ecx;
    const bool p1 = cam && cam == X86_MEM32(fp::kCam);
    if (p1) fp::Frame(ctx, base, cam);
    fp::g_in_update = p1 && fp::g_active;
    __imp__sub_00022DE0(ctx, base);
    fp::g_in_update = false;
}

// orbit rotate and zoom: skipped while first person is on (al = 0, plain ret)
X86_FUNC(__imp__sub_00022FD0);
X86_FUNC(sub_00022FD0) {
    if (fp::g_in_update) { ctx.eax &= ~0xFFu; ctx.esp += 4u; return; }
    __imp__sub_00022FD0(ctx, base);
}
X86_FUNC(__imp__sub_00023230);
X86_FUNC(sub_00023230) {
    if (fp::g_in_update) { ctx.eax &= ~0xFFu; ctx.esp += 4u; return; }
    __imp__sub_00023230(ctx, base);
}

// near plane (esi = cam, result in xmm0)
X86_FUNC(__imp__sub_000229D0);
X86_FUNC(sub_000229D0) {
    const uint32_t cam = ctx.esi;
    __imp__sub_000229D0(ctx, base);
    if (fp::g_active && cam == X86_MEM32(fp::kCam)) ctx.xmm[0].f[0] = fp::kNear;
}

X86_FUNC(__imp__sub_00025450);
X86_FUNC(sub_00025450) {
    const uint32_t cam = ctx.eax, view = X86_MEM32(ctx.esp + 4u);
    __imp__sub_00025450(ctx, base);
    if (!fp::g_active || !view || cam != X86_MEM32(fp::kCam)) return;
    fp::UpdateEye(ctx, base);
    if (fp::g_eye_ok) fp::BuildView(ctx, base, view);
}

// Development options. sub_00042D90 (the settings constructor, called once from 0x26E70A) clears the
// flag bytes of the settings block 0x3BC380, and sub_00043B70 registers them by name through
// sub_0002A1B0 (sub_0002C970 records the pointer, never a value). Setting the bytes after it turns on
// what the final console build left off:
// - enable_development_menu +0x367: the main menu shows "MMU_Development_Menu" on the X button
//   (the menu script reader at 0x144E73..0x146C3D): district and lot selector, Author Mode.
// - god_mode +0x365, enable_all_player_cheats +0x366 (globals 0x2E/0x2F read 0xFFFF, 0xF25B1) and
//   enable_edith_debug_interactions +0x359 (the pie menu shows debug interactions, 0xD41A4): the
//   cheat gnome zz_move_a__tron (GUID 0x61B89983, on every lot) offers its ~70 debug actions.
namespace devopts {
extern bool g_dev_menu, g_debug_gnome;  // src/common/game_info.cpp, settings.toml
}
X86_FUNC(__imp__sub_00043B70);
X86_FUNC(sub_00043B70) {
    __imp__sub_00043B70(ctx, base);
    constexpr uint32_t kSettings = 0x3BC380u;
    if (devopts::g_dev_menu) X86_MEM8(kSettings + 0x367u) = 1;
    if (devopts::g_debug_gnome) {
        X86_MEM8(kSettings + 0x365u) = 1;
        X86_MEM8(kSettings + 0x366u) = 1;
        X86_MEM8(kSettings + 0x359u) = 1;
    }
    LOGI("devopts: dev_menu %d, debug_gnome %d (settings %08X)", int(devopts::g_dev_menu),
         int(devopts::g_debug_gnome), X86_MEM32(0x34A4F4u));
}

// ---------------------------------------------------------------------------------------------------
// objmtrace (SIMS2_OBJMTRACE=1, docs/estudio-urbz-mapas.md, hito 3 paso 2): while a lot's ObjM chunk is
// read (the call at 0xBCEFD), log every stream helper call: who called, how many values, and the stream
// state. The helpers serialize both ways (mode at stream+0xC); field coding is sub_000EA450.
//   EA620 / EA6E0 / EA7D0: N bytes / shorts / ints (eax = destination, esi = stream, [esp+4] = N)
//   EA450: one field (eax = stream, [esp+4] = width table), logged only from outside the helpers
//   EA990: stream in ecx
namespace objmtrace {
bool g_on = false;
bool Enabled() {
    static const bool on = [] { const char* v = std::getenv("SIMS2_OBJMTRACE"); return v && std::strcmp(v, "0") != 0; }();
    return on;
}
void Log(const char* fn, uint8_t* base, uint32_t ret, uint32_t st, uint32_t n) {
    LOGI("objm: %s ret %08X n %u st %08X mode %u enc %02X%02X%02X +4 %08X +8 %08X +14 %08X +18 %08X +1C %08X",
         fn, ret, n, st, X86_MEM32(st + 0xCu), X86_MEM8(st + 0x10u), X86_MEM8(st + 0x11u), X86_MEM8(st + 0x12u),
         X86_MEM32(st + 4u), X86_MEM32(st + 8u), X86_MEM32(st + 0x14u), X86_MEM32(st + 0x18u), X86_MEM32(st + 0x1Cu));
}
}  // namespace objmtrace

void ObjmTraceOn(X86Context& ctx, uint8_t*) {
    if (!objmtrace::Enabled()) return;
    objmtrace::g_on = true;
    LOGI("objm: begin (handler %08X)", ctx.ecx);
}
void ObjmTraceOff(X86Context&, uint8_t*) {
    if (objmtrace::g_on) LOGI("objm: end");
    objmtrace::g_on = false;
}
#define OBJM_TRACE(fn, name, streg, count)                                                         \
    void fn(X86Context& ctx, uint8_t* base) {                                                      \
        if (!objmtrace::g_on) return;                                                              \
        objmtrace::Log(name, base, X86_MEM32(ctx.esp), ctx.streg, count);                          \
    }
OBJM_TRACE(ObjmTraceBytes, "bytes", esi, X86_MEM32(ctx.esp + 4u))
OBJM_TRACE(ObjmTraceShorts, "shorts", esi, X86_MEM32(ctx.esp + 4u))
OBJM_TRACE(ObjmTraceInts, "ints", esi, X86_MEM32(ctx.esp + 4u))
OBJM_TRACE(ObjmTraceEA990, "ea990", ecx, 0u)
#undef OBJM_TRACE
void ObjmTraceField(X86Context& ctx, uint8_t* base) {
    if (!objmtrace::g_on) return;
    const uint32_t ret = X86_MEM32(ctx.esp);
    if (ret >= 0xEA400u && ret < 0xEAB00u) return;
    objmtrace::Log("field", base, ret, ctx.eax, X86_MEM32(ctx.esp + 4u));
}

// --- wallcut: a wall-mounted object without a drawable does not cut its wall ---
// sub_00034380 builds a wall piece (sub_00032D20): for a wall side of type 3/5/6/0xF/0x17 it finds the
// object on that tile with a wall-cut component, reads its definition (+0xA2 = cut row of the tables at
// 0x324568/0x32458C) and stores the cut into the object's drawable: [vbase+0x48]() then [eax+0xC].
// sub_00099BB0 (the +0x48 slot) returns null when the object has no drawable yet; a ported Urbz door
// (door_neon, door_japanese on door_plain) did, and the game wrote to 0xC (logs 134, 144-146). Skip the
// store (to 0x347A5, the function's tail) and log the object, instead of crashing the lot load.
namespace wallcut {
int g_logged = 0;
bool Skip(X86Context& ctx, uint8_t* base, uint32_t obj, uint32_t at) {
    if (ctx.eax != 0) return false;
    if (g_logged < 64) {
        ++g_logged;
        LOGI("wallcut: object %08X (vtable %08X) has no drawable at %06X, wall type %u; cut skipped",
             obj, X86_MEM32(obj), at, ctx.ebx);
    }
    return true;
}
}  // namespace wallcut
bool WallCutNullEsi(X86Context& ctx, uint8_t* base) { return wallcut::Skip(ctx, base, ctx.esi, 0x34537u); }
bool WallCutNullEbp(X86Context& ctx, uint8_t* base) { return wallcut::Skip(ctx, base, ctx.ebp, 0x34776u); }
