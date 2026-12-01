// Generated mip levels for filtered 3D textures.
#include "gpu/texture_mips.hpp"

#include <cstdint>
#include <iostream>
#include <vector>

namespace {
using namespace sims2::gpu;
int failures{};
void expect(bool condition, const char *message) {
    if (!condition) {
        ++failures;
        std::cerr << "FAIL: " << message << '\n';
    }
}
constexpr std::uint32_t rgba(unsigned r, unsigned g, unsigned b, unsigned a) { return r | g << 8 | b << 16 | a << 24; }
unsigned alpha(std::uint32_t p) { return p >> 24; }
unsigned red(std::uint32_t p) { return p & 255u; }

void chain_sizes() {
    std::vector<std::uint32_t> texture(64u * 16u, rgba(10, 20, 30, 255));
    const auto levels = build_mip_chain(texture.data(), 64, 16);
    expect(levels.size() == 6, "64x16 gets six levels below the base, down to 1x1");
    expect(levels[0].width == 32 && levels[0].height == 8, "first level halves both sides");
    expect(levels[4].width == 2 && levels[4].height == 1, "a side stops halving at one texel");
    expect(levels.back().width == 1 && levels.back().height == 1, "the chain ends at 1x1");
    expect(levels.back().pixels[0] == rgba(10, 20, 30, 255), "a flat texture keeps its colour at every level");
    expect(build_mip_chain(texture.data(), 1, 1).empty(), "a 1x1 texture has no levels to add");
}

void transparent_texels_do_not_darken() {
    // A red texel next to three fully transparent black ones.
    const std::vector<std::uint32_t> texture{rgba(200, 0, 0, 255), rgba(0, 0, 0, 0), rgba(0, 0, 0, 0), rgba(0, 0, 0, 0)};
    const auto levels = build_mip_chain(texture.data(), 2, 2);
    expect(red(levels[0].pixels[0]) == 200, "colour comes from the visible texel only");
    // Soft alpha (2 of 4 texels partial) is not treated as a cut-out: alpha is a plain average.
    const std::vector<std::uint32_t> soft{rgba(9, 9, 9, 100), rgba(9, 9, 9, 100), rgba(9, 9, 9, 0), rgba(9, 9, 9, 255)};
    expect(alpha(build_mip_chain(soft.data(), 2, 2)[0].pixels[0]) == 114, "soft alpha is averaged");
}

void cutouts_keep_their_coverage() {
    // Thin opaque lines on every fourth row and column: a plain box filter
    // fades them to alpha 111 two levels down, so a 50 % alpha test drops them.
    std::vector<std::uint32_t> grid(32u * 32u, rgba(0, 0, 0, 0));
    for (unsigned y = 0; y < 32; ++y)
        for (unsigned x = 0; x < 32; ++x)
            if (x % 4 == 0 || y % 4 == 0) grid[y * 32 + x] = rgba(0, 255, 0, 255);
    const auto lines = build_mip_chain(grid.data(), 32, 32);
    for (std::size_t i = 0; i < 3; ++i) {
        std::size_t pass = 0;
        for (const auto p : lines[i].pixels) pass += alpha(p) >= 128;
        expect(pass * 4 >= lines[i].pixels.size(), "thin cut-out lines still pass the alpha test further away");
    }
    // A solid disc keeps about the same covered area at each level.
    std::vector<std::uint32_t> disc(64u * 64u, rgba(0, 0, 0, 0));
    std::size_t inside = 0;
    for (int y = 0; y < 64; ++y)
        for (int x = 0; x < 64; ++x)
            if ((x - 31.5) * (x - 31.5) + (y - 31.5) * (y - 31.5) < 20.0 * 20.0) { disc[y * 64 + x] = rgba(255, 0, 0, 255); ++inside; }
    const double base = double(inside) / disc.size();
    const auto levels = build_mip_chain(disc.data(), 64, 64);
    for (std::size_t i = 0; i < 3; ++i) {
        std::size_t pass = 0;
        for (const auto p : levels[i].pixels) pass += alpha(p) >= 128;
        const double share = double(pass) / levels[i].pixels.size();
        expect(share > base - 0.08 && share < base + 0.08, "a solid cut-out keeps its area at each level");
    }
}
}

int main() {
    chain_sizes();
    transparent_texels_do_not_darken();
    cutouts_keep_their_coverage();
    std::cout << (failures ? "FAIL" : "PASS") << ": texture mips (" << failures << " failures)\n";
    return failures ? 1 : 0;
}
