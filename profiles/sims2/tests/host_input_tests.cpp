#include "ctrl/host_input.hpp"
#include "display/host_settings.hpp"
#include "display/backend_selection.hpp"
#include "display/settings_i18n.hpp"
#include <filesystem>
#include <iostream>
#include <set>
#include <stdexcept>
int main(int argc, char **argv) {
    if (argc == 4 && std::string_view(argv[1]) == "--normalize-settings") {
        std::string error;
        if (!sims2::display::save_host_settings(argv[3], sims2::display::load_host_settings(argv[2]), error)) {
            std::cerr << error << '\n';
            return 1;
        }
        return 0;
    }
    try {
        using namespace sims2::ctrl;
        auto require = [](bool ok, const char *message) {
            if (!ok)
                throw std::runtime_error(message);
        };
        InputConfig config;
        config.keys = wasd_keys;
        HostInput input;
        std::set<unsigned> held;
        auto key = [&](unsigned code) { return code && held.contains(code); };
        held = {'W', ' '};
        auto pad = input.sample(config, key, {}, {}, true, 1000);
        require(pad.ly == 0 && (pad.buttons & kButtonCross), "WASD and keyboard interact");
        input.sample(config, key, {}, pad, false, 2000);
        pad = input.sample(config, key, {}, {}, true, 3000);
        require(pad.ly == 128 && !pad.buttons, "Focus loss leaked held keys");
        held.clear();
        input.sample(config, key, {}, {}, true, 4000);
        held = {' '};
        pad = input.sample(config, key, {}, {}, true, 5000);
        require(pad.buttons & kButtonCross, "Focus recovery did not re-arm");
        held.clear();
        input.sample(config, key, {10, 0, 0, true}, {}, true, 6000);
        pad = input.sample(config, key, {30, 0, 0, true}, {}, true, 7000);
        require(pad.buttons & kButtonR, "Mouse camera right");
        pad = input.sample(config, key, {30, 0, 0, false}, {}, true, 8000);
        require(!(pad.buttons & (kButtonL | kButtonR)), "Mouse release stuck camera");
        config.invert_camera = true;
        input.sample(config, key, {10, 0, 0, true}, {}, true, 9000);
        pad = input.sample(config, key, {30, 0, 0, true}, {}, true, 10000);
        require(pad.buttons & kButtonL, "Camera inversion");
        input.sample(config, key, {}, {}, true, 11000);
        pad = input.sample(config, key, {0, 0, 1, false}, {}, true, 12000);
        require(pad.buttons & kButtonUp, "Mouse wheel navigation");
        pad = input.sample(config, key, {}, {}, true, 100000);
        require(!pad.buttons, "Mouse wheel did not expire");
        config.menu_repeat_ms = 160;
        held = {ArrowDown};
        pad = input.sample(config, key, {}, {}, true, 200000);
        require(pad.buttons & kButtonDown, "First menu press missing");
        pad = input.sample(config, key, {}, {}, true, 210000);
        require(!(pad.buttons & kButtonDown), "Held menu repeat not limited");
        pad = input.sample(config, key, {}, {}, true, 550000);
        require(pad.buttons & kButtonDown, "Menu repeat deadline missing");
        config.keys[Cross] = 'V';
        held = {'V'};
        pad = input.sample(config, key, {}, {}, true, 600000);
        require(pad.buttons & kButtonCross, "Custom keyboard binding");
        sims2::display::HostSettings settings;
        settings.input = config;
        settings.input.gamepad[Cross] = 2;
        settings.input.controller_labels=2;
        settings.engine_fps=240u;
        settings.graphics_backend=sims2::display::GraphicsBackend::Vulkan;
        const auto path = std::filesystem::temp_directory_path() / "sims2-input-roundtrip.ini";
        std::string error;
        require(sims2::display::save_host_settings(path, settings, error), "Input settings save");
        require(sims2::display::load_host_settings(path) == sims2::display::validated_settings(settings), "Input settings roundtrip");
        std::filesystem::remove(path);
        using sims2::display::GraphicsBackend;
        using sims2::display::selected_runtime;
        const auto folder=std::filesystem::path("install");
        require(selected_runtime(folder,GraphicsBackend::Default,GraphicsBackend::D3D11)==folder/"sims2_probe.exe",
                "Default backend did not select installation runtime");
        require(selected_runtime(folder,GraphicsBackend::Vulkan,GraphicsBackend::D3D11)==folder/"vulkan/sims2_probe.exe" &&
                selected_runtime(folder,GraphicsBackend::D3D11,GraphicsBackend::Vulkan)==folder/"d3d11/sims2_probe.exe",
                "Companion backend routing incorrect");
        settings.engine_fps=999u;
        require(sims2::display::validated_settings(settings).engine_fps==0u,
                "Unsupported engine rate did not fall back to native");
        config.keys[0] = 99999;
        config.gamepad[0] = 99999;
        config.mouse_sensitivity = 99999;
        config = validated_input(config);
        require(config.keys[0] == classic_keys[0] && config.gamepad[0] == default_gamepad[0] &&
                    config.mouse_sensitivity == 300,
                "Invalid binding validation");
        {
            namespace ui = sims2::display::settings_ui;
            ui::spanish = false;
            require(std::string_view(ui::tr("Save")) == "Save", "English F1 text changed");
            ui::spanish = true;
            require(std::string_view(ui::tr("Save")) == "Guardar", "Spanish F1 text missing");
            require(std::string_view(ui::tr("Mute")) == "Silenciar", "Spanish F1 label missing");
            // Whole ImGui combo lists translate, embedded NULs included.
            const char *modes = ui::tr("Off\0Auto\0On\0");
            require(std::string_view(modes) == "No" && std::string_view(modes + 3) == "Autom\xC3\xA1tico",
                    "Combo list translation broke its items");
            require(std::string_view(ui::trc("Unbound")) == "Sin asignar", "Runtime string untranslated");
            require(std::string_view(ui::trc("Not in the table")) == "Not in the table", "Unknown text altered");
            ui::spanish = false;
        }
        std::cout << "Shared input: rebinding, mouse, wheel, repeat, focus and persistence passed\n";
        return 0;
    } catch (const std::exception &e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
