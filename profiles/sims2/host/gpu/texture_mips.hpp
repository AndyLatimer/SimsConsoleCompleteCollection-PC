#pragma once
#include <algorithm>
#include <cstdint>
#include <vector>

namespace sims2::gpu {
// Mip levels below a decoded RGBA8 texture (level 0 is the texture itself).
// The PSP games draw without mipmaps, so a scaled-up image shimmers wherever a
// texture is minified (distant floors, walls at an angle). Colour is averaged
// weighted by alpha so transparent texels do not darken the edges of cut-outs,
// and cut-out textures (hair, plants, fences) keep the share of texels that
// pass a 50 % alpha test, so they do not thin out with distance.
struct MipLevel {
    unsigned width{}, height{};
    std::vector<std::uint32_t> pixels;
};

namespace texture_mips_detail {
inline bool cutout(const std::uint32_t *pixels, std::size_t count) {
    std::size_t clear = 0, solid = 0, partial = 0;
    for (std::size_t i = 0; i < count; ++i) {
        const auto a = pixels[i] >> 24;
        if (a < 16) ++clear; else if (a >= 240) ++solid; else ++partial;
    }
    return clear && solid && partial * 8 <= count;
}
inline std::size_t covered(const std::vector<std::uint32_t> &pixels, float scale) {
    std::size_t count = 0;
    for (const auto p : pixels) count += float(p >> 24) * scale >= 127.5f;
    return count;
}
}

inline std::vector<MipLevel> build_mip_chain(const std::uint32_t *base, unsigned width, unsigned height) {
    using namespace texture_mips_detail;
    std::vector<MipLevel> levels;
    if (!base || width < 2 && height < 2) return levels;
    const auto base_count = std::size_t(width) * height;
    const bool keep_coverage = cutout(base, base_count);
    double coverage = 0;
    if (keep_coverage) {
        std::size_t passing = 0;
        for (std::size_t i = 0; i < base_count; ++i) passing += (base[i] >> 24) >= 128;
        coverage = double(passing) / double(base_count);
    }
    const std::uint32_t *source = base;
    unsigned sw = width, sh = height;
    while (sw > 1 || sh > 1) {
        MipLevel level;
        level.width = std::max(1u, sw / 2);
        level.height = std::max(1u, sh / 2);
        level.pixels.resize(std::size_t(level.width) * level.height);
        for (unsigned y = 0; y < level.height; ++y) {
            const unsigned y0 = std::min(sh - 1, y * 2), y1 = std::min(sh - 1, y * 2 + 1);
            for (unsigned x = 0; x < level.width; ++x) {
                const unsigned x0 = std::min(sw - 1, x * 2), x1 = std::min(sw - 1, x * 2 + 1);
                const std::uint32_t texels[4]{source[y0 * sw + x0], source[y0 * sw + x1], source[y1 * sw + x0],
                                              source[y1 * sw + x1]};
                unsigned alpha = 0, plain[3]{}, weighted[3]{};
                for (const auto t : texels) {
                    const unsigned a = t >> 24;
                    alpha += a;
                    for (unsigned c = 0; c < 3; ++c) {
                        const unsigned value = (t >> (c * 8)) & 255u;
                        plain[c] += value;
                        weighted[c] += value * a;
                    }
                }
                std::uint32_t out = std::uint32_t((alpha + 2) / 4) << 24;
                for (unsigned c = 0; c < 3; ++c) {
                    const unsigned value = alpha ? (weighted[c] + alpha / 2) / alpha : (plain[c] + 2) / 4;
                    out |= std::uint32_t(std::min(value, 255u)) << (c * 8);
                }
                level.pixels[std::size_t(y) * level.width + x] = out;
            }
        }
        if (keep_coverage) {
            // Scale alpha so this level passes the test on as many texels as level 0.
            const auto count = level.pixels.size();
            const auto wanted = std::size_t(coverage * double(count) + 0.5);
            float low = 0, high = 4;
            for (unsigned i = 0; i < 12; ++i) {
                const float middle = (low + high) / 2;
                (covered(level.pixels, middle) < wanted ? low : high) = middle;
            }
            for (auto &p : level.pixels) {
                const auto a = std::min(255u, unsigned(float(p >> 24) * high + 0.5f));
                p = (p & 0x00FFFFFFu) | (a << 24);
            }
        }
        levels.push_back(std::move(level));
        source = levels.back().pixels.data();
        sw = levels.back().width;
        sh = levels.back().height;
    }
    return levels;
}
}
