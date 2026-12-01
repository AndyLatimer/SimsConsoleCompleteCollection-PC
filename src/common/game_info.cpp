#include "app/app.h"

#include <toml++/toml.hpp>

#include "common/input_kbm.h"
#include "common/overlay.h"
#include "common/pad_script.h"

namespace glyphs {
extern uint32_t g_enabled;  // src/common/button_glyphs.cpp
void Install();
}  // namespace glyphs

// the console's development options (src/game_pal/hooks.cpp, sub_00043B70). dev_menu: the main
// menu's "Development Menu" (X button); debug_gnome: god mode, every player cheat and the debug
// interactions of the cheat gnome zz_move_a__tron
namespace devopts {
bool g_dev_menu = false, g_debug_gnome = false;
}  // namespace devopts

namespace {

// Spanish (Spain) unless the settings file names a language. The Europe disc carries the official
// Spanish text and its xbe picks it from the console language (XC_LANGUAGE, sdk settings
// `language`); the USA xbe is not known to read it. Load only reaches kGame.load when the file
// parses, so a first run with no file at all is settled in init, which comes after.
bool g_language_named = false;

void LoadSettings(const void* table) {
    g_language_named = static_cast<const toml::table*>(table)->contains("language");
}

void InitSettings() {
    if (!g_language_named) app::Get().language = "spanish";
    glyphs::Install();  // before the renderer is made (gpu/ext.h)
}

// every polled pad: the scripted pad first (pad_script.cpp), then the keyboard and mouse
// (input_kbm.cpp). Both only ever add to what a real controller reported.
void PadHook(int port, input::Pad& pad) {
    padscript::Apply(port, pad);
    kbm::Apply(port, pad);
}

}  // namespace

// what the runtime asks of the game; strings must be set, hooks may stay null
const app::GameInfo app::kGame = {
    .title = L"The Sims 2",               // window and splash
    .short_title = L"The Sims 2",         // message boxes
    .name = L"Sims2",                     // window classes, crash dumps, handover event
    .log = "sims2",                       // log file prefix
    .settings = "settings.toml",          // settings file beside the exe
    .splash = L"splash",                  // optional splash.png or splash.bmp beside the exe
    .missing = L"Put the game in the assets folder: its disc image (.iso), or default.xbe with its DATA and movies folders beside it.",
    .images = {{"default.xbe", "Sims2"}}, // each recompiled xbe and its exe, for title launches
    // game settings kept in the settings file. button_glyphs: 1 PlayStation button icons, 0 the
    // title's Xbox ones (src/common/button_glyphs.cpp); dev_menu and debug_gnome: the console's
    // development options, read once at boot (namespace devopts above)
    .options = {{"button_glyphs", nullptr, &glyphs::g_enabled},
                {"dev_menu", &devopts::g_dev_menu, nullptr},
                {"debug_gnome", &devopts::g_debug_gnome, nullptr}},
    .load = &LoadSettings,                // reads more from the settings file's toml::table
    .save = nullptr,                      // writes more into it
    .init = &InitSettings,                // after the settings load, before the window and boot
    .loaded = nullptr,                    // image in memory, before its entry point runs
    .window = nullptr,                    // the game window is up
#if defined(_WIN32)
    .message = &kbm::Message,             // keyboard and mouse tracking; never takes a message
#else
    .message = nullptr,                   // the SDL host calls no message hook; kbm polls SDL
#endif
    .ui = &overlay::Draw,                 // ImGui drawing each frame: F1 settings, F2 performance
    .pad = &PadHook,                      // scripted pad, then keyboard and mouse as port 0
    .rumble = nullptr,                    // changes a rumble before it is set
    // The game creates a 640x480 back buffer (Direct3D_CreateDevice at 0x270AB0, called from
    // sub_001FB080 at 0x1FB1B8, parameters built in sub_001C33D0) but draws a 640x448 picture
    // centred in it: picture size fields at display+12/+16 stored at 0x1C350A/0x1C3594, centre
    // offsets (0.0, 16.0) = (backbuffer - picture) / 2, the scissor shift in sub_001FD6D0 at
    // 0x1FD931, the 2D screen matrix built from the picture size in sub_001FB3F0 at
    // 0x1FBBC7/0x1FBBCF, and the UI reciprocals 1/640 and 1/448 at 0x316478/0x316474
    // (docs/analysis-video-mode.md). A TV overscanned the 16 dead rows at the top and bottom
    // away; a PC window would show them as black bars, so the host presents rows 16 to 463 only.
    .picture_top = 16,                    // first presented row
    .picture_height = 448,                // presented rows
};
