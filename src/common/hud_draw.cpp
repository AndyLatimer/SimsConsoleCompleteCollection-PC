// The modern HUD's drawing: the same two corner groups the game draws, as vectors.
//
// The game's HUD is authored for 640x480 and the host stretches that over the output, so at 4K its
// bars and glyphs are soft and its text is unreadable at a glance. Everything here is built from
// ImGui draw-list primitives at the output's own resolution and scaled from it, so it is sharp at
// any size; nothing is sampled from a texture.
//
// Layout follows the original so the player's eye does not have to move: the reputation number,
// the bar toward the next unlock and the clock along the top left; the mood dial and the five
// motive bars along the bottom left, in the game's order - bladder, hygiene, hunger, fun, energy.
//
// This file is only the drawing. The values come from hud::Read (hud_state.cpp), the setting from
// hud::g_enabled, and the call from overlay.cpp inside the ImGui frame.
#include "common/hud.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <iterator>

#include <imgui.h>

namespace hud {

bool g_enabled = true;

namespace {

// --- fonts ---
//
// ImGui's own font is ProggyClean, a 13-pixel bitmap; drawn at the 24 to 30 pixels the HUD asks for
// it is blocky, and a small accent (the one on "í") can vanish into the pixel grid. The HUD and the
// panel use a TrueType font instead, rasterised large and drawn smaller, so text is sharp from 720p
// to 4K. The ranges cover what the game's text uses in every language it ships: Latin-1 (accents,
// ñ, ¿, ¡, ª, º, «, »), the typographic quotes and dashes, the ellipsis and the euro sign.
const ImWchar kGlyphs[] = {0x0020, 0x00FF, 0x0152, 0x0153, 0x2013, 0x2014, 0x2018, 0x201E,
                           0x2022, 0x2022, 0x2026, 0x2026, 0x20AC, 0x20AC, 0};
constexpr float kHudRaster = 64.0f;  // the HUD's largest text is 30 px at 1080p, 60 at 4K
constexpr float kUiRaster = 32.0f;   // the panel's 16 px, at up to 2x
constexpr float kUiNominal = 16.0f;

ImFont* g_hud_font = nullptr;
float g_ui_font_scale = 1.0f;

// the first of these that exists: Windows' own UI faces, then the usual Linux ones
#if defined(_WIN32)
const char* const kHudFaces[] = {"C:\\Windows\\Fonts\\seguisb.ttf", "C:\\Windows\\Fonts\\segoeuib.ttf",
                                 "C:\\Windows\\Fonts\\segoeui.ttf"};
const char* const kUiFaces[] = {"C:\\Windows\\Fonts\\segoeui.ttf"};
#else
const char* const kHudFaces[] = {"/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                                 "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
                                 "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf"};
const char* const kUiFaces[] = {"/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                                "/usr/share/fonts/TTF/DejaVuSans.ttf",
                                "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf"};
#endif

bool Exists(const char* path) {
    if (FILE* f = std::fopen(path, "rb")) {
        std::fclose(f);
        return true;
    }
    return false;
}

template <size_t N>
ImFont* AddFirst(const char* const (&faces)[N], float px) {
    ImFontConfig cfg;
    cfg.OversampleH = 2;
    cfg.OversampleV = 2;
    cfg.PixelSnapH = false;
    for (const char* face : faces)
        if (Exists(face))
            if (ImFont* f = ImGui::GetIO().Fonts->AddFontFromFileTTF(face, px, &cfg, kGlyphs)) return f;
    return nullptr;
}

ImFont* HudFont() { return g_hud_font ? g_hud_font : ImGui::GetFont(); }

// the shape of the whole HUD at 1080p; every length below is multiplied by the output's scale
constexpr float kBase = 1080.0f;
constexpr float kMargin = 28.0f;
constexpr float kBarW = 124.0f, kBarH = 13.0f, kBarGap = 18.0f, kIcon = 32.0f;
constexpr float kDial = 58.0f;  // mood dial radius

// The game draws 640x448 inside its 640x480 frame and the host now presents those rows alone
// (app::GameInfo::picture_top/height), so the window is all picture and the HUD starts at its very
// top. The game's own HUD ended at 0.894 of the uncropped output height; over the cropped picture
// that row is (0.894 * 480 - 16) / 448 = 0.922, and the modern HUD sits on that same floor so the
// eye does not have to move between the two styles.
constexpr float kBandTop = 0.0f;
constexpr float kLegacyFloor = 0.922f;

ImU32 Rgba(float r, float g, float b, float a) { return ImGui::GetColorU32(ImVec4(r, g, b, a)); }

// a motive's colour: red when it is about to hurt, amber in the middle, green when it is fine
ImU32 Level(float v) {
    v = std::clamp(v, 0.0f, 1.0f);
    if (v < 0.5f) {
        float t = v / 0.5f;  // red to amber
        return Rgba(0.90f, 0.25f + 0.45f * t, 0.20f, 0.95f);
    }
    float t = (v - 0.5f) / 0.5f;  // amber to green
    return Rgba(0.90f - 0.55f * t, 0.70f + 0.10f * t, 0.20f + 0.15f * t, 0.95f);
}

// text with a soft shadow under it: legible over both a bright pavement and a night street
void Text(ImDrawList* dl, ImFont* font, float size, ImVec2 at, ImU32 col, const char* text) {
    dl->AddText(font, size, ImVec2(at.x + size * 0.06f, at.y + size * 0.06f), Rgba(0, 0, 0, 0.55f), text);
    dl->AddText(font, size, at, col, text);
}

ImVec2 TextSize(ImFont* font, float size, const char* text) {
    return font->CalcTextSizeA(size, FLT_MAX, 0.0f, text);
}

// a rounded capsule with a dark bed and a filled portion, the shape every bar here uses
void Bar(ImDrawList* dl, ImVec2 at, float w, float h, float v, ImU32 fill) {
    const float r = h * 0.5f;
    dl->AddRectFilled(at, ImVec2(at.x + w, at.y + h), Rgba(0, 0, 0, 0.55f), r);
    const float fw = std::clamp(v, 0.0f, 1.0f) * w;
    if (fw > 0.5f) dl->AddRectFilled(at, ImVec2(at.x + std::max(fw, h), at.y + h), fill, r);
    dl->AddRect(at, ImVec2(at.x + w, at.y + h), Rgba(1, 1, 1, 0.18f), r, 0, std::max(1.0f, h * 0.08f));
}

// A five-pointed star, used for the reputation marker. Points alternate between the outer and the
// inner radius, starting at the top.
void Star(ImDrawList* dl, ImVec2 c, float outer, ImU32 col) {
    ImVec2 p[10];
    for (int i = 0; i < 10; i++) {
        const float a = -1.5707964f + float(i) * 0.62831855f;  // -90 degrees, then 36 degrees a step
        const float r = (i & 1) ? outer * 0.42f : outer;
        p[i] = ImVec2(c.x + std::cos(a) * r, c.y + std::sin(a) * r);
    }
    dl->AddConvexPolyFilled(p, 10, col);
}

// --- the motive glyphs, drawn as line art so they stay sharp at any size ---

// bladder: a toilet seen from the side, the way the game's own icon draws it. The first attempt
// put a narrow arc on a thin stem and read as a wine glass, so the bowl is now a wide tapered
// basin with a flat seat across the top, a short thick pedestal and a floor line - the silhouette
// that says toilet at 26 pixels.
void IconToilet(ImDrawList* dl, ImVec2 c, float s, ImU32 col, float t) {
    const float cx = c.x - s * 0.04f;
    // cistern at the back, tall and narrow
    dl->AddRect(ImVec2(cx + s * 0.20f, c.y - s * 0.54f), ImVec2(cx + s * 0.44f, c.y - s * 0.10f), col,
                s * 0.05f, 0, t);
    // seat: a flat lid across the bowl, from the front lip back to the cistern
    dl->AddLine(ImVec2(cx - s * 0.40f, c.y - s * 0.14f), ImVec2(cx + s * 0.20f, c.y - s * 0.14f), col, t * 1.1f);
    // bowl: wide at the seat, tapering to the pedestal
    dl->AddLine(ImVec2(cx - s * 0.38f, c.y - s * 0.12f), ImVec2(cx - s * 0.16f, c.y + s * 0.22f), col, t);
    dl->AddLine(ImVec2(cx + s * 0.18f, c.y - s * 0.12f), ImVec2(cx + s * 0.06f, c.y + s * 0.22f), col, t);
    dl->AddLine(ImVec2(cx - s * 0.16f, c.y + s * 0.22f), ImVec2(cx + s * 0.06f, c.y + s * 0.22f), col, t);
    // pedestal down to the floor
    dl->AddLine(ImVec2(cx - s * 0.12f, c.y + s * 0.22f), ImVec2(cx - s * 0.12f, c.y + s * 0.44f), col, t);
    dl->AddLine(ImVec2(cx + s * 0.02f, c.y + s * 0.22f), ImVec2(cx + s * 0.02f, c.y + s * 0.44f), col, t);
    dl->AddLine(ImVec2(cx - s * 0.26f, c.y + s * 0.46f), ImVec2(cx + s * 0.16f, c.y + s * 0.46f), col, t * 1.1f);
}

void IconShower(ImDrawList* dl, ImVec2 c, float s, ImU32 col, float t) {
    // head and its arm
    dl->AddLine(ImVec2(c.x + s * 0.34f, c.y - s * 0.52f), ImVec2(c.x + s * 0.34f, c.y - s * 0.24f), col, t);
    dl->AddLine(ImVec2(c.x - s * 0.40f, c.y - s * 0.24f), ImVec2(c.x + s * 0.40f, c.y - s * 0.24f), col, t);
    for (int i = 0; i < 3; i++) {
        const float x = c.x - s * 0.26f + float(i) * s * 0.26f;
        dl->AddLine(ImVec2(x, c.y - s * 0.06f), ImVec2(x - s * 0.08f, c.y + s * 0.5f), col, t);
    }
}

void IconFork(ImDrawList* dl, ImVec2 c, float s, ImU32 col, float t) {
    const float top = c.y - s * 0.52f, bot = c.y + s * 0.52f;
    // fork: three tines joining a stem
    for (int i = -1; i <= 1; i++) {
        const float x = c.x - s * 0.30f + float(i) * s * 0.13f;
        dl->AddLine(ImVec2(x, top), ImVec2(x, c.y - s * 0.12f), col, t);
    }
    dl->AddLine(ImVec2(c.x - s * 0.43f, c.y - s * 0.12f), ImVec2(c.x - s * 0.17f, c.y - s * 0.12f), col, t);
    dl->AddLine(ImVec2(c.x - s * 0.30f, c.y - s * 0.12f), ImVec2(c.x - s * 0.30f, bot), col, t);
    // knife
    dl->AddLine(ImVec2(c.x + s * 0.26f, top), ImVec2(c.x + s * 0.26f, bot), col, t);
    dl->AddBezierQuadratic(ImVec2(c.x + s * 0.26f, top), ImVec2(c.x + s * 0.44f, c.y - s * 0.2f),
                           ImVec2(c.x + s * 0.26f, c.y + s * 0.06f), col, t);
}

void IconNote(ImDrawList* dl, ImVec2 c, float s, ImU32 col, float t) {
    const float stem = c.x + s * 0.22f;
    dl->AddLine(ImVec2(stem, c.y + s * 0.30f), ImVec2(stem, c.y - s * 0.50f), col, t);
    dl->AddBezierQuadratic(ImVec2(stem, c.y - s * 0.50f), ImVec2(stem + s * 0.40f, c.y - s * 0.38f),
                           ImVec2(stem + s * 0.12f, c.y - s * 0.14f), col, t);
    dl->AddCircle(ImVec2(stem - s * 0.20f, c.y + s * 0.30f), s * 0.21f, col, 0, t);
}

void IconBed(ImDrawList* dl, ImVec2 c, float s, ImU32 col, float t) {
    const float l = c.x - s * 0.46f, r = c.x + s * 0.46f, top = c.y - s * 0.18f, bot = c.y + s * 0.36f;
    dl->AddLine(ImVec2(l, c.y - s * 0.44f), ImVec2(l, bot), col, t);        // headboard post
    dl->AddLine(ImVec2(l, bot), ImVec2(r, bot), col, t);                    // base
    dl->AddLine(ImVec2(r, c.y + s * 0.06f), ImVec2(r, bot), col, t);        // foot
    dl->AddRect(ImVec2(l, top), ImVec2(r, c.y + s * 0.06f), col, s * 0.08f, 0, t);  // mattress
    dl->AddLine(ImVec2(l + s * 0.06f, top), ImVec2(l + s * 0.26f, top), col, t);    // pillow
}

using IconFn = void (*)(ImDrawList*, ImVec2, float, ImU32, float);

// The dark translucent plate a HUD group sits on, so it reads over a white wall as well as over the
// night sky. Drawn into the draw list's back channel once the group's extent is known.
void Plate(ImDrawList* dl, ImVec2 a, ImVec2 b, float k) {
    dl->AddRectFilled(a, b, Rgba(0.03f, 0.04f, 0.06f, 0.50f), 16.0f * k);
    dl->AddRect(a, b, Rgba(1, 1, 1, 0.10f), 16.0f * k, 0, std::max(1.0f, 1.2f * k));
}

// the mood dial: a ring with an arc filled to the mood, and a face that follows it
void MoodDial(ImDrawList* dl, ImVec2 c, float r, float mood, float t) {
    const ImU32 col = Level(mood);
    dl->AddCircleFilled(c, r, Rgba(0, 0, 0, 0.5f), 48);
    dl->AddCircle(c, r, Rgba(1, 1, 1, 0.22f), 48, t);
    // the arc runs clockwise from the bottom, so a full mood closes the ring
    const float a0 = 1.5707964f, a1 = a0 + 6.2831853f * std::clamp(mood, 0.0f, 1.0f);
    dl->PathArcTo(c, r, a0, a1, 64);
    dl->PathStroke(col, 0, t * 2.2f);
    // eyes and a mouth that curves with the mood: a smile at 1, a frown at 0
    const float eye = r * 0.13f;
    dl->AddCircleFilled(ImVec2(c.x - r * 0.32f, c.y - r * 0.22f), eye, col, 12);
    dl->AddCircleFilled(ImVec2(c.x + r * 0.32f, c.y - r * 0.22f), eye, col, 12);
    const float curve = (std::clamp(mood, 0.0f, 1.0f) - 0.5f) * r * 0.9f;
    dl->AddBezierQuadratic(ImVec2(c.x - r * 0.38f, c.y + r * 0.22f), ImVec2(c.x, c.y + r * 0.22f + curve),
                           ImVec2(c.x + r * 0.38f, c.y + r * 0.22f), col, t * 1.6f);
}

// A pad button named by the game's <BUTTON_xx> tag, as a round face with its letter. The numbers
// read from the English prompts on the disc: 00 "Press # to start" is A, 01 "Press # to take a
// break" is B, 02 "Move # to highlight objects" the left stick, 04 "Move # to look around the
// world" the right stick. The rest are not pinned down yet and get a plain neutral face rather than
// a guessed letter.
void PadButton(ImDrawList* dl, ImFont* font, ImVec2 c, float r, uint32_t id) {
    struct Face {
        const char* label;
        ImU32 fill;
        bool stick;
    };
    Face f{"", Rgba(0.45f, 0.47f, 0.52f, 1.0f), false};
    switch (id) {
        case 0x00: f = {"A", Rgba(0.30f, 0.68f, 0.20f, 1.0f), false}; break;
        case 0x01: f = {"B", Rgba(0.80f, 0.18f, 0.16f, 1.0f), false}; break;
        case 0x02: f = {"L", Rgba(0.22f, 0.24f, 0.28f, 1.0f), true}; break;
        case 0x04: f = {"R", Rgba(0.22f, 0.24f, 0.28f, 1.0f), true}; break;
        default: break;
    }
    dl->AddCircleFilled(c, r, f.fill, 24);
    dl->AddCircle(c, r, Rgba(1, 1, 1, 0.55f), 24, std::max(1.0f, r * 0.10f));
    if (f.stick) dl->AddCircle(c, r * 0.68f, Rgba(1, 1, 1, 0.35f), 24, std::max(1.0f, r * 0.08f));
    if (f.label[0]) {
        const float size = r * 1.35f;
        const ImVec2 ts = TextSize(font, size, f.label);
        dl->AddText(font, size, ImVec2(c.x - ts.x * 0.5f, c.y - ts.y * 0.5f), Rgba(1, 1, 1, 1), f.label);
    }
}

// U+E000 + n, three bytes in UTF-8: how hud_state.cpp passes a <BUTTON_n> on; -1 when p is not one
int ButtonAt(const char* p) {
    const auto* u = reinterpret_cast<const unsigned char*>(p);
    return u[0] == 0xEE && u[1] == 0x80 && (u[2] & 0xC0) == 0x80 ? int(u[2] & 0x3F) : -1;
}

// a small analogue clock face, hands at the time it shows
void IconClock(ImDrawList* dl, ImVec2 c, float r, int hour, int minute, ImU32 col, float t) {
    dl->AddCircle(c, r, col, 32, t);
    const float m = float(minute) / 60.0f, h = (float(hour % 12) + m) / 12.0f;
    const float am = -1.5707964f + m * 6.2831853f, ah = -1.5707964f + h * 6.2831853f;
    dl->AddLine(c, ImVec2(c.x + std::cos(ah) * r * 0.50f, c.y + std::sin(ah) * r * 0.50f), col, t * 1.2f);
    dl->AddLine(c, ImVec2(c.x + std::cos(am) * r * 0.78f, c.y + std::sin(am) * r * 0.78f), col, t);
}

// the pad's A button, as the console's own green face with its letter
void ButtonA(ImDrawList* dl, ImFont* font, ImVec2 c, float r) {
    dl->AddCircleFilled(c, r, Rgba(0.30f, 0.68f, 0.20f, 1.0f), 24);
    dl->AddCircle(c, r, Rgba(1, 1, 1, 0.55f), 24, std::max(1.0f, r * 0.10f));
    const float size = r * 1.35f;
    const ImVec2 ts = TextSize(font, size, "A");
    dl->AddText(font, size, ImVec2(c.x - ts.x * 0.5f, c.y - ts.y * 0.5f), Rgba(1, 1, 1, 1), "A");
}

// a motive close to empty: the bar's outline pulses red, once a second, so it is seen without
// having to read the colours
void LowWarning(ImDrawList* dl, ImVec2 at, float w, float h, float v, float t) {
    if (v >= 0.2f) return;
    const float phase = 0.5f + 0.5f * std::sin(float(ImGui::GetTime()) * 6.2831853f);
    const float grow = h * 0.35f;
    dl->AddRect(ImVec2(at.x - grow, at.y - grow), ImVec2(at.x + w + grow, at.y + h + grow),
                Rgba(1.0f, 0.22f, 0.18f, 0.25f + 0.6f * phase), h * 0.5f + grow, 0, t * 1.5f);
}

}  // namespace

void LoadFonts() {
    ImGuiIO& io = ImGui::GetIO();
    // the panel's face first: the atlas' first font is the default one ImGui draws its windows with
    if (ImFont* ui = AddFirst(kUiFaces, kUiRaster)) {
        io.FontDefault = ui;
        g_ui_font_scale = kUiNominal / kUiRaster;
    }
    g_hud_font = AddFirst(kHudFaces, kHudRaster);
    // without the panel's face the HUD's would be the atlas' first and so the default: keep ImGui's own
    if (!io.FontDefault && g_hud_font) io.FontDefault = io.Fonts->AddFontDefault();
}

float UiFontScale() { return g_ui_font_scale; }

void Draw(const State& s) {
    ImGuiIO& io = ImGui::GetIO();
    if (io.DisplaySize.x < 1.0f || io.DisplaySize.y < 1.0f) return;
    // the HUD belongs under any panel the overlay opens, and must never take a click
    ImDrawList* dl = ImGui::GetBackgroundDrawList();
    ImFont* font = HudFont();
    const float k = std::max(io.DisplaySize.y / kBase, 0.5f);  // the output's scale
    const float t = std::max(1.0f, 1.6f * k);                  // line weight
    const ImU32 white = Rgba(1, 1, 1, 0.95f);
    const float top = kBandTop * io.DisplaySize.y;         // first row of picture
    const float floor_y = kLegacyFloor * io.DisplaySize.y;  // where the game's own HUD ended

    // each group draws into channel 1 and its plate goes under it in channel 0
    const float plate_pad = 10.0f * k;

    // --- top left: the reputation number, the bar to the next unlock, the clock ---
    {
        dl->ChannelsSplit(2);
        dl->ChannelsSetCurrent(1);
        const float x = kMargin * k, y = top + kMargin * k;
        const float num = 30.0f * k, boxh = 38.0f * k;
        char rep[16];
        std::snprintf(rep, sizeof rep, "%d", s.rep);
        const ImVec2 ls = TextSize(font, num, rep);
        float boxw = std::max(boxh, ls.x + 22.0f * k);
        dl->AddRectFilled(ImVec2(x, y), ImVec2(x + boxw, y + boxh), Rgba(0, 0, 0, 0.55f), boxh * 0.3f);
        dl->AddRect(ImVec2(x, y), ImVec2(x + boxw, y + boxh), Rgba(1.0f, 0.78f, 0.25f, 0.9f), boxh * 0.3f, 0, t);
        Text(dl, font, num, ImVec2(x + (boxw - ls.x) * 0.5f, y + (boxh - ls.y) * 0.5f), white, rep);
        boxw += 14.0f * k;

        const float bx = x + boxw, by = y + boxh * 0.5f - 5.0f * k;
        const float bw = 150.0f * k, bh = 10.0f * k;
        dl->AddRectFilled(ImVec2(bx, by), ImVec2(bx + bw, by + bh), Rgba(1, 1, 1, 0.12f), bh * 0.5f);
        Bar(dl, ImVec2(bx, by), bw, bh, s.progress, Rgba(1.0f, 0.78f, 0.25f, 0.95f));
        Star(dl, ImVec2(bx + bw + 16.0f * k, y + boxh * 0.5f), 14.0f * k, Rgba(1.0f, 0.78f, 0.25f, 0.95f));

        // the game's clock, 24-hour as Spain and most of Europe read it, behind a small dial
        char clock[16];
        std::snprintf(clock, sizeof clock, "%02d:%02d", std::clamp(s.hour, 0, 23), std::clamp(s.minute, 0, 59));
        const float cr = 11.0f * k, cx = bx + bw + 46.0f * k, cy = y + boxh * 0.5f;
        dl->AddCircleFilled(ImVec2(cx, cy), cr + 3.0f * k, Rgba(0, 0, 0, 0.45f), 32);
        IconClock(dl, ImVec2(cx, cy), cr, s.hour, s.minute, white, std::max(1.0f, 1.4f * k));
        const float csize = 28.0f * k;
        const ImVec2 cs = TextSize(font, csize, clock);
        Text(dl, font, csize, ImVec2(cx + cr + 10.0f * k, cy - cs.y * 0.5f), white, clock);
        dl->ChannelsSetCurrent(0);
        Plate(dl, ImVec2(x - plate_pad, y - plate_pad),
              ImVec2(cx + cr + 10.0f * k + cs.x + plate_pad * 1.4f, y + boxh + plate_pad), k);
        dl->ChannelsMerge();
    }

    // --- bottom left: the mood dial, then the five motives ---
    {
        dl->ChannelsSplit(2);
        dl->ChannelsSetCurrent(1);
        const float r = kDial * 0.5f * k;
        const float base = floor_y;
        const ImVec2 c(kMargin * k + r, base - r);
        MoodDial(dl, c, r, s.mood, t);

        const float x0 = c.x + r + 26.0f * k;
        const float bw = kBarW * k, bh = kBarH * k, gap = kBarGap * k, icon = kIcon * k;
        const float by = base - bh;                   // the bars sit on the bottom margin
        const float iy = by - icon * 0.5f - 10.0f * k;  // glyphs above their bar
        const float values[5] = {s.bladder, s.hygiene, s.hunger, s.fun, s.energy};
        const IconFn icons[5] = {IconToilet, IconShower, IconFork, IconNote, IconBed};
        for (int i = 0; i < 5; i++) {
            const float x = x0 + float(i) * (bw + gap);
            const ImU32 col = Level(values[i]);
            icons[i](dl, ImVec2(x + bw * 0.5f, iy), icon, col, t);
            LowWarning(dl, ImVec2(x, by), bw, bh, values[i], t);
            Bar(dl, ImVec2(x, by), bw, bh, values[i], col);
        }
        dl->ChannelsSetCurrent(0);
        Plate(dl, ImVec2(c.x - r - plate_pad, std::min(c.y - r, iy - icon * 0.5f) - plate_pad),
              ImVec2(x0 + 5.0f * bw + 4.0f * gap + plate_pad * 1.4f, base + plate_pad), k);
        dl->ChannelsMerge();
    }

    // --- bottom right: the action queue ---
    //
    // The original is a translucent purple strip of rendered thumbnails, one per queued action.
    // Those pictures are drawn by the game into its own clips and cannot be reproduced as
    // vectors, so the strip is redrawn from the queue's own state instead: one chip per queued
    // action, oldest on the left, the running one filled and marked with a play triangle. It
    // sits on the same floor as the motives and is only there when something is queued.
    if (s.queued > 0) {
        const float chip = 30.0f * k, gap = 10.0f * k;
        const float width = float(s.queued) * chip + float(s.queued - 1) * gap;
        const float right = io.DisplaySize.x - kMargin * k;
        const float y = floor_y - chip;
        for (int i = 0; i < s.queued; i++) {
            const float x = right - width + float(i) * (chip + gap);
            const bool running = i == s.queue_active;
            const ImVec2 a(x, y), b(x + chip, y + chip);
            dl->AddRectFilled(a, b, Rgba(0, 0, 0, running ? 0.62f : 0.45f), chip * 0.28f);
            dl->AddRect(a, b, running ? Rgba(1.0f, 0.78f, 0.25f, 0.95f) : Rgba(1, 1, 1, 0.22f),
                        chip * 0.28f, 0, running ? t * 1.4f : t);
            const ImVec2 c(x + chip * 0.5f, y + chip * 0.5f);
            if (running) {
                // a play triangle: this is the one the sim is doing
                const float r = chip * 0.22f;
                const ImVec2 p[3] = {ImVec2(c.x - r * 0.7f, c.y - r), ImVec2(c.x - r * 0.7f, c.y + r),
                                     ImVec2(c.x + r, c.y)};
                dl->AddConvexPolyFilled(p, 3, Rgba(1.0f, 0.78f, 0.25f, 0.95f));
            } else {
                // queued: a small ring, the same shape the running chip fills in
                dl->AddCircle(c, chip * 0.18f, Rgba(1, 1, 1, 0.5f), 20, t);
            }
        }
    }
}


// The NPC dialogue panel. The game's own box is a stretched 640x480 bitmap with a hard black
// border and pixelated text; this is a soft card with a shoulder of accent colour on the speaker
// side, the speaker's name above the body, and the game's own coloured words kept as spans so a
// name or an emphasised word still reads the way the writer meant.
//
// It sits where the original sits - the upper left band of the screen - and scales from the
// output height like the rest of the HUD, so the text is the same physical size at 1080p and 4K.
//
// The card is as wide as its text needs, up to 62% of the screen, so a two-word line is not a long
// empty slab. When the game gives the line a continue label it is shown in the bottom right with the
// pad's A button, the way the console's box offers it.
void DrawChat(const Chat& c) {
    ImGuiIO& io = ImGui::GetIO();
    if (io.DisplaySize.x < 1.0f || io.DisplaySize.y < 1.0f || c.body[0] == '\0') return;
    ImDrawList* dl = ImGui::GetBackgroundDrawList();
    ImFont* font = HudFont();
    const float k = std::max(io.DisplaySize.y / kBase, 0.5f);
    const float pad = 22.0f * k, name_size = 24.0f * k, body_size = 27.0f * k, next_size = 21.0f * k;
    const float x = kMargin * k, y = 96.0f * k;  // below the reputation row, where the game's box is
    const float max_w = std::min(io.DisplaySize.x * 0.62f, 980.0f * k);

    // the speaker as a name: the game stores some in lower case ("will")
    char speaker[sizeof c.speaker];
    std::snprintf(speaker, sizeof speaker, "%s", c.speaker);
    if (speaker[0] >= 'a' && speaker[0] <= 'z') speaker[0] = char(speaker[0] - 'a' + 'A');

    // the widest the card needs: its longest hard line, its name, its continue label
    float natural = TextSize(font, name_size, speaker).x;
    {
        const char* line = c.body;
        for (const char* p = c.body;; p++) {
            if (*p == '\n' || *p == '\0') {
                natural = std::max(natural, font->CalcTextSizeA(body_size, FLT_MAX, 0.0f, line, p).x);
                if (*p == '\0') break;
                line = p + 1;
            }
        }
        if (c.next[0]) natural = std::max(natural, TextSize(font, next_size, c.next).x + next_size * 2.0f);
    }
    const float w = std::clamp(natural + pad * 2.0f + 2.0f * k, std::min(420.0f * k, max_w), max_w);

    // lay the body out by words so it wraps inside the card, keeping each word's span colour
    struct Line {
        int first = 0, last = 0;
    };
    Line lines[12];
    int line_count = 1;
    const float inner = w - pad * 2.0f;
    float run = 0.0f;
    int word_start = 0;
    const int len = int(std::strlen(c.body));
    for (int i = 0; i <= len; i++) {
        const bool hard = c.body[i] == '\n';
        if (c.body[i] != ' ' && c.body[i] != '\0' && !hard) continue;
        const float wl = font->CalcTextSizeA(body_size, FLT_MAX, 0.0f, c.body + word_start, c.body + i).x;
        const float space = run > 0.0f ? font->CalcTextSizeA(body_size, FLT_MAX, 0.0f, " ").x : 0.0f;
        if (run + space + wl > inner && line_count < int(std::size(lines))) {
            lines[line_count - 1].last = word_start - 1;
            lines[line_count].first = word_start;
            line_count++;
            run = wl;
        } else {
            run += space + wl;
        }
        lines[line_count - 1].last = i;
        if (hard && line_count < int(std::size(lines))) {  // the game's own line break
            lines[line_count].first = i + 1;
            line_count++;
            run = 0.0f;
        }
        word_start = i + 1;
    }

    const float body_h = float(line_count) * body_size * 1.22f;
    const float next_h = c.next[0] ? next_size * 1.7f : 0.0f;
    const float h = pad * 2.0f + name_size * 1.5f + body_h + next_h;
    // the card: a dark translucent slab, a soft edge, and an accent rail down the speaker's side
    dl->AddRectFilled(ImVec2(x, y), ImVec2(x + w, y + h), Rgba(0.04f, 0.05f, 0.07f, 0.82f), 14.0f * k);
    dl->AddRect(ImVec2(x, y), ImVec2(x + w, y + h), Rgba(1, 1, 1, 0.14f), 14.0f * k, 0, std::max(1.0f, 1.4f * k));
    dl->AddRectFilled(ImVec2(x, y + 10.0f * k), ImVec2(x + 5.0f * k, y + h - 10.0f * k),
                      Rgba(1.0f, 0.62f, 0.22f, 0.95f), 3.0f * k);

    if (speaker[0])
        Text(dl, font, name_size, ImVec2(x + pad, y + pad * 0.6f), Rgba(1.0f, 0.62f, 0.22f, 1.0f), speaker);

    // each line is drawn in runs, so a span's colour applies to exactly the characters it covers
    float ty = y + pad * 0.6f + name_size * 1.5f;
    for (int l = 0; l < line_count; l++) {
        float tx = x + pad;
        int i = lines[l].first;
        while (i < lines[l].last) {
            // '`' is not text: in the game's own icon font (<FONT_96>) it is the reputation star, and
            // the dialogue only ever uses it so ("...gánate tu REPUTACIÓN `"); drawn as the HUD's star
            if (c.body[i] == '`') {
                Star(dl, ImVec2(tx + body_size * 0.45f, ty + body_size * 0.56f), body_size * 0.42f,
                     Rgba(1.0f, 0.78f, 0.25f, 0.95f));
                tx += body_size * 0.95f;
                i++;
                continue;
            }
            if (const int button = ButtonAt(c.body + i); button >= 0) {
                PadButton(dl, font, ImVec2(tx + body_size * 0.5f, ty + body_size * 0.56f), body_size * 0.44f,
                          uint32_t(button));
                tx += body_size * 1.0f;
                i += 3;
                continue;
            }
            uint32_t colour = 0;
            int end = lines[l].last;
            // a run of text stops at the next icon
            for (int j = i; j < end; j++)
                if (c.body[j] == '`' || ButtonAt(c.body + j) >= 0) {
                    end = j;
                    break;
                }
            for (int sp = 0; sp < c.span_count; sp++) {
                const int s0 = c.spans[sp].start, s1 = s0 + c.spans[sp].length;
                if (i >= s0 && i < s1) {
                    colour = c.spans[sp].colour;
                    end = std::min(end, s1);
                    break;
                }
                if (s0 > i) end = std::min(end, s0);
            }
            const ImU32 col = colour ? ImGui::GetColorU32(IM_COL32((colour >> 16) & 0xFF, (colour >> 8) & 0xFF,
                                                                   colour & 0xFF, 255))
                                     : Rgba(0.96f, 0.97f, 1.0f, 1.0f);
            dl->AddText(font, body_size, ImVec2(tx + body_size * 0.05f, ty + body_size * 0.05f),
                        Rgba(0, 0, 0, 0.6f), c.body + i, c.body + end);
            dl->AddText(font, body_size, ImVec2(tx, ty), col, c.body + i, c.body + end);
            tx += font->CalcTextSizeA(body_size, FLT_MAX, 0.0f, c.body + i, c.body + end).x;
            i = end;
        }
        ty += body_size * 1.22f;
    }

    // the continue label, right-aligned under the text, behind the A button
    if (c.next[0]) {
        const ImVec2 ns = TextSize(font, next_size, c.next);
        const float r = next_size * 0.55f;
        const float ny = y + h - pad * 0.7f - ns.y;
        const float nx = x + w - pad - ns.x;
        ButtonA(dl, font, ImVec2(nx - r - 8.0f * k, ny + ns.y * 0.5f), r);
        Text(dl, font, next_size, ImVec2(nx, ny), Rgba(0.85f, 0.88f, 0.92f, 0.95f), c.next);
    }
}

}  // namespace hud
