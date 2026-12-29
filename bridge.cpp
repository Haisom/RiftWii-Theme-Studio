// SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
// SPDX-License-Identifier: GPL-3.0-or-later
#include "riftwii/skinpaint.hpp"
#include "riftwii/storeicons.hpp"
#include <cmath>
#include <cstring>
#include <sstream>

using namespace riftwii;

#define EXPOSE extern "C" __declspec(dllexport)
static thread_local std::string result;

// Return the canonical values after the Wii parser has applied its defaults.
EXPOSE const char* parse(const char* ini) {
    std::vector<std::string> notes;
    auto t = parse_theme(ini, notes);
    std::ostringstream out;
    out << "name=" << t.name << "\nauthor=" << t.author
        << "\ncorners=" << (std::isfinite(t.corners) ? t.corners : 1.0f)
        << "\ngloss=" << t.gloss << "\nshelf_grain=" << t.shelf_grain
        << "\ncover_frames=" << t.cover_frames << "\nhome_menu=" << (t.home_ios6 ? "ios6" : "wii")
        << "\nstripes=" << t.stripes << "\nframes=" << t.loop_frames << "\nfps=" << t.loop_fps << "\n";
    for (const auto& key : theme_color_keys())
        out << key.key << "=" << format_theme_color(t.colors.*(key.field)) << "\n";
    for (const auto& note : notes) out << "!" << note << "\n";
    result = out.str();
    return result.c_str();
}

EXPOSE const char* sizes() {
    std::ostringstream out;
    for (const auto& image : theme_images())
        out << image.name << ' ' << image.w << ' ' << image.h << '\n';
    result = out.str();
    return result.c_str();
}

EXPOSE int paint(const char* ini, const char* key, unsigned char* rgba, int bytes) {
    Canvas c(0, 0);
    std::vector<std::string> notes;
    auto theme = parse_theme(ini, notes);
    auto g = theme.colors.glyph;
    if (!paint_theme_image(key, theme, c) && !paint_store_icon(key, {g.r, g.g, g.b, g.a}, c))
        return 0;
    if (bytes <= 0 || std::size_t(bytes) != c.pixels().size()) return 0;
    std::memcpy(rgba, c.pixels().data(), c.pixels().size());
    return 1;
}
