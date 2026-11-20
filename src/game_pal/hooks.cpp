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
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <utility>

#include "core/log.h"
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

#define TRAVEL_LISTENER_HOOK(fn)                                                                        \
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
TRAVEL_HOUSE_ACCESSOR_HOOK(sub_000452A0, "HD.level")
TRAVEL_HOUSE_ACCESSOR_HOOK(sub_00045300, "HD.+28")

X86_FUNC(__imp__sub_0002E810);
X86_FUNC(sub_0002E810) {
    if (TravelLogOn()) {
        char k[16];
        std::snprintf(k, sizeof k, "lot %u", ctx.eax);
        TravelLogOnce("lot->house", k, X86_MEM32(ctx.esp));
    }
    __imp__sub_0002E810(ctx, base);
}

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
X86_FUNC(__imp__sub_000A1BD0);
X86_FUNC(sub_000A1BD0) {
    const uint32_t mgr = ctx.ecx, lot = X86_MEM32(ctx.esp + 4u);
    __imp__sub_000A1BD0(ctx, base);
    if (lot < 13u || lot > 16u || ctx.eax != 0) return;  // free-play lots with nobody living there (15, 16)
    const uint32_t player = X86_MEM32(0x3BC294u);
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
