// Native SDL gamepad polling; mapping follows Bigmission's physical-button convention.
#include "ctrl/native_gamepad.hpp"
#include "ctrl/host_input.hpp"
#include "psprecomp/common.hpp"
#include <SDL3/SDL.h>
#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
namespace sims2::ctrl {
struct NativeGamepad::Impl {
    InputConfig config;
    unsigned deadzone{18};
    bool right_stick_camera{}, settings_chord{}, previous_settings_chord{};
    std::map<SDL_JoystickID, SDL_Gamepad *> pads;
    ~Impl() {
        for (auto &[id, pad] : pads) {
            if (has_led(pad))
                SDL_SetGamepadLED(pad, 0, 0, 0); // hand the light bar back to its idle state
            SDL_CloseGamepad(pad);
        }
        SDL_QuitSubSystem(SDL_INIT_GAMEPAD);
    }
    static bool has_led(SDL_Gamepad *pad) {
        return SDL_GetBooleanProperty(SDL_GetGamepadProperties(pad), SDL_PROP_GAMEPAD_CAP_RGB_LED_BOOLEAN, false);
    }
    // Plumbob green on DualSense / DualShock 4 light bars (and any pad that exposes an RGB LED).
    void apply_lightbar(SDL_Gamepad *pad) const {
        if (!has_led(pad))
            return;
        if (config.pad_lightbar)
            SDL_SetGamepadLED(pad, 0x2E, 0xD1, 0x3C);
        else
            SDL_SetGamepadLED(pad, 0, 0, 0);
    }
    void publish_label_style() const {
        unsigned style = 0; // Xbox-style names unless a PlayStation or Nintendo pad is present
        for (auto &[id, pad] : pads) {
            switch (SDL_GetGamepadType(pad)) {
            case SDL_GAMEPAD_TYPE_PS3:
            case SDL_GAMEPAD_TYPE_PS4:
            case SDL_GAMEPAD_TYPE_PS5:
                style = 1;
                break;
            case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_PRO:
            case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_JOYCON_LEFT:
            case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_JOYCON_RIGHT:
            case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_JOYCON_PAIR:
                if (style != 1)
                    style = 2;
                break;
            default:
                break;
            }
        }
        detected_label_style.store(style, std::memory_order_relaxed);
    }
};
namespace {
// SDL buttons occupy bits 0..14; host sources use the bit of their PadSource index.
std::uint32_t source_bits(SDL_Gamepad *pad, unsigned trigger_threshold) {
    std::uint32_t bits = 0;
    for (unsigned button = 0; button <= SDL_GAMEPAD_BUTTON_DPAD_RIGHT; ++button)
        if (SDL_GetGamepadButton(pad, static_cast<SDL_GamepadButton>(button)))
            bits |= 1u << button;
    const int threshold = int(trigger_threshold * 32767 / 100);
    if (SDL_GetGamepadAxis(pad, SDL_GAMEPAD_AXIS_LEFT_TRIGGER) > threshold)
        bits |= 1u << PadL2;
    if (SDL_GetGamepadAxis(pad, SDL_GAMEPAD_AXIS_RIGHT_TRIGGER) > threshold)
        bits |= 1u << PadR2;
    if (SDL_GetGamepadButton(pad, SDL_GAMEPAD_BUTTON_TOUCHPAD))
        bits |= 1u << PadTouchpad;
    return bits;
}
} // namespace
NativeGamepad::NativeGamepad() : impl_(std::make_unique<Impl>()) {
    // The window is Win32-owned; focus is gated by our caller, not SDL video.
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");
    // DualSense / DualShock 4 over USB or Bluetooth through HIDAPI, so the light bar, rumble and
    // touchpad click are available (SDL switches Bluetooth pads to full reports on first use).
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_PS5, "1");
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_PS4, "1");
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_PS5_PLAYER_LED, "1");
    if (!SDL_InitSubSystem(SDL_INIT_GAMEPAD))
        throw psprecomp::Error(std::string("Controller initialization: ") + SDL_GetError());
}
NativeGamepad::~NativeGamepad() = default;
Controller::Pad NativeGamepad::map(std::uint32_t buttons, std::int16_t x, std::int16_t y, unsigned deadzone) {
    Controller::Pad result;
    constexpr std::pair<SDL_GamepadButton, std::uint32_t> mappings[]{
        {SDL_GAMEPAD_BUTTON_SOUTH, kButtonCross},     {SDL_GAMEPAD_BUTTON_EAST, kButtonCircle},
        {SDL_GAMEPAD_BUTTON_WEST, kButtonSquare},     {SDL_GAMEPAD_BUTTON_NORTH, kButtonTriangle},
        {SDL_GAMEPAD_BUTTON_START, kButtonStart},     {SDL_GAMEPAD_BUTTON_BACK, kButtonSelect},
        {SDL_GAMEPAD_BUTTON_LEFT_SHOULDER, kButtonL}, {SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER, kButtonR},
        {SDL_GAMEPAD_BUTTON_DPAD_UP, kButtonUp},      {SDL_GAMEPAD_BUTTON_DPAD_DOWN, kButtonDown},
        {SDL_GAMEPAD_BUTTON_DPAD_LEFT, kButtonLeft},  {SDL_GAMEPAD_BUTTON_DPAD_RIGHT, kButtonRight}};
    for (auto [source, target] : mappings)
        if (buttons & (1u << source))
            result.buttons |= target;
    const float fx = float(x) / (x < 0 ? 32768.0f : 32767.0f), fy = float(y) / (y < 0 ? 32768.0f : 32767.0f);
    const auto length = std::sqrt(fx * fx + fy * fy);
    const float threshold = std::clamp(deadzone, 5u, 40u) / 100.0f;
    if (length > threshold) {
        const auto gain = std::min(1.0f, (length - threshold) / (1 - threshold)) / length;
        const auto axis = [](float value) {
            return static_cast<std::uint8_t>(std::clamp(std::lround(128.0f + value * 127.5f), 0l, 255l));
        };
        result.lx = axis(fx * gain);
        result.ly = axis(fy * gain);
    }
    return result;
}
void NativeGamepad::set_options(unsigned deadzone, bool camera) {
    impl_->deadzone = std::clamp(deadzone, 5u, 40u);
    impl_->right_stick_camera = camera;
}
void NativeGamepad::set_input_options(const InputConfig &config) {
    const bool lightbar_changed = impl_->config.pad_lightbar != config.pad_lightbar;
    impl_->config = validated_input(config);
    if (lightbar_changed)
        for (auto &[id, pad] : impl_->pads)
            impl_->apply_lightbar(pad);
}
Controller::Pad NativeGamepad::sample(bool focused) {
    // SDL-window shells own their event queue. Polling here used to discard
    // F1, close and input events arriving between shell polls.
    if (!(SDL_WasInit(SDL_INIT_VIDEO) & SDL_INIT_VIDEO)) {
        SDL_Event event;
        while (SDL_PollEvent(&event)) {
        }
    }
    SDL_UpdateGamepads();
    bool changed = false;
    for (auto it = impl_->pads.begin(); it != impl_->pads.end();) {
        if (SDL_GamepadConnected(it->second)) {
            ++it;
            continue;
        }
        std::cerr << "[controller] disconnected\n";
        SDL_CloseGamepad(it->second);
        it = impl_->pads.erase(it);
        changed = true;
    }
    int count = 0;
    auto *ids = SDL_GetGamepads(&count);
    for (int i = 0; i < count; ++i)
        if (!impl_->pads.contains(ids[i])) {
            if (auto *pad = SDL_OpenGamepad(ids[i])) {
                impl_->pads.emplace(ids[i], pad);
                changed = true;
                const char *name = SDL_GetGamepadName(pad);
                std::cerr << "[controller] connected: " << (name ? name : "unknown")
                          << " type=" << SDL_GetGamepadStringForType(SDL_GetGamepadType(pad)) << '\n';
                impl_->apply_lightbar(pad);
                // Short confirmation pulse; the PSP game itself has no vibration.
                if (impl_->config.pad_rumble)
                    SDL_RumbleGamepad(pad, 0x3000, 0x5000, 140);
            }
        }
    SDL_free(ids);
    if (changed)
        impl_->publish_label_style();
    impl_->settings_chord = false;
    for (auto &[id, pad] : impl_->pads)
        impl_->settings_chord |= SDL_GetGamepadButton(pad, SDL_GAMEPAD_BUTTON_LEFT_STICK) &&
                                 SDL_GetGamepadButton(pad, SDL_GAMEPAD_BUTTON_RIGHT_STICK);
    Controller::Pad result;
    if (!focused)
        return result;
    for (auto &[id, pad] : impl_->pads) {
        const std::uint32_t buttons = source_bits(pad, impl_->config.trigger_threshold);
        auto state = map(buttons, SDL_GetGamepadAxis(pad, SDL_GAMEPAD_AXIS_LEFTX),
                         SDL_GetGamepadAxis(pad, SDL_GAMEPAD_AXIS_LEFTY), impl_->deadzone);
        state.buttons = 0;
        // Several physical pads (or Steam Input's virtual pad next to the real one) are merged by
        // OR: PSP input is level-sampled, so a duplicate device cannot produce a second press.
        for (unsigned i = 0; i < impl_->config.gamepad.size(); ++i) {
            const auto primary = impl_->config.gamepad[i], secondary = impl_->config.gamepad_alt[i];
            if ((primary < PadUnbound && (buttons & (1u << primary))) ||
                (secondary < PadUnbound && (buttons & (1u << secondary))))
                state.buttons |= action_buttons[i];
        }
        result.buttons |= state.buttons;
        if (impl_->right_stick_camera) {
            const auto x = SDL_GetGamepadAxis(pad, SDL_GAMEPAD_AXIS_RIGHTX);
            const int threshold = int(impl_->config.camera_threshold * 32767 / 100);
            if (x < -threshold)
                result.buttons |= impl_->config.invert_camera ? kButtonR : kButtonL;
            if (x > threshold)
                result.buttons |= impl_->config.invert_camera ? kButtonL : kButtonR;
        }
        if (std::abs(int(state.lx) - 128) + std::abs(int(state.ly) - 128) >
            std::abs(int(result.lx) - 128) + std::abs(int(result.ly) - 128)) {
            result.lx = state.lx;
            result.ly = state.ly;
        }
    }
    return result;
}
bool NativeGamepad::settings_toggle(bool focused) {
    const bool pressed = impl_->settings_chord && !impl_->previous_settings_chord;
    impl_->previous_settings_chord = impl_->settings_chord;
    return focused && pressed;
}
} // namespace sims2::ctrl
