#include <atomic>
#include <chrono>
#include <mutex>
#include <cstdlib>
#include <cstring>

#include "app/app.h"
#include "common/input_kbm.h"
#include "common/overlay.h"
#include "core/input.h"
#include "core/log.h"
#include <cstdio>
#include <string>

namespace glyphs {
void Install();             // src/common/button_glyphs.cpp
extern uint32_t g_enabled;  // button_glyphs: 1 PlayStation, 0 Xbox
}

namespace {

// Opt-in self-test (SIMS1_AUTOSTART): a scripted pad on port 0, repeating a 10 s
// cycle from ~2 s after the first poll: Start (wButtons 0x0010) held 0-0.5 s,
// D-pad Up (wButtons 0x0001) held 3-3.5 s, then A (analog[0] = 0xFF, the Xbox
// pressure byte, not a wButtons bit) held 5-5.5 s, all released between. A title
// commonly ignores presses through its intro movies and for a while after them,
// so the cycle repeats: a Start lands whenever the title is responsive and an A
// whenever a menu is. How far it gets through this title's menus has not been
// checked. Only ever ORs bits/bytes in, never clears a real press. Unset: no-op,
// pad untouched.
// Step mode (SIMS1_STEP=<path>): each new token written to that file is a burst
// of timed pulses generated here, on the game's own poll clock: NAME or NAMExN
// (START, A, B, X, Y, BACK, UP, DOWN, LEFT, RIGHT, LSUP, LSDOWN, LSLEFT,
// LSRIGHT, BLACK, WHITE, LT, RT, LTHUMB, RTHUMB; anything else = none), so a
// driver can do press -> screenshot -> decide -> press with an exact press
// count. Takes precedence over the cycle below.
bool StepPad(int port, input::Pad& pad) {
    static const char* path = std::getenv("SIMS1_STEP");
    if (!path || !path[0] || port != 0) return false;
    using namespace std::chrono;
    // the pad hook runs outside input::Poll's lock, from the guest thread that asks for the pad
    // and from the controller-port poller (xdk/xapi.cpp) at once; the token and its two
    // timestamps change together, so every poll holds this lock
    static std::mutex lock;
    std::lock_guard<std::mutex> guard(lock);
    static std::string held;
    static int64_t last_read = 0, held_since = 0;
    const int64_t now = duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
    if (now - last_read >= 50) {
        last_read = now;
        std::string token;
        if (FILE* f = std::fopen(path, "r")) {
            char buf[32] = {};
            if (std::fgets(buf, sizeof buf, f)) token = buf;
            std::fclose(f);
        }
        while (!token.empty() && (token.back() == '\n' || token.back() == '\r' || token.back() == ' ')) token.pop_back();
        if (token != held) {
            held = token;
            held_since = now;
            LOGI("sims1 step: holding '%s' (port 0)", held.c_str());
        }
    }
    if (held.empty() || held == "NONE") return true;
    // Pulse train for the current token: NAMExN = N pulses (default 1), each
    // 130 ms on / 130 ms off for buttons, 160/160 for stick deflections (they
    // are polled against a threshold). After the burst the input rests, however
    // long the driver leaves the token in the file.
    std::string name = held;
    int count = 1;
    if (const size_t x = held.rfind('x'); x != std::string::npos && x + 1 < held.size() &&
        held.find_first_not_of("0123456789", x + 1) == std::string::npos) {
        count = std::atoi(held.c_str() + x + 1);
        name = held.substr(0, x);
        if (count < 1) count = 1;
        if (count > 40) count = 40;
    }
    const bool stick = name.starts_with("LS");
    const int64_t half = stick ? 160 : 130;
    const int64_t phase = (now - held_since) / half;
    if (phase >= 2 * count || (phase & 1)) return true;
    pad.connected = true;
    if (name == "START") pad.buttons = uint16_t(pad.buttons | 0x0010);
    else if (name == "BACK") pad.buttons = uint16_t(pad.buttons | 0x0020);
    else if (name == "UP") pad.buttons = uint16_t(pad.buttons | 0x0001);
    else if (name == "DOWN") pad.buttons = uint16_t(pad.buttons | 0x0002);
    else if (name == "LEFT") pad.buttons = uint16_t(pad.buttons | 0x0004);
    else if (name == "RIGHT") pad.buttons = uint16_t(pad.buttons | 0x0008);
    else if (name == "A") pad.analog[0] = 0xFF;
    else if (name == "B") pad.analog[1] = 0xFF;
    else if (name == "X") pad.analog[2] = 0xFF;
    else if (name == "Y") pad.analog[3] = 0xFF;
    else if (name == "LSUP") pad.ly = 30000;
    else if (name == "LSDOWN") pad.ly = -30000;
    else if (name == "LSLEFT") pad.lx = -30000;
    else if (name == "LSRIGHT") pad.lx = 30000;
    else if (name == "BLACK") pad.analog[4] = 0xFF;
    else if (name == "WHITE") pad.analog[5] = 0xFF;
    else if (name == "LT") pad.analog[6] = 0xFF;
    else if (name == "RT") pad.analog[7] = 0xFF;
    else if (name == "LTHUMB") pad.buttons = uint16_t(pad.buttons | 0x0040);
    else if (name == "RTHUMB") pad.buttons = uint16_t(pad.buttons | 0x0080);
    return true;
}

void AutostartPad(int port, input::Pad& pad) {
    if (StepPad(port, pad)) return;
    static const bool enabled = [] {
        const char* v = std::getenv("SIMS1_AUTOSTART");
        return v && v[0] && std::strcmp(v, "0") != 0;
    }();
    if (!enabled || port != 0) return;
    using namespace std::chrono;
    static std::atomic<int64_t> first_ms{0};
    static std::atomic<bool> start_down{false}, a_down{false}, up_down{false};
    const int64_t now = duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
    int64_t expected = 0;
    if (first_ms.compare_exchange_strong(expected, now)) {
        LOGI("sims1 autostart: enabled, first poll on port 0; scripted Start/A cycle from ~2 s");
        return;
    }
    const int64_t elapsed = now - first_ms.load(std::memory_order_relaxed);
    const int64_t phase = elapsed >= 2000 ? (elapsed - 2000) % 10000 : -1;
    const bool start = phase >= 0 && phase < 500;
    const bool up = phase >= 3000 && phase < 3500;
    const bool a = phase >= 5000 && phase < 5500;
    if (start) {
        pad.connected = true;
        pad.buttons = uint16_t(pad.buttons | 0x0010);  // Xbox Start
        if (!start_down.exchange(true))
            LOGI("sims1 autostart: synthetic Start pressed (port 0, wButtons=0x%04X)", pad.buttons);
    } else if (start_down.exchange(false)) {
        LOGI("sims1 autostart: synthetic Start released (port 0)");
    }
    if (up) {
        pad.connected = true;
        pad.buttons = uint16_t(pad.buttons | 0x0001);  // Xbox D-pad Up
        if (!up_down.exchange(true)) LOGI("sims1 autostart: synthetic DPadUp pressed (port 0, wButtons=0x%04X)", pad.buttons);
    } else if (up_down.exchange(false)) {
        LOGI("sims1 autostart: synthetic DPadUp released (port 0)");
    }
    if (a) {
        pad.connected = true;
        if (pad.analog[0] < 0xFF) pad.analog[0] = 0xFF;  // Xbox A, pressure byte
        if (!a_down.exchange(true)) LOGI("sims1 autostart: synthetic A pressed (port 0, analog[0]=0xFF)");
    } else if (a_down.exchange(false)) {
        LOGI("sims1 autostart: synthetic A released (port 0)");
    }
}

// every polled pad: the scripted self-test first, then the keyboard and mouse (input_kbm.cpp).
// Both only ever add to what a real controller reported.
void PadHook(int port, input::Pad& pad) {
    AutostartPad(port, pad);
    kbm::Apply(port, pad);
}

// The title only has a 4:3 picture: its projection aspect is always 4/3 (0x12A8B0, camera default at
// 0x133264) and its band is 640x432 (docs/picture-rect.md). "auto" would present it at the output's
// shape - stretched at 16:9, and on a 21:9 output widened and cut off - so auto means 4:3 here.
void Init() {
    app::Settings& s = app::Get();
    if (s.aspect_ratio == "auto") s.aspect_ratio = "4:3";
    glyphs::Install();  // before the renderer is made (gpu/ext.h)
}

}  // namespace

namespace sims1 {
extern uint32_t g_language;     // src/game/language.cpp
extern uint32_t g_fast_speed;   // src/game/qol.cpp: fast-forward button multiplier (stock 4)
extern uint32_t g_sleep_speed;  // src/game/qol.cpp: auto fast-forward multiplier (stock 10)
extern uint32_t g_social_gain;  // src/game/qol.cpp: % on positive social relationship deltas (stock 100)
}

// what the runtime asks of the game; strings must be set, hooks may stay null
const app::GameInfo app::kGame = {
    .title = L"The Sims",                    // window and splash
    .short_title = L"The Sims",              // message boxes
    .name = L"Sims1",                        // window classes, crash dumps, handover event
    .log = "sims1",                          // log file prefix
    .settings = "settings.toml",             // settings file beside the exe
    .splash = L"splash",                     // optional splash.png or splash.bmp beside the exe
    .missing = L"Put the game in the assets folder: its disc image (.iso), or default.xbe with its .arc, .ngh and .xwb files beside it.",
    .images = {{"default.xbe", "Sims1"}},    // each recompiled xbe and its exe, for title launches
    // language: 0 English, 1 French, 2 German, 3 Italian, 4 Spanish (src/game/language.cpp)
    // button_glyphs: 1 PlayStation button icons, 0 the title's Xbox ones (src/common/button_glyphs.cpp)
    // fast_speed / sleep_speed: game-speed multipliers for the fast-forward button and the game's
    //   own auto fast-forward (stock 4 and 10, clamped 1..40); social_gain: percent applied to
    //   positive social relationship changes (100 = stock, clamped 100..1000) (src/game/qol.cpp)
    .options = {{"language", nullptr, &sims1::g_language},
                {"button_glyphs", nullptr, &glyphs::g_enabled},
                {"fast_speed", nullptr, &sims1::g_fast_speed},
                {"sleep_speed", nullptr, &sims1::g_sleep_speed},
                {"social_gain", nullptr, &sims1::g_social_gain}},
    .load = nullptr,                         // reads more from the settings file's toml::table
    .save = nullptr,                         // writes more into it
    .init = &Init,                           // after the settings load, before the window and boot: 4:3
    .loaded = nullptr,                       // image in memory, before its entry point runs
    .window = nullptr,                       // the game window is up
#if defined(_WIN32)
    .message = &kbm::Message,                // window messages first; true takes one
#else
    .message = nullptr,                      // the SDL host calls no message hook; kbm polls SDL
#endif
    .ui = &overlay::Draw,                    // ImGui drawing each frame: F1 settings, F2 performance
    .pad = &PadHook,                         // keyboard and mouse as port 0, SIMS1_AUTOSTART self-test
    .rumble = nullptr,                       // changes a rumble before it is set
    // The title draws a 640x432 picture 24 rows down its 640x480 back buffer (docs/picture-rect.md):
    // its renderer stores the picture height as mode height - 48 (sub edx, 30h at 0x12A9C2, stored at
    // 0x12A9CB) and a y offset of 24.0 (0x12A9D4) just before it creates the 640x480 device, every
    // back-buffer transform adds that offset (0x12ABF6) and its scissor is {0,24,640,456}; the F3
    // frame captures light rows 24..455 exactly, in the menus and in a household.
    .picture_top = 24,
    .picture_height = 432,
};
