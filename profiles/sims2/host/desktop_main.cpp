#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <shellapi.h>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>
#include <cstdlib>
#include <cwctype>
#include "display/backend_selection.hpp"
#include "display/disc_region.hpp"

namespace {
std::wstring quote(const std::wstring &value) {
    std::wstring result = L"\"";
    unsigned slashes = 0;
    for (const auto c : value) {
        if (c == L'\\') { ++slashes; continue; }
        result.append(c == L'\"' ? slashes * 2 + 1 : slashes, L'\\');
        result += c; slashes = 0;
    }
    result.append(slashes * 2, L'\\');
    return result + L'\"';
}
int fail(const std::wstring &message) {
    MessageBoxW(nullptr, message.c_str(), L"The Sims 2 PSP", MB_OK | MB_ICONERROR);
    return 1;
}
}

// The Sims Console Complete Collection starts the game with no arguments. The prepared files
// live in <exe>/game (setup's --output-dir); the disc is named by game/disc.path (one UTF-8
// line) or is the first .iso in game/ or next to the executable.
std::filesystem::path collection_disc(const std::filesystem::path &folder) {
    std::error_code error;
    if (std::ifstream file(folder / L"game" / L"disc.path"); file) {
        std::string line;
        std::getline(file, line);
        while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
        if (line.size() >= 3 && line.compare(0, 3, "\xEF\xBB\xBF") == 0) line.erase(0, 3);
        if (!line.empty()) {
            const auto disc = std::filesystem::path(std::u8string(line.begin(), line.end()));
            if (std::filesystem::is_regular_file(disc, error)) return disc;
        }
    }
    for (const auto &directory : {folder / L"game", folder}) {
        for (std::filesystem::directory_iterator it(directory, error), end; !error && it != end; it.increment(error)) {
            auto extension = it->path().extension().wstring();
            for (auto &c : extension) c = wchar_t(towlower(c));
            if (extension == L".iso" && it->is_regular_file(error)) return it->path();
        }
        error.clear();
    }
    return {};
}

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    wchar_t module[32768]{};
    if (!GetModuleFileNameW(nullptr, module, 32768)) return fail(L"Cannot locate the game folder.");
    const auto folder = std::filesystem::path(module).parent_path();
    int argc = 0;
    auto argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv) return fail(L"Cannot read the launch arguments.");
    // No arguments: resolve the collection layout into the usual BOOT.BIN + ISO pair.
    std::vector<std::wstring> resolved;
    std::vector<wchar_t *> resolved_argv;
    if (argc == 1) {
        const auto boot = folder / L"game" / L"PSP_GAME" / L"SYSDIR" / L"BOOT.BIN";
        const auto disc = collection_disc(folder);
        if (!disc.empty()) {
            resolved = {argv[0], boot.wstring(), disc.wstring()};
            for (auto &value : resolved) resolved_argv.push_back(value.data());
            LocalFree(argv);
            argv = static_cast<LPWSTR *>(LocalAlloc(LMEM_FIXED, sizeof(LPWSTR) * resolved_argv.size()));
            if (!argv) return fail(L"Cannot read the launch arguments.");
            for (std::size_t i = 0; i < resolved_argv.size(); ++i) argv[i] = resolved_argv[i];
            argc = int(resolved_argv.size());
        }
    }
    using sims2::display::GraphicsBackend;
#if defined(SIMS2_PRIMARY_VULKAN)
    constexpr auto primary=GraphicsBackend::Vulkan;
#else
    constexpr auto primary=GraphicsBackend::D3D11;
#endif
    bool europe = false;
    const bool check_disc = argc == 3 && std::wstring(argv[1]) == L"--check-disc";
    if (argc == 3) {
        try { europe = sims2::display::european_disc(argv[2]); }
        catch (const std::exception &error) {
            LocalFree(argv);
            if (check_disc) return 2;
            const std::string text = error.what();
            return fail(std::wstring(text.begin(), text.end()));
        }
    }
    auto settings_path = sims2::display::host_settings_path();
    if (europe && !std::getenv("SIMS2_SETTINGS_PATH")) settings_path.replace_filename("settings-europe.ini");
    const auto settings=sims2::display::load_host_settings(settings_path);
    auto selected=settings.graphics_backend;
    // Explicit shortcuts can recover a saved choice without opening the game.
    if(const auto *choice=std::getenv("SIMS2_GRAPHICS_BACKEND")) {
        const std::string value(choice);
        if(value=="vulkan")selected=GraphicsBackend::Vulkan;
        else if(value=="d3d11")selected=GraphicsBackend::D3D11;
        else if(value=="auto")selected=GraphicsBackend::Default;
        else {LocalFree(argv);return fail(L"Unknown graphics backend; use auto, d3d11 or vulkan.");}
    }
#if defined(SIMS2_RUNTIME_SUBDIR)
    auto runtime_folder=folder/SIMS2_RUNTIME_SUBDIR;
#else
    auto runtime_folder=folder;
#endif
#if !defined(SIMS2_EUROPE) && !defined(SIMS2_RUNTIME_SUBDIR)
    if (europe) runtime_folder /= "europe";
#endif
    const auto backend=sims2::display::selected_runtime(runtime_folder,selected,primary);
    std::error_code backend_error;
    const auto prepared = std::filesystem::is_regular_file(backend, backend_error);
    if ((argc == 2 && std::wstring(argv[1]) == L"--check") || check_disc) {
        LocalFree(argv);
        if (!prepared) return 1;
        for (const auto name : {L"SDL3.dll", L"avcodec-61.dll", L"avutil-59.dll"})
            if (!std::filesystem::is_regular_file(backend.parent_path() / name, backend_error)) return 1;
        return 0;
    }
    if (argc != 3) {
        LocalFree(argv);
        return fail(L"Start The Sims 2 PSP from RecompLauncher or The Sims Console Complete Collection, or put your supported USA ULUS-10031 or Europe ULES-00211 ISO in the game folder (or its path in game/disc.path).");
    }
    if (!prepared) {
        LocalFree(argv);
        return fail(L"The selected graphics runtime is not installed.\n\nInstall a release containing both renderers for your disc region, or select an installed renderer.");
    }
    std::wstring command = quote(backend.wstring()) + L" " + quote(argv[1]) + L" " + quote(argv[2])
        + L" --max-dispatches unlimited";
    LocalFree(argv);
    // Desktop play always uses a live window and keyboard, with no automated
    // input, screenshot pauses, headless slot selection or diagnostic budget.
    SetEnvironmentVariableW(L"SIMS2_WINDOW", L"1");
    for (const auto name : {L"SIMS2_STOP_AFTER_FRAMES", L"SIMS2_INPUT_SCRIPT", L"SIMS2_LIVE_INPUT",
            L"SIMS2_STATE_JSON", L"SIMS2_CAPTURE_BMP", L"SIMS2_CAPTURE_LAST_BMP", L"SIMS2_SAVE_SLOT",
            L"SIMS2_PACE", L"SIMS2_AUDIO", L"SIMS2_AUDIO_SILENT", L"SIMS2_FRAME_CSV",
            L"SIMS2_TRACE_UI", L"SIMS2_TRACE_UI_US", L"SIMS2_TIMING_TRACE", L"SIMS2_EXPERIMENTAL_RENDER_HZ", L"PSPRECOMP_HLE_REGISTRY", L"SIMS2_TEST_FAIL_SUBMIT", L"SIMS2_TEST_PRESENT_DELAY_MS", L"SIMS2_TEST_AUDIO_MARGIN_MS", L"SIMS2_TEST_SUBMIT_DRAWS", L"SIMS2_TEST_BATCH", L"SIMS2_TEST_SYNC_READBACK"})
        SetEnvironmentVariableW(name, nullptr);
    wchar_t local[32768]{};
    if (!GetEnvironmentVariableW(L"LOCALAPPDATA", local, 32768)) return fail(L"Cannot locate the local application data folder.");
    const auto logs = std::filesystem::path(local) / L"Sims2PSPRecomp" / L"logs";
    std::error_code error;
    std::filesystem::create_directories(logs, error);
    if (error) return fail(L"Cannot create the game log folder.");
    const auto log_path = logs / L"latest.log";
    SECURITY_ATTRIBUTES security{sizeof(security), nullptr, TRUE};
    HANDLE log = CreateFileW(log_path.c_str(), GENERIC_WRITE, FILE_SHARE_READ, &security,
        CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    HANDLE input = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
        &security, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (log == INVALID_HANDLE_VALUE || input == INVALID_HANDLE_VALUE) {
        if (log != INVALID_HANDLE_VALUE) CloseHandle(log);
        if (input != INVALID_HANDLE_VALUE) CloseHandle(input);
        return fail(L"Cannot open the game log.");
    }
    STARTUPINFOW startup{}; startup.cb = sizeof(startup);
    startup.dwFlags = STARTF_USESTDHANDLES;
    startup.hStdOutput = startup.hStdError = log; startup.hStdInput = input;
    PROCESS_INFORMATION process{};
    HANDLE job = CreateJobObjectW(nullptr, nullptr);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if (!job || !SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limits, sizeof(limits))) {
        if (job) CloseHandle(job);
        CloseHandle(input); CloseHandle(log);
        return fail(L"Cannot create the game process group.");
    }
    const auto started = CreateProcessW(backend.c_str(), command.data(), nullptr, nullptr, TRUE,
        CREATE_NO_WINDOW | CREATE_SUSPENDED, nullptr, backend.parent_path().c_str(), &startup, &process);
    CloseHandle(input); CloseHandle(log);
    if (!started) {
        CloseHandle(job);
        return fail(L"Cannot start the prepared game runtime. Run setup again from RecompLauncher.");
    }
    if (!AssignProcessToJobObject(job, process.hProcess)) {
        TerminateProcess(process.hProcess, 1);
        CloseHandle(process.hThread); CloseHandle(process.hProcess); CloseHandle(job);
        return fail(L"Cannot attach the game runtime to its process group.");
    }
    ResumeThread(process.hThread);
    CloseHandle(process.hThread);
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD code = 1; GetExitCodeProcess(process.hProcess, &code); CloseHandle(process.hProcess);
    CloseHandle(job);
    {
        std::ofstream report(log_path, std::ios::app);
        const auto active = selected == GraphicsBackend::Default ? primary : selected;
        report << "[launcher] renderer=" << (active == GraphicsBackend::Vulkan ? "Vulkan" : "D3D11")
            << " region=" << (europe ? "EUROPE" : "USA") << " exit_code=0x" << std::hex << code << '\n';
    }
    std::ifstream output(log_path);
    const std::string contents((std::istreambuf_iterator<char>(output)), {});
    if (code == 0 || (code == 3 && contents.find("Stopped: Window closed") != std::string::npos)) return 0;
    return fail(L"The game stopped unexpectedly.\n\nDetails are saved in:\n" + log_path.wstring());
}
