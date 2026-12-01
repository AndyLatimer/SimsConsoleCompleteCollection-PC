#pragma once
#include <cstdint>
#include "ctrl/input_config.hpp"
#include <filesystem>
#include <string>
#include <string_view>

namespace sims2::display {
enum class WindowMode { Windowed, Borderless, Fullscreen };
enum class AspectMode { Native, Widescreen, Stretch, Ultrawide, FourThree, SixteenTen, SuperUltrawide };
enum class HdrMode { Off, Auto, On };
enum class OutputFilter { Nearest, Linear };
enum class GraphicsBackend { Default, D3D11, Vulkan };
struct HostSettings {
    GraphicsBackend graphics_backend = GraphicsBackend::Default;
    ctrl::InputConfig input;
    WindowMode mode = WindowMode::Borderless; // full screen at the desktop resolution
    unsigned width = 1920, height = 1080;
    AspectMode aspect = AspectMode::Ultrawide; // 21:9 with the corrected camera (Hor+)
    OutputFilter filter = OutputFilter::Nearest;
    unsigned render_scale = 4;
    unsigned render_percent = 0; // zero selects the fixed PSP multiplier
    unsigned fps_cap = 0; // presentation only; native guest timing is unchanged
    unsigned engine_fps = 0; // 0 = native; experimental 120/240, restart required
    unsigned anisotropy = 16;
    unsigned msaa = 4; // 0 = off, 2, 4 or 8 samples (D3D11)
    bool mipmaps = true;
    HdrMode hdr = HdrMode::Off;
    unsigned paper_white = 200, peak_nits = 0;
    bool match_camera_aspect = true;
    bool vsync = true;
    unsigned stick_deadzone = 18;
    bool right_stick_camera = true; // modern controller profile; "Classic PSP" in F1 turns it off
    // PSP IDs: English=1, French=2, Spanish=3, German=4, Italian=5. The European disc starts in
    // Spanish (Spain); F1 > Display > Game language still offers the other four.
#if defined(SIMS2_EUROPE)
    unsigned system_language = 3;
#else
    unsigned system_language = 1;
#endif
    unsigned volume = 100;
    bool muted = false;
    bool show_performance = false;
    bool operator==(const HostSettings &) const = default;
};
struct PictureRect { unsigned x{}, y{}, width{}, height{}; };
std::string_view aspect_name(AspectMode mode);
float effective_render_scale(const HostSettings &settings, unsigned output_height);
HostSettings validated_settings(HostSettings settings);
PictureRect picture_rect(unsigned width, unsigned height, AspectMode mode);
std::filesystem::path host_settings_path();
HostSettings load_host_settings(const std::filesystem::path &path);
bool save_host_settings(const std::filesystem::path &path, HostSettings settings, std::string &error);
}
