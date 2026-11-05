// Controller tuning (pad.h). The game reads an Xbox pad and applies its own dead zone of about a
// quarter of full deflection (docs/status.md); this sits before that, on the stick SDL reports.
#include "common/pad.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <mutex>

#include "core/input.h"

namespace pad {

uint32_t g_deadzone = 0;
uint32_t g_move = 100;
uint32_t g_camera = 100;
bool g_rumble = true;
uint32_t g_rumble_strength = 100;

namespace {

std::mutex g_last_lock;
Snapshot g_last[4];

// A radial dead zone and a gain on one stick. Inside the dead zone the stick is centred; past it the
// travel left is stretched back over the full range, so the dead zone never costs top speed; the
// gain then scales the magnitude, clamped to the stick's own circle. The direction never changes.
void Stick(int16_t& x, int16_t& y, float dead, float gain) {
    if (dead <= 0.0f && gain == 1.0f) return;
    const float fx = std::max(float(x), -32767.0f) / 32767.0f, fy = std::max(float(y), -32767.0f) / 32767.0f;
    const float mag = std::sqrt(fx * fx + fy * fy);
    if (mag <= dead || mag <= 0.0f) {
        x = y = 0;
        return;
    }
    float out = (std::min(mag, 1.0f) - dead) / (1.0f - dead) * gain;
    out = std::min(out, 1.0f);
    const float k = out / mag;
    x = int16_t(std::lround(std::clamp(fx * k, -1.0f, 1.0f) * 32767.0f));
    y = int16_t(std::lround(std::clamp(fy * k, -1.0f, 1.0f) * 32767.0f));
}

}  // namespace

void Remember(int port, const input::Pad& p);

void Apply(int port, input::Pad& p) {
    if (!p.connected) {
        Remember(port, p);
        return;
    }
    const float dead = float(std::min(g_deadzone, 40u)) / 100.0f;
    Stick(p.lx, p.ly, dead, float(std::clamp(g_move, 50u, 150u)) / 100.0f);
    Stick(p.rx, p.ry, dead, float(std::clamp(g_camera, 50u, 200u)) / 100.0f);
    Remember(port, p);
}

void Remember(int port, const input::Pad& p) {
    if (port < 0 || port >= 4) return;
    std::lock_guard lock(g_last_lock);
    Snapshot& s = g_last[port];
    s.connected = p.connected;
    s.buttons = p.buttons;
    std::memcpy(s.analog, p.analog, sizeof s.analog);
    s.lx = p.lx;
    s.ly = p.ly;
    s.rx = p.rx;
    s.ry = p.ry;
}

Snapshot Last(int port) {
    if (port < 0 || port >= 4) return {};
    std::lock_guard lock(g_last_lock);
    return g_last[port];
}

void Rumble(int, uint16_t& left, uint16_t& right) {
    if (!g_rumble) {
        left = right = 0;
        return;
    }
    const uint32_t s = std::clamp(g_rumble_strength, 10u, 100u);
    left = uint16_t(uint32_t(left) * s / 100u);
    right = uint16_t(uint32_t(right) * s / 100u);
}

// the Urbz orange of the game's own menus
void Init() { input::SetLight(0xFF, 0x7A, 0x1A); }

}  // namespace pad
