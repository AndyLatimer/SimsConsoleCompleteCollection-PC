#pragma once
#include "display/settings_overlay.hpp"
#include "display/frame_history.hpp"
#include "display/performance_presets.hpp"
#include "kernel/guest_clock.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <imgui.h>
#include <string>
#include "display/settings_i18n.hpp"
namespace sims2::display {
using settings_ui::tr;
using settings_ui::trc;
namespace settings_ui {
inline ImGuiStyle initialize_style() {
    ImGui::StyleColorsDark();
    auto &style = ImGui::GetStyle();
    style.WindowRounding = 9;
    style.FrameRounding = 5;
    style.WindowPadding = {18, 16};
    style.ItemSpacing = {10, 8};
    style.FramePadding = {10, 6};
    style.Colors[ImGuiCol_WindowBg] = {.06f, .07f, .09f, .98f};
    style.Colors[ImGuiCol_Header] = {.29f, .56f, .78f, .4f};
    return style;
}
constexpr std::array<unsigned, 2> resolutions[]{{960, 544},   {1280, 800},  {1280, 720},  {1600, 900},
                                                {1680, 1050}, {1920, 1200}, {2560, 1600}, {3840, 1080},
                                                {3840, 1600}, {1920, 1080}, {2560, 1080}, {2560, 1440},
                                                {3440, 1440}, {3840, 2160}, {5120, 1440}};
inline void row(const char *label) {
    ImGui::TableNextRow();
    ImGui::TableSetColumnIndex(0);
    ImGui::AlignTextToFramePadding();
    ImGui::TextUnformatted(label);
    ImGui::TableSetColumnIndex(1);
    ImGui::SetNextItemWidth(-1);
}
inline unsigned render_dimension(float value) { return unsigned(std::max(1l, std::lround(value))); }
// Segoe UI (Windows) renders the Spanish F1 text more clearly than the built-in bitmap font;
// both cover Latin-1, so accents and the n-tilde display either way.
inline void load_menu_font(float pixels) {
    auto &io = ImGui::GetIO();
#if defined(_WIN32)
    if (const char *windows = std::getenv("WINDIR")) {
        const std::string path = std::string(windows) + "/Fonts/segoeui.ttf";
        if (std::FILE *file = std::fopen(path.c_str(), "rb")) {
            std::fclose(file);
            ImFontConfig config;
            config.OversampleH = 2;
            if (io.Fonts->AddFontFromFileTTF(path.c_str(), pixels + 1, &config))
                return;
        }
    }
#endif
    ImFontConfig font;
    font.SizePixels = pixels;
    io.Fonts->AddFontDefault(&font);
}
inline void note(const char *text) {
    ImGui::PushTextWrapPos();
    ImGui::TextDisabled("%s", text);
    ImGui::PopTextWrapPos();
}
} // namespace settings_ui
struct SettingsMenu : FrameHistory {
    // F1 follows the language the game was started with (Spanish for the European default).
    static void select_language([[maybe_unused]] const HostSettings &current) {
#if defined(SIMS2_EUROPE)
        settings_ui::spanish = current.system_language == 3;
#endif
    }
    unsigned width{}, height{};
    float scale{1};
    HostSettings draft;
    int capture_action = -1;
    bool opened{}, focus{}, hdr_active{}, hdr_supported{true};
    std::string status, output_status, backend = "Direct3D 11";
    void performance_panel(const HostSettings &current, unsigned output_width, unsigned output_height) const {
        select_language(current);
        if (!current.show_performance)
            return;
        ImGui::SetNextWindowPos({ImGui::GetIO().DisplaySize.x - 12, 12}, ImGuiCond_Always, {1, 0});
        ImGui::SetNextWindowBgAlpha(.65f);
        if (ImGui::Begin(tr("Performance (F2)"), nullptr,
                         ImGuiWindowFlags_AlwaysAutoResize | ImGuiWindowFlags_NoInputs |
                             ImGuiWindowFlags_NoSavedSettings)) {
            const auto timing = summary();
            const auto average = timing.average, lo = timing.minimum, hi = timing.maximum;
            ImGui::Text(tr("%s | Present %.1f FPS | %.2f ms"), opened ? tr("Paused") : tr("Running"),
                        average > 0 ? 1000 / average : 0, average);
            ImGui::Text(tr("%s | output %u x %u"), backend.c_str(), output_width, output_height);
            auto factor = effective_render_scale(current, output_height);
            ImGui::Text(tr("Render %u x %u | aspect %s"), settings_ui::render_dimension(480 * factor),
                        settings_ui::render_dimension(272 * factor), aspect_name(current.aspect).data());
            ImGui::Text(tr("VSync %s | cap %u | %s"), current.vsync ? tr("On") : tr("Off"), current.fps_cap,
                        hdr_active ? "HDR" : "SDR");
            ImGui::Text(tr("Engine %.2f Hz%s"), kernel::guest_display_frequency(),
                        kernel::guest_display_hz ? tr(" (experimental)") : "");
            ImGui::Text("%.2f - %.2f ms", lo, hi);
            ImGui::PlotLines("##times", times.data(), int(count),
                             count == times.size() ? int(sample % times.size()) : 0, nullptr, 0,
                             std::max(40.f, hi * 1.2f), {280, 60});
        }
        ImGui::End();
    }
    void input_panel(const HostSettings &current) const {
        select_language(current);
        if (!current.input.input_hints || opened)
            return;
        ImGui::SetNextWindowPos({12, ImGui::GetIO().DisplaySize.y - 12}, ImGuiCond_Always, {0, 1});
        ImGui::SetNextWindowBgAlpha(.65f);
        if (ImGui::Begin(tr("Input hints"), nullptr,
                         ImGuiWindowFlags_AlwaysAutoResize | ImGuiWindowFlags_NoInputs |
                             ImGuiWindowFlags_NoSavedSettings)) {
            ImGui::Text(tr("Keyboard: %s interact | %s cancel"),
                        ctrl::key_name(current.input.keys[ctrl::Cross]).c_str(),
                        ctrl::key_name(current.input.keys[ctrl::Circle]).c_str());
            ImGui::Text(tr("Move %s%s%s%s | camera %s/%s or RMB drag"),
                        ctrl::key_name(current.input.keys[ctrl::AnalogUp]).c_str(),
                        ctrl::key_name(current.input.keys[ctrl::AnalogLeft]).c_str(),
                        ctrl::key_name(current.input.keys[ctrl::AnalogDown]).c_str(),
                        ctrl::key_name(current.input.keys[ctrl::AnalogRight]).c_str(),
                        ctrl::key_name(current.input.keys[ctrl::LeftShoulder]).c_str(),
                        ctrl::key_name(current.input.keys[ctrl::RightShoulder]).c_str());
            auto physical = ctrl::controller_names(current.input.controller_labels);
            ImGui::Text(tr("Controller: %s interact | %s cancel"), trc(physical[current.input.gamepad[ctrl::Cross]]),
                        trc(physical[current.input.gamepad[ctrl::Circle]]));
            ImGui::TextUnformatted(
                tr("PSP prompts: Cross = interact; Circle = cancel. F1 settings / F2 performance."));
        }
        ImGui::End();
    }
    SettingsAction menu(const HostSettings &current) {
        using namespace settings_ui;
        select_language(current);
        SettingsAction result;
        if (!opened)
            return result;
        ImGui::SetNextWindowSize(
            {std::min(840.0f * scale, float(width) - 32), std::min(740.0f * scale, float(height) - 32)},
            ImGuiCond_Appearing);
        ImGui::SetNextWindowPos({float(width) * .5f, float(height) * .5f}, ImGuiCond_Appearing, {.5f, .5f});
        if (focus) {
            ImGui::SetNextWindowFocus();
            focus = false;
        }
        if (ImGui::Begin(tr("The Sims 2 PSP - Settings (F1)"), &opened, ImGuiWindowFlags_NoCollapse)) {
            note(tr("The game is paused while this menu is open."));
            ImGui::BeginChild("options", {0, -70.0f * scale});
            if (ImGui::BeginTabBar("tabs")) {
                if (ImGui::BeginTabItem(tr("Display"))) {
                    if (ImGui::BeginTable("display", 2, ImGuiTableFlags_SizingFixedFit)) {
                        ImGui::TableSetupColumn("label", ImGuiTableColumnFlags_WidthFixed, 210 * scale);
                        ImGui::TableSetupColumn("control", ImGuiTableColumnFlags_WidthStretch);
#if defined(_WIN32)
                        row(tr("Graphics backend"));
                        int graphics=int(draft.graphics_backend);
                        if(ImGui::Combo("##graphics_backend",&graphics,tr("Installation default\0Direct3D 11\0Vulkan (experimental)\0")))
                            draft.graphics_backend=GraphicsBackend(graphics);
                        note(tr("Save and restart to switch renderers. The selected runtime must be installed."));
                        ImGui::TextDisabled(tr("Active: %s"),backend.c_str());
#endif
                        row(tr("Window mode"));
                        int mode = int(draft.mode);
                        if (ImGui::Combo("##mode", &mode,
                                         tr("Windowed\0Borderless fullscreen\0Fullscreen (exclusive)\0")))
                            draft.mode = WindowMode(mode);
                        row(tr("Output resolution"));
                        char label[64];
                        std::snprintf(label, sizeof(label), draft.width ? "%u x %u" : tr("Desktop (automatic)"),
                                      draft.width, draft.height);
                        if (ImGui::BeginCombo("##resolution", label)) {
                            if (ImGui::Selectable(tr("Desktop (automatic)"), !draft.width)) {
                                draft.width = draft.height = 0;
                            }
                            for (const auto &size : resolutions) {
                                std::snprintf(label, sizeof(label), "%u x %u", size[0], size[1]);
                                if (ImGui::Selectable(label,
                                                      draft.width == size[0] && draft.height == size[1])) {
                                    draft.width = size[0];
                                    draft.height = size[1];
                                }
                            }
                            ImGui::EndCombo();
                        }
                        row(tr("Custom width"));
                        int custom_width = int(draft.width);
                        if (ImGui::InputInt("##width", &custom_width, 0, 0))
                            draft.width = unsigned(std::max(custom_width, 0));
                        row(tr("Custom height"));
                        int custom_height = int(draft.height);
                        if (ImGui::InputInt("##height", &custom_height, 0, 0))
                            draft.height = unsigned(std::max(custom_height, 0));
                        note(tr("0 uses the desktop size. Borderless fills the monitor; exclusive requests a "
                             "display mode."));
                        row(tr("Aspect ratio"));
                        int aspect = int(draft.aspect);
                        if (ImGui::Combo("##aspect", &aspect,
                                         tr("PSP (480:272)\0"
                                         "16:9 widescreen\0Auto (window shape)\0"
                                         "21:9 ultrawide\0"
                                         "4:3\0"
                                         "16:10\0"
                                         "32:9 super ultrawide\0")))
                            draft.aspect = AspectMode(aspect);
                        row(tr("Match camera aspect"));
                        ImGui::Checkbox("##camera", &draft.match_camera_aspect);
                        note(tr("Fits 3D framing to the selected aspect and keeps the HUD centered. Camera "
                             "changes appear after resuming."));

                        row(tr("Vertical sync"));
                        ImGui::Checkbox("##vsync", &draft.vsync);
                        row(tr("Frame rate cap"));
                        char fps_text[48];
                        std::snprintf(fps_text, sizeof(fps_text), draft.fps_cap ? tr("%u fps") : tr("Unlimited"),
                                      draft.fps_cap);
                        if (ImGui::BeginCombo("##fps_cap", fps_text)) {
                            for (unsigned cap : {0u, 30u, 60u, 72u, 120u, 144u, 165u, 240u}) {
                                std::snprintf(fps_text, sizeof(fps_text), cap ? tr("%u fps") : tr("Unlimited"), cap);
                                if (ImGui::Selectable(fps_text, draft.fps_cap == cap))
                                    draft.fps_cap = cap;
                            }
                            ImGui::EndCombo();
                        }
                        note(tr("Limits presentation. Select an engine rate below to render additional game frames."));
#if defined(SIMS2_EUROPE)
                        row(tr("Game language"));
                        const unsigned languages[]{1, 2, 4, 3, 5};
                        int language = 0;
                        for (int i = 0; i < 5; ++i) if (draft.system_language == languages[i]) language = i;
                        if (ImGui::Combo("##game_language", &language, tr("English\0French\0German\0Spanish\0Italian\0")))
                            draft.system_language = languages[language];
                        note(tr("Save and restart to change the game's language."));
#endif
                        row(tr("Engine frame rate"));
                        int engine = draft.engine_fps == 240u ? 2 : draft.engine_fps == 120u ? 1 : 0;
                        if (ImGui::Combo("##engine_fps", &engine,
                                         tr("Native (~60)\0" "120 (experimental)\0" "240 (experimental)\0")))
                            draft.engine_fps = engine == 2 ? 240u : engine == 1 ? 120u : 0u;
                        note(tr("Save and restart to apply. High rates need more GPU/CPU power. "
                             "Experimental: use Native if gameplay or audio behaves incorrectly. "
                             "VSync and the presentation cap can limit visible FPS."));
                        if(draft.engine_fps!=kernel::guest_display_hz)
                            note(tr("Engine rate change pending: Save, close the game, then launch again."));
                        ImGui::BeginDisabled(!hdr_supported);
                        row("HDR");
                        int hdr = int(draft.hdr);
                        if (ImGui::Combo("##hdr", &hdr, tr("Off\0Auto\0On\0")))
                            draft.hdr = HdrMode(hdr);
                        ImGui::EndDisabled();
                        note(output_status.c_str());
                        ImGui::BeginDisabled(!hdr_active);
                        row(tr("Paper white"));
                        int white = int(draft.paper_white);
                        if (ImGui::SliderInt("##white", &white, 80, 480, tr("%d nits")))
                            draft.paper_white = unsigned(white);
                        row(tr("Peak brightness"));
                        int peak = int(draft.peak_nits);
                        if (ImGui::SliderInt("##peak", &peak, 0, 10000, peak ? tr("%d nits") : tr("Display maximum")))
                            draft.peak_nits = peak < 80 ? 0 : unsigned(peak);
                        ImGui::EndDisabled();
                        note(tr("HDR maps the original SDR artwork into HDR output. HDR availability depends on "
                             "the active backend and monitor."));
                        ImGui::EndTable();
                    }
                    ImGui::Separator();
                    ImGui::Text(tr("Active: %s | %u x %u output"), backend.c_str(), width, height);
                    ImGui::EndTabItem();
                }
                if (ImGui::BeginTabItem(tr("Quality"))) {
                    if (ImGui::Button(tr("Handheld / low load"))) {
                        draft = handheld_preset(draft);
                        status = tr("Low-load preset selected. Save to keep it; restart if the engine rate changed.");
                    }
                    note(tr("720p output, 2x internal rendering, Native engine rate, 60 FPS presentation cap, SDR. Save then restart if changing engine rate."));
                    if (ImGui::BeginTable("quality", 2, ImGuiTableFlags_SizingFixedFit)) {
                        ImGui::TableSetupColumn("label", ImGuiTableColumnFlags_WidthFixed, 210 * scale);
                        ImGui::TableSetupColumn("control", ImGuiTableColumnFlags_WidthStretch);
                        bool percentage = draft.render_percent != 0;
                        row(tr("Output-relative scale"));
                        if (ImGui::Checkbox("##relative", &percentage))
                            draft.render_percent = percentage ? 100 : 0;
                        ImGui::BeginDisabled(percentage);
                        row(tr("Internal resolution"));
                        const char *scales[]{tr("1x - 480 x 272 (native)"), "2x - 960 x 544",
                                             "3x - 1440 x 816",         "4x - 1920 x 1088",
                                             "5x - 2400 x 1360",        "6x - 2880 x 1632",
                                             "7x - 3360 x 1904",        "8x - 3840 x 2176"};
                        int render_scale = int(draft.render_scale) - 1;
                        if (ImGui::Combo("##render_scale", &render_scale, scales, 8))
                            draft.render_scale = unsigned(render_scale + 1);
                        note(tr("Higher values render geometry in greater detail and use more GPU resources."));
                        ImGui::EndDisabled();
                        ImGui::BeginDisabled(!percentage);
                        row(tr("Render scale"));
                        int percent = int(draft.render_percent ? draft.render_percent : 100);
                        if (ImGui::SliderInt("##percent", &percent, 50, 200, "%d %%"))
                            draft.render_percent = unsigned(percent);
                        ImGui::EndDisabled();
                        const auto output_height =
                            draft.mode == WindowMode::Windowed && draft.height ? draft.height : height;
                        const auto factor = effective_render_scale(draft, output_height);
                        ImGui::Text(tr("Render target: %u x %u (%.2fx PSP)"), render_dimension(480 * factor),
                                    render_dimension(272 * factor), factor);
                        row(tr("Anisotropic filtering"));
                        const unsigned anisotropy[]{0, 2, 4, 8, 16};
                        int aniso = 0;
                        for (int i = 0; i < 5; ++i)
                            if (draft.anisotropy == anisotropy[i])
                                aniso = i;
                        if (ImGui::Combo("##aniso", &aniso,
                                         tr("As the game asks\0"
                                         "2x\0"
                                         "4x\0"
                                         "8x\0"
                                         "16x\0")))
                            draft.anisotropy = anisotropy[aniso];
                        note(tr("Applies to filtered 3D textures; preserves the game's unfiltered UI artwork."));
                        row(tr("Texture mipmaps"));
                        ImGui::Checkbox("##mipmaps", &draft.mipmaps);
                        note(tr("Smooths distant floors and walls instead of letting them shimmer."));
                        row(tr("Antialiasing (MSAA)"));
                        const unsigned msaa[]{0, 2, 4, 8};
                        int samples = 0;
                        for (int i = 0; i < 4; ++i)
                            if (draft.msaa == msaa[i])
                                samples = i;
                        if (ImGui::Combo("##msaa", &samples, tr("Off\0" "2x\0" "4x\0" "8x\0")))
                            draft.msaa = msaa[samples];
                        note(tr("Smooths the edges of 3D models and walls. Direct3D 11 only."));
                        row(tr("Output filtering"));
                        int filtering = int(draft.filter);
                        if (ImGui::Combo("##filter", &filtering, tr("Nearest\0Bilinear\0")))
                            draft.filter = OutputFilter(filtering);
                        ImGui::EndTable();
                    }
                    ImGui::EndTabItem();
                }
                if (ImGui::BeginTabItem(tr("Performance"))) {
                    const auto timing = summary();
                    const auto average = timing.average, lo = timing.minimum, hi = timing.maximum;
                    ImGui::Text(tr("Presented: %.1f FPS | average %.2f ms"), average > 0 ? 1000 / average : 0,
                                average);
                    ImGui::Text(tr("Frame times: %.2f - %.2f ms"), lo, hi);
                    ImGui::Text(tr("Output: %u x %u | render: %u x %u"), width, height,
                                render_dimension(480 * effective_render_scale(current, height)),
                                render_dimension(272 * effective_render_scale(current, height)));
                    ImGui::Text(tr("VSync: %s | Cap: %u (0 = unlimited)"), current.vsync ? tr("On") : tr("Off"),
                                current.fps_cap);
                    note(output_status.c_str());
                    ImGui::Checkbox(tr("Show performance overlay (F2)"), &draft.show_performance);
                    ImGui::PlotLines("##f1times", times.data(), int(count),
                                     count == times.size() ? int(sample % times.size()) : 0, nullptr, 0,
                                     std::max(40.0f, hi * 1.2f), {0, 100 * scale});
                    note(tr("The game pauses while this menu is open. These are the most recent presented-frame "
                         "measurements, including stalls. This is presentation cadence, not engine FPS."));
                    ImGui::EndTabItem();
                }
                if (ImGui::BeginTabItem(tr("Audio"))) {
                    int volume = int(draft.volume);
                    if (ImGui::SliderInt(tr("Master volume"), &volume, 0, 100, "%d%%"))
                        draft.volume = unsigned(volume);
                    ImGui::Checkbox(tr("Mute"), &draft.muted);
                    ImGui::EndTabItem();
                }
                if (ImGui::BeginTabItem(tr("Controls"))) {
                    int deadzone = int(draft.stick_deadzone);
                    if (ImGui::SliderInt(tr("Stick deadzone"), &deadzone, 5, 40, "%d%%"))
                        draft.stick_deadzone = unsigned(deadzone);
                    ImGui::Checkbox(tr("Right stick camera (left/right)"), &draft.right_stick_camera);
                    note(tr("Maps right-stick horizontal movement to the PSP L/R camera buttons."));
                    int threshold = int(draft.input.camera_threshold);
                    if (ImGui::SliderInt(tr("Right stick activation"), &threshold, 5, 95, "%d %%"))
                        draft.input.camera_threshold = unsigned(threshold);
                    ImGui::Checkbox(tr("Invert camera left/right"), &draft.input.invert_camera);
                    ImGui::Checkbox(tr("Mouse camera (hold right button)"), &draft.input.mouse_camera);
                    int sensitivity = int(draft.input.mouse_sensitivity),
                        pulse = int(draft.input.mouse_pulse_ms);
                    if (ImGui::SliderInt(tr("Mouse sensitivity"), &sensitivity, 10, 300, "%d %%"))
                        draft.input.mouse_sensitivity = unsigned(sensitivity);
                    if (ImGui::SliderInt(tr("Camera pulse length"), &pulse, 20, 250, tr("%d ms")))
                        draft.input.mouse_pulse_ms = unsigned(pulse);
                    note(tr("PSP camera rotation uses L/R buttons. Mouse drag and right stick emulate those "
                         "buttons; this is not an analog zoom patch."));
                    bool repeat = draft.input.menu_repeat_ms != 0;
                    if (ImGui::Checkbox(tr("Limit held D-pad repeat"), &repeat))
                        draft.input.menu_repeat_ms = repeat ? 160 : 0;
                    if (repeat) {
                        int ms = int(draft.input.menu_repeat_ms);
                        if (ImGui::SliderInt(tr("Repeat interval"), &ms, 80, 500, tr("%d ms")))
                            draft.input.menu_repeat_ms = unsigned(ms);
                    }
                    note(tr("Repeat filtering affects every D-pad action; analog movement is unchanged. Off "
                         "preserves native holds."));
                    ImGui::Checkbox(tr("Show input hints"), &draft.input.input_hints);
                    if (ImGui::Button(tr("Classic keyboard"))) {
                        draft.input.keys = ctrl::classic_keys;
                        capture_action = -1;
                    }
                    ImGui::SameLine();
                    if (ImGui::Button(tr("WASD keyboard"))) {
                        draft.input.keys = ctrl::wasd_keys;
                        capture_action = -1;
                    }
                    if (ImGui::BeginTable("keybindings", 2, ImGuiTableFlags_SizingStretchProp)) {
                        for (unsigned i = 0; i < ctrl::ActionCount; ++i) {
                            ImGui::PushID(int(i));
                            ImGui::TableNextRow();
                            ImGui::TableNextColumn();
                            ImGui::TextUnformatted(trc(ctrl::action_names[i]));
                            ImGui::TableNextColumn();
                            const auto label = capture_action == int(i) ? std::string(tr("Press a key..."))
                                                                        : ctrl::key_name(draft.input.keys[i]);
                            if (ImGui::Button(label.c_str(), {-1, 0}))
                                capture_action = int(i);
                            ImGui::PopID();
                        }
                        ImGui::EndTable();
                    }
                    if (capture_action >= 0) {
                        note(tr("Press a letter, number, Space, Enter, Backspace, Tab or arrow key. Delete "
                             "unbinds; Escape cancels. F1/F2 stay reserved."));
                        if (ImGui::IsKeyPressed(ImGuiKey_Escape))
                            capture_action = -1;
                        else if (ImGui::IsKeyPressed(ImGuiKey_Delete)) {
                            draft.input.keys[unsigned(capture_action)] = 0;
                            capture_action = -1;
                        } else {
                            unsigned code = 0;
                            for (int k = int(ImGuiKey_A); k <= int(ImGuiKey_Z); ++k)
                                if (ImGui::IsKeyPressed(ImGuiKey(k)))
                                    code = unsigned('A' + k - int(ImGuiKey_A));
                            for (int k = int(ImGuiKey_0); k <= int(ImGuiKey_9); ++k)
                                if (ImGui::IsKeyPressed(ImGuiKey(k)))
                                    code = unsigned('0' + k - int(ImGuiKey_0));
                            const std::pair<ImGuiKey, unsigned> special[]{
                                {ImGuiKey_Space, ' '},
                                {ImGuiKey_Enter, ctrl::Enter},
                                {ImGuiKey_Backspace, ctrl::Backspace},
                                {ImGuiKey_Tab, ctrl::Tab},
                                {ImGuiKey_UpArrow, ctrl::ArrowUp},
                                {ImGuiKey_DownArrow, ctrl::ArrowDown},
                                {ImGuiKey_LeftArrow, ctrl::ArrowLeft},
                                {ImGuiKey_RightArrow, ctrl::ArrowRight}};
                            for (auto [key, value] : special)
                                if (ImGui::IsKeyPressed(key))
                                    code = value;
                            if (code) {
                                draft.input.keys[unsigned(capture_action)] = code;
                                capture_action = -1;
                            }
                        }
                    }
                    ImGui::SeparatorText(tr("Controller button bindings"));
                    int labels = int(draft.input.controller_labels);
                    if (ImGui::Combo(tr("Controller labels"), &labels,
                                     tr("Xbox / Steam Deck\0PlayStation\0Nintendo\0Physical positions\0"
                                     "Automatic (connected controller)\0")))
                        draft.input.controller_labels = unsigned(labels);
                    const auto *raw_pad_names = ctrl::controller_names(draft.input.controller_labels);
                    std::array<const char *, ctrl::PadSourceCount> pad_names{};
                    for (unsigned n = 0; n < pad_names.size(); ++n)
                        pad_names[n] = trc(raw_pad_names[n]);
                    if (ImGui::Button(tr("Modern controller"))) {
                        draft.input.gamepad = ctrl::default_gamepad;
                        draft.input.gamepad_alt = ctrl::modern_gamepad_alt;
                        draft.right_stick_camera = true;
                    }
                    ImGui::SameLine();
                    if (ImGui::Button(tr("Classic PSP"))) {
                        draft.input.gamepad = ctrl::default_gamepad;
                        draft.input.gamepad_alt = ctrl::classic_gamepad_alt;
                        draft.right_stick_camera = false;
                    }
                    note(tr("Modern: right stick turns the camera; L2/R2 repeat L1/R1 and the touchpad "
                         "click is Select. Classic PSP: only the original buttons."));
                    if (ImGui::BeginTable("padbindings", 3, ImGuiTableFlags_SizingStretchProp)) {
                        ImGui::TableSetupColumn(tr("Action"));
                        ImGui::TableSetupColumn(tr("Button"));
                        ImGui::TableSetupColumn(tr("Also"));
                        ImGui::TableHeadersRow();
                        for (unsigned i = 0; i < 12; ++i) {
                            ImGui::PushID(100 + int(i));
                            ImGui::TableNextRow();
                            ImGui::TableNextColumn();
                            ImGui::TextUnformatted(trc(ctrl::action_names[i]));
                            ImGui::TableNextColumn();
                            ImGui::SetNextItemWidth(-1);
                            int button = int(draft.input.gamepad[i]);
                            if (ImGui::Combo("##primary", &button, pad_names.data(), ctrl::PadSourceCount))
                                draft.input.gamepad[i] = unsigned(button);
                            ImGui::TableNextColumn();
                            ImGui::SetNextItemWidth(-1);
                            int alternate = int(draft.input.gamepad_alt[i]);
                            if (ImGui::Combo("##alternate", &alternate, pad_names.data(), ctrl::PadSourceCount))
                                draft.input.gamepad_alt[i] = unsigned(alternate);
                            ImGui::PopID();
                        }
                        ImGui::EndTable();
                    }
                    int trigger = int(draft.input.trigger_threshold);
                    if (ImGui::SliderInt(tr("L2/R2 press point"), &trigger, 5, 95, "%d %%"))
                        draft.input.trigger_threshold = unsigned(trigger);
                    ImGui::Checkbox(tr("Light bar (DualSense / DualShock 4)"), &draft.input.pad_lightbar);
                    ImGui::Checkbox(tr("Vibrate when a controller connects"), &draft.input.pad_rumble);
                    std::array<const char *, 12> wheel_names{};
                    for (unsigned n = 0; n < wheel_names.size(); ++n)
                        wheel_names[n] = trc(ctrl::action_names[n]);
                    for (unsigned i = 0; i < 2; ++i) {
                        auto &binding = i ? draft.input.wheel_down : draft.input.wheel_up;
                        int action = int(binding);
                        if (ImGui::Combo(i ? tr("Wheel down") : tr("Wheel up"), &action, wheel_names.data(),
                                         12))
                            binding = unsigned(action);
                    }
                    note(tr("F1 / SDL L3+R3: settings. F2: performance. Bindings apply after Apply/Save. Guide "
                         "may be reserved by the operating system."));
                    ImGui::EndTabItem();
                }
                ImGui::EndTabBar();
            }
            ImGui::EndChild();
            ImGui::Separator();
            if (ImGui::Button(tr("Apply"), {105 * scale, 0})) {
                result.apply = true;
                result.settings = validated_settings(draft);
            }
            ImGui::SameLine();
            if (ImGui::Button(tr("Save"), {105 * scale, 0})) {
                result.apply = result.save = true;
                result.settings = validated_settings(draft);
            }
            ImGui::SameLine();
            if (ImGui::Button(tr("Defaults"), {105 * scale, 0}))
                draft = HostSettings{};
            ImGui::SameLine();
            if (ImGui::Button(tr("Close"), {105 * scale, 0}))
                opened = false;
            if (!status.empty())
                note(trc(status.c_str()));
        }
        ImGui::End();
        return result;
    }
};
} // namespace sims2::display
