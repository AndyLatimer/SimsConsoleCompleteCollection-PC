#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <string>
namespace sims2::ctrl {
enum InputAction {
    Cross,
    Circle,
    Square,
    Triangle,
    LeftShoulder,
    RightShoulder,
    Start,
    Select,
    Up,
    Down,
    Left,
    Right,
    AnalogUp,
    AnalogDown,
    AnalogLeft,
    AnalogRight,
    ActionCount
};
inline constexpr std::array<const char *, ActionCount> action_names{
    "Cross / interact", "Circle / cancel",  "Square",      "Triangle",
    "L / camera left",  "R / camera right", "Start",       "Select",
    "D-pad up",         "D-pad down",       "D-pad left",  "D-pad right",
    "Analog up",        "Analog down",      "Analog left", "Analog right"};
enum KeyCode { Unbound = 0, Enter = 256, Backspace, Escape, Tab, ArrowUp, ArrowDown, ArrowLeft, ArrowRight };
inline constexpr std::array<unsigned, ActionCount> classic_keys{
    'X',     'Z',       'A',       'S',        'Q', 'E', Enter, Backspace,
    ArrowUp, ArrowDown, ArrowLeft, ArrowRight, 'I', 'K', 'J',   'L'};
inline constexpr std::array<unsigned, ActionCount> wasd_keys{
    ' ',     Escape,    'F',       'G',        'Q', 'E', Enter, Tab,
    ArrowUp, ArrowDown, ArrowLeft, ArrowRight, 'W', 'S', 'A',   'D'};
inline constexpr std::array<unsigned, 12> default_gamepad{0, 1, 2, 3, 9, 10, 6, 4, 11, 12, 13, 14};
// Controller sources 0..14 are SDL gamepad buttons. 15..17 are host sources sampled separately
// (analog triggers as buttons and the DualSense/DualShock touchpad click); 18 means unbound.
enum PadSource : unsigned { PadL2 = 15, PadR2 = 16, PadTouchpad = 17, PadUnbound = 18, PadSourceCount = 19 };
// Secondary bindings let a modern pad keep the PSP layout on L1/R1 while L2/R2 and the touchpad
// click duplicate them. The classic profile clears them.
inline constexpr std::array<unsigned, 12> modern_gamepad_alt{
    PadUnbound, PadUnbound, PadUnbound, PadUnbound, PadL2, PadR2,
    PadUnbound, PadTouchpad, PadUnbound, PadUnbound, PadUnbound, PadUnbound};
inline constexpr std::array<unsigned, 12> classic_gamepad_alt{
    PadUnbound, PadUnbound, PadUnbound, PadUnbound, PadUnbound, PadUnbound,
    PadUnbound, PadUnbound, PadUnbound, PadUnbound, PadUnbound, PadUnbound};
// Label style 4 follows the connected controller; NativeGamepad publishes what it detected.
inline constexpr unsigned kLabelsAutomatic = 4;
inline std::atomic<unsigned> detected_label_style{0};
struct InputConfig {
    std::array<unsigned, ActionCount> keys = classic_keys;
    std::array<unsigned, 12> gamepad = default_gamepad;
    std::array<unsigned, 12> gamepad_alt = modern_gamepad_alt;
    unsigned camera_threshold = 45, mouse_sensitivity = 100, mouse_pulse_ms = 80, menu_repeat_ms = 0;
    unsigned wheel_up = Up, wheel_down = Down, controller_labels = kLabelsAutomatic;
    unsigned trigger_threshold = 35; // percent of trigger travel that counts as a press
    bool mouse_camera = true, invert_camera = false, input_hints = false;
    bool pad_lightbar = true, pad_rumble = true;
    bool operator==(const InputConfig &) const = default;
};
inline const char *const *controller_names(unsigned style) {
    static const char *xbox[]{"South / A", "East / B",     "West / X",   "North / Y",  "View / Back",
                              "Guide",     "Menu / Start", "L3",         "R3",         "LB",
                              "RB",        "D-pad up",     "D-pad down", "D-pad left", "D-pad right",
                              "LT",        "RT",           "Touchpad",   "Unbound"};
    static const char *ps[]{"Cross", "Circle",          "Square",     "Triangle",   "Share / Select",
                            "PS",    "Options / Start", "L3",         "R3",         "L1",
                            "R1",    "D-pad up",        "D-pad down", "D-pad left", "D-pad right",
                            "L2",    "R2",              "Touchpad",   "Unbound"};
    static const char *nintendo[]{"South / B", "East / A", "West / Y",   "North / X",   "Minus",
                                  "Home",      "Plus",     "Left stick", "Right stick", "L",
                                  "R",         "D-pad up", "D-pad down", "D-pad left",  "D-pad right",
                                  "ZL",        "ZR",       "Capture",    "Unbound"};
    static const char *physical[]{"South",          "East",     "West",       "North",       "Back",
                                  "Guide",          "Start",    "Left stick", "Right stick", "Left shoulder",
                                  "Right shoulder", "D-pad up", "D-pad down", "D-pad left",  "D-pad right",
                                  "Left trigger",   "Right trigger", "Touchpad", "Unbound"};
    if (style == kLabelsAutomatic)
        style = detected_label_style.load(std::memory_order_relaxed);
    return style == 1 ? ps : style == 2 ? nintendo : style == 3 ? physical : xbox;
}
inline bool valid_key(unsigned code) {
    return code == 0 || code == ' ' || (code >= 'A' && code <= 'Z') || (code >= '0' && code <= '9') ||
           (code >= Enter && code <= ArrowRight);
}
inline std::string key_name(unsigned code) {
    if (code == 0)
        return "Unbound";
    if (code == ' ')
        return "Space";
    if (code < 128)
        return std::string(1, char(code));
    const char *names[]{"Enter", "Backspace", "Escape", "Tab", "Up", "Down", "Left", "Right"};
    return code >= Enter && code <= ArrowRight ? names[code - Enter] : "Invalid";
}
inline InputConfig validated_input(InputConfig c) {
    for (unsigned i = 0; i < c.keys.size(); ++i)
        if (!valid_key(c.keys[i]))
            c.keys[i] = classic_keys[i];
    for (unsigned i = 0; i < c.gamepad.size(); ++i)
        if (c.gamepad[i] >= PadSourceCount)
            c.gamepad[i] = default_gamepad[i];
    for (auto &source : c.gamepad_alt)
        if (source >= PadSourceCount)
            source = PadUnbound;
    c.trigger_threshold = std::clamp(c.trigger_threshold, 5u, 95u);
    c.camera_threshold = std::clamp(c.camera_threshold, 5u, 95u);
    c.mouse_sensitivity = std::clamp(c.mouse_sensitivity, 10u, 300u);
    c.mouse_pulse_ms = std::clamp(c.mouse_pulse_ms, 20u, 250u);
    if (c.menu_repeat_ms)
        c.menu_repeat_ms = std::clamp(c.menu_repeat_ms, 80u, 500u);
    c.controller_labels = std::min(c.controller_labels, kLabelsAutomatic);
    if (c.wheel_up >= 12)
        c.wheel_up = Up;
    if (c.wheel_down >= 12)
        c.wheel_down = Down;
    return c;
}
} // namespace sims2::ctrl
