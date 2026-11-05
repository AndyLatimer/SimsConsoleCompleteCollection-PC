#pragma once

#include <cstdint>

namespace input {
struct Pad;
}

// Controller tuning between SDL's report and the game: a radial dead zone, stick sensitivity, rumble
// on/off and strength, and the light bar colour of PlayStation pads. Every default is the identity,
// so an untouched settings file plays exactly as the console did.
namespace pad {

// kept in settings.toml through app::kGame.options and edited live from the F1 panel
extern uint32_t g_deadzone;         // % of full deflection, 0 to 40; 0 leaves the sticks as SDL reads them
extern uint32_t g_move;             // % left stick sensitivity, 50 to 150
extern uint32_t g_camera;           // % right stick (camera) sensitivity, 50 to 200
extern bool g_rumble;               // vibration at all
extern uint32_t g_rumble_strength;  // % of what the game asks for, 10 to 100

// a polled controller, before the keyboard is added in (app::GameInfo::pad)
void Apply(int port, input::Pad& p);
// a rumble the game sets (app::GameInfo::rumble)
void Rumble(int port, uint16_t& left, uint16_t& right);
// the window is up and SDL is running: the light bar colour
void Init();

// what the game was last handed from a controller on that port, after the tuning and before the
// keyboard: the F1 panel's live controller test
struct Snapshot {
    bool connected = false;
    uint16_t buttons = 0;
    uint8_t analog[8] = {};
    int16_t lx = 0, ly = 0, rx = 0, ry = 0;
};
Snapshot Last(int port);

}  // namespace pad
